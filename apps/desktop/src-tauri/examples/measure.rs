//! cargo run --release --example measure -- 10000
use kenrori_localize::{Command, Library};
use localize_store::{Edit, Result};
use serde_json::json;
use std::time::Instant;

fn main() -> Result<()> {
    let n: usize = std::env::args()
        .nth(1)
        .unwrap_or_else(|| "10000".to_owned())
        .parse()?;
    let tmp = tempfile::tempdir()?;
    let path = tmp.path().join("bench.db");
    let mut app = Library::open(&path)?;
    let id = {
        let entries:Vec<_>=(0..n).map(|i|json!({"id":i.to_string(),"file":format!("data/Map{}.json",i/1000),"text":format!("Câu mẫu {i}"),"speaker":"葵","loc":[i]})).collect();
        let data = serde_json::to_vec(
            &json!({"entries":entries,"engine":"rpgmaker_mz","source_lang":"ja","target_lang":"vi"}),
        )?;
        app.import(&data, "Mẫu", false)?
    };
    drop(app);
    let start = Instant::now();
    let mut app = Library::open(&path)?;
    let v = app.open_project(id)?;
    let open = start.elapsed();
    let start = Instant::now();
    let matches = v
        .entries
        .iter()
        .filter(|e| e.text.to_lowercase().contains("mẫu 99"))
        .count();
    assert!(matches > 0);
    let filter = start.elapsed();
    let start = Instant::now();
    let edit = |tr: &str| Command::Save {
        edits: vec![Edit {
            id: "1".into(),
            revision: 0,
            translation: tr.into(),
            reviewed: false,
        }],
    };
    app.editor(id, edit("Dịch 1"))?;
    let save = start.elapsed();
    assert!(app.editor(id, edit("Trễ 1")).is_err());
    drop(app);
    drop(v);
    let app = Library::open(&path)?;
    assert_eq!(app.open_project(id)?.entries[1].translation, "Dịch 1");
    println!(
        "n={n} open={open:?} filter={filter:?} save={save:?} bytes={}",
        path.metadata()?.len()
    );
    Ok(())
}
