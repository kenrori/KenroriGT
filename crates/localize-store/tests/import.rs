use localize_core::{progress, Project};
use localize_store::{preview, Store};
use rusqlite::Connection;
use serde_json::{json, Value};
use std::fs;
use tempfile::tempdir;
use uuid::Uuid;

fn fixture() -> Value {
    json!({"engine":"tyrano","root":"absent","source_lang":"ja","target_lang":"vi",
    "future":{"unparsed":[7,true]}, "entries":[
       {"id":"二","file":"data/a.ks","text":"こんにちは","translation":"Chào bạn","speaker":"葵",
        "loc":[[1,"line"],{"x":2}],"kind":"choice","unknown":"⭐"},
       {"id":"一","file":"data/b.ks","text":"世界","translation":"","loc":[2]}]})
}

#[test]
fn import_readonly_reopen_and_copy() {
    for post in [false, true] {
        let dir = tempdir().unwrap();
        let file = dir.path().join("dự án.json");
        let db = dir.path().join("test.sqlite");
        let mut j = fixture();
        let uuid = Uuid::new_v4();
        if post {
            j["project_id"] = json!(uuid);
            j["history"] = json!([{"text":"old","translation":"cũ"}]);
            j["source_hashes"] = json!({"data/a.ks":"abc"});
            j["translation_settings"] = json!({"style":"tớ"});
            j["entries"][0]["context"] = json!("label");
        }
        let raw = serde_json::to_vec_pretty(&j).unwrap();
        fs::write(&file, &raw).unwrap();
        let report = preview(&file).unwrap();
        assert!(
            report.missing_root
                && report.unknown.contains("future")
                && report.unknown.contains("unknown")
        );
        assert_eq!(report.total, 2);
        let mut store = Store::open(&db).unwrap();
        let id = store.import(&file, false).unwrap();
        if post {
            assert_eq!(uuid, id);
        }
        drop(store);
        let mut store = Store::open(&db).unwrap();
        assert!(store.import(&file, false).is_err());
        let loaded = store.project(id).unwrap();
        assert_eq!(loaded.entries[0].speaker, "葵");
        assert_eq!(loaded.entries[0].kind, "choice");
        assert_eq!(loaded.entries[0].translation, "Chào bạn");
        assert_eq!(loaded.entries[0].loc, j["entries"][0]["loc"]);
        assert_eq!(loaded.entries[1].id, "一");
        assert_eq!(loaded.entries[0].extra["unknown"], "⭐");
        assert_eq!(loaded.extra["future"], j["future"]);
        if post {
            assert_eq!(loaded.extra["history"], j["history"]);
        }
        assert_eq!(progress(&loaded.entries)[""].reviewed, 0);
        assert_ne!(id, store.import(&file, true).unwrap());
        assert_eq!(fs::read(file).unwrap(), raw);
        assert_eq!(store.source(id).unwrap(), raw);
    }
}

#[test]
fn damaged_and_duplicate_rows() {
    let dir = tempdir().unwrap();
    let file = dir.path().join("input.json");
    let mut j = fixture();
    j["entries"][1]["id"] = json!("二");
    fs::write(&file, j.to_string()).unwrap();
    assert!(preview(&file).unwrap().duplicates.contains("二"));
    let mut store = Store::open(&dir.path().join("p.db")).unwrap();
    assert!(store.import(&file, false).is_err());
    fs::write(&file, "{").unwrap();
    assert!(preview(&file).is_err());
    assert!(store.import(&file, false).is_err());
    assert_eq!(store.count().unwrap(), 0);
}

#[test]
fn fail_during_migration_and_import() {
    let dir = tempdir().unwrap();
    let path = dir.path().join("p.db");
    let conn = Connection::open(&path).unwrap();
    conn.execute_batch("CREATE TABLE segments (keep TEXT);INSERT INTO segments VALUES('ok')")
        .unwrap();
    drop(conn);
    assert!(Store::open(&path).is_err());
    let db = Connection::open(&path).unwrap();
    assert_eq!(
        db.query_row("PRAGMA user_version", [], |r| r.get::<_, i64>(0))
            .unwrap(),
        0
    );
    assert!(db.prepare("SELECT * FROM projects").is_err());
    assert_eq!(
        db.query_row("SELECT * FROM segments", [], |r| r.get::<_, String>(0))
            .unwrap(),
        "ok"
    );
    db.execute_batch("DROP TABLE segments").unwrap();
    let mut store = Store::open(&path).unwrap();
    db.execute_batch(
        "CREATE TRIGGER interrupt BEFORE INSERT ON segments WHEN NEW.ordinal=1
                      BEGIN SELECT RAISE(ABORT,'fixture'); END;",
    )
    .unwrap();
    let file = dir.path().join("p.json");
    fs::write(&file, fixture().to_string()).unwrap();
    assert!(store.import(&file, false).is_err());
    assert_eq!(store.count().unwrap(), 0);
}

#[test]
fn weighted_progress() {
    let mut p: Project = serde_json::from_value(fixture()).unwrap();
    p.entries[0].reviewed = true;
    for n in 1..99 {
        let mut entry = p.entries[1].clone();
        entry.id = n.to_string();
        p.entries.push(entry);
    }
    let mut skip = p.entries[0].clone();
    skip.skip = true;
    p.entries.push(skip);
    let tree = progress(&p.entries);
    assert_eq!(tree["data/a.ks"].percentages(), Some((100, 100)));
    assert_eq!(tree["data/b.ks"].total, 99);
    assert_eq!(tree["data"].percentages(), Some((1, 1)));
    assert_eq!(tree[""].percentages(), Some((1, 1)));
    assert_eq!(progress(&[])[""].percentages(), None);
}

#[test]
fn actual_python_exports() {
    let dir = tempdir().unwrap();
    let mut db = Store::open(&dir.path().join("p.db")).unwrap();
    for bytes in [
        include_bytes!("fixtures/v031.json").as_slice(),
        include_bytes!("fixtures/p0.json").as_slice(),
    ] {
        let id = db.import_bytes(bytes, "Game", false).unwrap();
        let project = db.project(id).unwrap();
        assert_eq!(project.entries[0].translation, "Xin chào!");
        assert_eq!(project.entries[0].speaker, "猫");
        assert_eq!(db.source(id).unwrap(), bytes);
    }
    assert_eq!(db.count().unwrap(), 2);
}

#[test]
fn never_store_legacy_provider_credentials() {
    let temp = tempdir().unwrap();
    let mut store = Store::open(&temp.path().join("safe.db")).unwrap();
    let mut p = fixture();
    p["translation_settings"] = json!({"api_keys":{"test":"fixture-only"}});
    assert!(store
        .import_bytes(&serde_json::to_vec(&p).unwrap(), "Demo", false)
        .is_err());
    assert_eq!(store.count().unwrap(), 0);
}
