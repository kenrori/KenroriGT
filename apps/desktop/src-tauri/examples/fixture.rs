//! Local browser test transport. Only synthetic data and a temporary SQLite DB.
use kenrori_localize::{scan, Library};
use localize_store::Result;
use serde_json::{json, Value};
use std::{
    fs,
    io::{self, BufRead},
};

fn main() -> Result<()> {
    let temp = tempfile::tempdir()?;
    let db = temp.path().join("fixture.db");
    let game = temp.path().join("Game");
    for folder in ["www/js", "www/data"] {
        fs::create_dir_all(game.join(folder))?;
    }
    fs::write(game.join("www/data/System.json"), "{}")?;
    fs::write(game.join("www/js/rpg_core.js"), "")?;
    let raw = serde_json::to_vec(
        &json!({"engine":"rpgmaker_mv","root":"Game","source_lang":"ja","target_lang":"vi",
   "entries":[{"id":"1","file":"data/System.json","text":"始める","translation":"Bắt đầu"},
   {"id":"2","file":"data/Map001.json","text":"こんにちは！","translation":"Xin chào!"},
   {"id":"3","file":"data/Map001.json","text":"さようなら","translation":""}]}),
    )?;
    if let Some(size) = std::env::args().nth(1) {
        let n: usize = size.parse()?;
        let mut app = Library::open(&db)?;
        let entries:Vec<_>=(0..n).map(|i|json!({"id":i.to_string(),"file":"Map.json","text":format!("Câu mẫu {i}"),"speaker":"葵"})).collect();
        let bytes = serde_json::to_vec(
            &json!({"engine":"rpgmaker_mz","source_lang":"ja","target_lang":"vi","entries":entries}),
        )?;
        app.import(&bytes, "Benchmark", false)?;
    }
    let mut exchange = Vec::new();
    for line in io::stdin().lock().lines() {
        let q: Value = serde_json::from_str(&line?)?;
        let (cmd, args) = (q[0].as_str().unwrap(), &q[1]);
        let mut app = Library::open(&db)?;
        let id = || args["id"].as_str().unwrap().parse().unwrap();
        let response = match cmd {
            "editor" => match app.editor(id(), serde_json::from_value(args["command"].clone())?) {
                Ok(response) => response,
                Err(e) => json!({"fixture_error":e.to_string()}),
            },
            "export_rows" => {
                exchange = app.export_rows(id())?;
                json!(true)
            }
            "import_rows" => app.import_rows(id(), &exchange)?,
            "ready" => Value::Null,
            "list_projects" => json!(app.list()?),
            "choose_project" => {
                json!({"name":"Game","token":"fixture","report":localize_store::inspect(&raw)?})
            }
            "import_project" => json!(app.import(&raw, "Game", args["copy"].as_bool().unwrap())?),
            "scan_folder" => json!(scan(&game)?),
            "open_project" => json!(app.open_project(id())?),
            "set_flags" => {
                app.set_flags(
                    id(),
                    args["pinned"].as_bool().unwrap(),
                    args["archived"].as_bool().unwrap(),
                )?;
                Value::Null
            }
            "resume" => {
                app.resume(
                    id(),
                    args["file"].as_str().unwrap(),
                    args["segment"].as_str().unwrap(),
                )?;
                Value::Null
            }
            _ => panic!("unexpected command"),
        };
        println!("{response}");
    }
    Ok(())
}
