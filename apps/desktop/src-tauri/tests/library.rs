use kenrori_localize::{scan, Library};
use std::fs;
use tempfile::tempdir;

#[test]
fn separate_projects_and_resume() {
    let tmp = tempdir().unwrap();
    let path = tmp.path().join("local.sqlite");
    let mut app = Library::open(&path).unwrap();
    assert!(app.list().unwrap().is_empty());
    let sample = include_bytes!("../../../../crates/localize-store/tests/fixtures/p0.json");
    let a = app.import(sample, "Game", false).unwrap();
    let b = app.import(sample, "Game", true).unwrap();
    assert_ne!(a, b);
    app.set_flags(a, true, false).unwrap();
    app.set_flags(b, false, true).unwrap();
    let row = app.open_project(a).unwrap();
    assert_eq!(row.entries[0].translation, "Xin chào!");
    assert!(app.resume(a, "injection/../file", "a").is_err());
    app.resume(a, "start.ks", "a").unwrap();
    drop(app);
    let app = Library::open(&path).unwrap();
    let items = app.list().unwrap();
    assert_eq!(items.len(), 2);
    assert!(items
        .iter()
        .any(|p| p.id == a && p.pinned && p.last_id == "a" && p.last_file == "start.ks"));
    assert!(items
        .iter()
        .any(|p| p.id == b && p.archived && p.last_id.is_empty()));
}

#[test]
fn detect_web_root_and_evidence() {
    let tmp = tempdir().unwrap();
    assert!(scan(tmp.path()).unwrap().is_empty());
    for (folder, core, engine) in [
        ("www", "rpg_core.js", "rpgmaker_mv"),
        ("data/www", "rmmz_core.js", "rpgmaker_mz"),
    ] {
        let root = tmp.path().join(folder);
        fs::create_dir_all(root.join("data")).unwrap();
        fs::create_dir_all(root.join("js")).unwrap();
        fs::write(root.join("data/System.json"), "{}").unwrap();
        fs::write(root.join("js").join(core), "throw Error('never run');").unwrap();
        let hits = scan(tmp.path()).unwrap();
        let hit = hits.iter().find(|h| h.engine == engine).unwrap();
        assert!(hit.root.ends_with(folder));
        assert!(hit.evidence.iter().any(|s| s.contains(core)));
        assert!(hit.capabilities.detect && !hit.capabilities.write && !hit.capabilities.patch);
        assert_eq!(fs::read(root.join("data/System.json")).unwrap(), b"{}");
    }
}

#[cfg(unix)]
#[test]
fn ignore_link_to_external_game() {
    let tmp = tempdir().unwrap();
    let out = tempdir().unwrap();
    fs::create_dir(out.path().join("data")).unwrap();
    fs::create_dir(out.path().join("js")).unwrap();
    fs::write(out.path().join("data/System.json"), "{}").unwrap();
    fs::write(out.path().join("js/rpg_core.js"), "").unwrap();
    std::os::unix::fs::symlink(out.path(), tmp.path().join("www")).unwrap();
    assert!(scan(tmp.path()).unwrap().is_empty());
}

#[test]
fn stale_drafts_not_counted_and_folder_warnings() {
    let tmp = tempdir().unwrap();
    let mut app = Library::open(&tmp.path().join("demo.db")).unwrap();
    let raw = serde_json::json!({"root":"missing","engine":"tyrano","source_lang":"ja","target_lang":"vi",
         "entries":[{"id":"a","file":"dir/data.ks","text":"one","translation":"một","needs_review":true},
                    {"id":"b","file":"dir/data.ks","text":"two","skip":true}]});
    let id = app
        .import(&serde_json::to_vec(&raw).unwrap(), "Tên", false)
        .unwrap();
    let p = app.list().unwrap().pop().unwrap();
    assert_eq!((p.total, p.translated, p.reviewed), (1, 0, 0));
    let v = app.open_project(id).unwrap();
    assert_eq!(v.issues["dir"], 1);
    assert_eq!(v.issues["dir/data.ks"], 1);
}
