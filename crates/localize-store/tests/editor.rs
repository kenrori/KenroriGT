use localize_core::qa;
use localize_store::{Dictionary, Edit, Store};
use serde_json::json;
use tempfile::tempdir;
use uuid::Uuid;

fn fixture() -> (tempfile::TempDir, Store, Uuid) {
    let tmp = tempdir().unwrap();
    let mut store = Store::open(&tmp.path().join("p.db")).unwrap();
    let data = json!({"engine":"rpgmaker_mv","root":"","source_lang":"en","target_lang":"vi","entries":[
    {"id":"1","file":"a","text":"Hello","speaker":"N","loc":[[1]],"context":"intro"},
    {"id":"2","file":"a","text":"Hello","speaker":"N","context":"intro"},
    {"id":"3","file":"a","text":"Hello","speaker":"B","context":"ending"},
    {"id":"4","file":"b","text":"Heal 100 HP"}]});
    let id = store
        .import_bytes(&serde_json::to_vec(&data).unwrap(), "demo", false)
        .unwrap();
    (tmp, store, id)
}
fn edit(id: &str, revision: u64, tr: &str) -> Edit {
    Edit {
        id: id.into(),
        revision,
        translation: tr.into(),
        reviewed: false,
    }
}
#[test]
fn reject_late_work_and_preserve_context() {
    let (tmp, mut store, id) = fixture();
    let late = edit("1", 0, "Máy");
    store.edit(id, &[edit("1", 0, "Chào")]).unwrap();
    assert!(store.edit(id, &[late]).is_err());
    let mut approve = edit("1", 1, "Chào");
    approve.reviewed = true;
    store.edit(id, &[approve]).unwrap();
    assert_eq!(store.suggestions(id, "2").unwrap(), ["Chào"]);
    assert!(store.suggestions(id, "3").unwrap().is_empty());
    drop(store);
    let mut store = Store::open(&tmp.path().join("p.db")).unwrap();
    let saved = &store.project(id).unwrap().entries[0];
    assert_eq!(
        (saved.translation.as_str(), saved.reviewed, saved.revision),
        ("Chào", true, 2)
    );
    store.undo(id).unwrap();
    assert!(!store.project(id).unwrap().entries[0].reviewed);
    store.undo(id).unwrap();
    assert_eq!(store.project(id).unwrap().entries[0].revision, 4);
    assert!(store.edit(id, &[edit("1", 0, "Muộn")]).is_err());
}
#[test]
fn exchange_and_atomic_replacement() {
    let (_tmp, mut store, id) = fixture();
    let original = store.project(id).unwrap();
    let mut b = store.export(id).unwrap();
    store.exchange(id, &b).unwrap();
    assert_eq!(original, store.project(id).unwrap());
    b.rows[0].translation = "Xin chào".into();
    for error in ["missing", "extra", "duplicate", "source", "identity", "qa"] {
        let mut bad = b.clone();
        match error {
            "missing" => {
                bad.rows.pop();
            }
            "extra" => {
                let mut row = bad.rows[0].clone();
                row.id = "x".into();
                bad.rows.push(row);
            }
            "duplicate" => bad.rows.push(bad.rows[0].clone()),
            "source" => bad.rows[3].text = "Other".into(),
            "identity" => bad.project_id = Uuid::new_v4(),
            _ => bad.rows[3].translation = "Hồi 150 HP".into(),
        }
        assert!(store.exchange(id, &bad).is_err());
        assert_eq!(original, store.project(id).unwrap());
    }
    store.exchange(id, &b).unwrap();
    assert!(store.exchange(id, &b).is_err());
    let rows = [edit("1", 1, "Đổi"), edit("4", 0, "Hồi 100 HP")];
    store.edit(id, &rows).unwrap();
    store.undo(id).unwrap();
    let after = store.project(id).unwrap();
    assert_eq!(after.entries[0].translation, "Xin chào");
    assert_eq!(after.entries[3].translation, "");
    assert_eq!(after.entries[0].loc, original.entries[0].loc);
}
#[test]
fn dictionary_is_project_local() {
    let (_tmp, mut store, id) = fixture();
    let other = store
        .import_bytes(&store.source(id).unwrap(), "copy", true)
        .unwrap();
    let mut dict = Dictionary::default();
    dict.terms.insert("Save".into(), "Lưu".into());
    dict.pronouns.insert("Ken".into(), "tớ/cậu".into());
    store.set_dictionary(id, &dict).unwrap();
    assert_eq!(store.dictionary(id).unwrap(), dict);
    assert_eq!(store.dictionary(other).unwrap(), Dictionary::default());
}
#[test]
fn structure_and_tokens() {
    for (original, tr) in [
        (r"\C[2]Hello %s", r"\C[2]Chào"),
        ("Heal {0}", "Hồi"),
        ("100 HP", "150 HP"),
        ("<b>Hi</b>", "<b>Chào</i>"),
        ("A\nB", "A B"),
        (r"\V[1]", r"\V[2]"),
        ("Hi %1", "Chào %2"),
        ("[r]A[p]", "[p]A[r]"),
        ("A", "A\0"),
    ] {
        assert!(!qa("rpgmaker_mv", original, tr).errors.is_empty(), "{tr}");
    }
    assert!(qa("rpgmaker_mv", r"\C[2]Hello %s {0}", r"\C[2]Chào %s {0}")
        .errors
        .is_empty());
    assert!(!qa(
        "renpy",
        "Hi",
        "Lời chào rất dài hơn rất nhiều so với nguyên văn."
    )
    .warnings
    .is_empty());
}
