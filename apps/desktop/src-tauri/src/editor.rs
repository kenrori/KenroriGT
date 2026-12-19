use super::Library;
use localize_core::{qa, Entry, Qa};
use localize_store::{Bundle, Dictionary, Edit, Result};
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use uuid::Uuid;

#[derive(Deserialize)]
#[serde(tag = "action", rename_all = "snake_case", deny_unknown_fields)]
pub enum Command {
    Save { edits: Vec<Edit> },
    Undo,
    Dictionary { dictionary: Dictionary },
    Memory { segment: String },
}

pub fn redact(engine: &str, entries: &mut [Entry]) -> BTreeMap<String, Qa> {
    let mut notices = BTreeMap::new();
    for e in entries {
        e.loc = Value::Null;
        e.extra.clear();
        if e.skip {
            continue;
        }
        let mut check = qa(engine, &e.text, &e.translation);
        if e.needs_review {
            check.warnings.push("Cần xem lại bản dịch cũ.".into())
        }
        if !check.errors.is_empty() || !check.warnings.is_empty() {
            notices.insert(e.id.clone(), check);
        }
    }
    notices
}
impl Library {
    pub fn editor(&mut self, id: Uuid, command: Command) -> Result<Value> {
        let rows = match command {
            Command::Memory { segment } => return Ok(json!(self.0.suggestions(id, &segment)?)),
            Command::Dictionary { dictionary } => {
                self.0.set_dictionary(id, &dictionary)?;
                return Ok(json!(dictionary));
            }
            Command::Undo => self.0.undo(id)?,
            Command::Save { edits } => self.0.edit(id, &edits)?,
        };
        self.changes(id, rows)
    }
    pub fn export_rows(&self, id: Uuid) -> Result<Vec<u8>> {
        Ok(serde_json::to_vec_pretty(&self.0.export(id)?)?)
    }
    pub fn import_rows(&mut self, id: Uuid, bytes: &[u8]) -> Result<Value> {
        let bundle: Bundle = serde_json::from_slice(bytes)?;
        let rows = self.0.exchange(id, &bundle)?;
        self.changes(id, rows)
    }
    fn changes(&self, id: Uuid, mut rows: Vec<Entry>) -> Result<Value> {
        let notices = redact(&self.0.engine(id)?, &mut rows);
        Ok(json!({"rows":rows,"notices":notices}))
    }
}
