use crate::{Result, Store};
use localize_core::{qa, Entry};
use rusqlite::{params, Connection, TransactionBehavior};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
use uuid::Uuid;

pub const MIGRATION: &str = "
ALTER TABLE projects ADD COLUMN dictionary TEXT NOT NULL DEFAULT '{}';
CREATE TABLE changes (
 seq INTEGER PRIMARY KEY AUTOINCREMENT,
 project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 prior TEXT NOT NULL
);
CREATE INDEX changes_by_project ON changes(project_id,seq);
PRAGMA user_version=3;";

#[derive(Default, Serialize, Deserialize, Debug, PartialEq)]
#[serde(default, deny_unknown_fields)]
pub struct Dictionary {
    pub terms: BTreeMap<String, String>,
    pub pronouns: BTreeMap<String, String>,
}

#[derive(Serialize, Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Edit {
    pub id: String,
    pub revision: u64,
    pub translation: String,
    pub reviewed: bool,
}
#[derive(Serialize, Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Row {
    pub id: String,
    pub revision: u64,
    pub text: String,
    pub translation: String,
}
#[derive(Serialize, Deserialize, Clone)]
#[serde(deny_unknown_fields)]
pub struct Bundle {
    pub schema: u32,
    pub project_id: Uuid,
    pub source: String,
    pub target: String,
    pub rows: Vec<Row>,
}

fn segment(db: &Connection, id: Uuid, key: &str) -> Result<Entry> {
    let data: String = db.query_row(
        "SELECT data FROM segments WHERE project_id=? AND legacy_id=?",
        params![id.to_string(), key],
        |r| r.get(0),
    )?;
    Ok(serde_json::from_str(&data)?)
}
fn write(db: &Connection, id: Uuid, entry: &Entry) -> Result<()> {
    db.execute(
        "UPDATE segments SET data=? WHERE project_id=? AND legacy_id=?",
        params![serde_json::to_string(entry)?, id.to_string(), entry.id],
    )?;
    Ok(())
}

impl Store {
    pub fn edit(&mut self, id: Uuid, edits: &[Edit]) -> Result<Vec<Entry>> {
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let engine: String = tx.query_row(
            "SELECT json_extract(metadata,'$.engine') FROM projects WHERE id=?",
            [id.to_string()],
            |r| r.get(0),
        )?;
        let mut before = Vec::new();
        let mut saved = Vec::new();
        let mut seen = BTreeSet::new();
        for edit in edits {
            let mut e = segment(&tx, id, &edit.id)?;
            if !seen.insert(&edit.id) || e.revision != edit.revision || e.skip {
                return Err(format!(
                    "Câu {} đã thay đổi, bị trùng hoặc bị bỏ qua. Hãy tải lại.",
                    edit.id
                )
                .into());
            }
            if edit.reviewed && edit.translation.is_empty() {
                return Err("Không thể duyệt câu chưa dịch.".into());
            }
            let issues = qa(&engine, &e.text, &edit.translation);
            if !issues.errors.is_empty() {
                return Err(format!("{} · {}", e.id, issues.errors.join(" ")).into());
            }
            before.push(e.clone());
            e.translation.clone_from(&edit.translation);
            e.reviewed = edit.reviewed;
            e.needs_review = false;
            e.revision = e.revision.checked_add(1).ok_or("Vượt giới hạn phiên bản")?;
            write(&tx, id, &e)?;
            saved.push(e);
        }
        if !before.is_empty() {
            tx.execute(
                "INSERT INTO changes(project_id,prior) VALUES(?,?)",
                params![id.to_string(), serde_json::to_string(&before)?],
            )?;
        }
        tx.commit()?;
        Ok(saved)
    }

    pub fn undo(&mut self, id: Uuid) -> Result<Vec<Entry>> {
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        let (seq, prior): (i64, String) = tx
            .query_row(
                "SELECT seq,prior FROM changes WHERE project_id=? ORDER BY seq DESC LIMIT 1",
                [id.to_string()],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .map_err(|_| "Không có thay đổi để hoàn tác.")?;
        let mut entries: Vec<Entry> = serde_json::from_str(&prior)?;
        for e in &mut entries {
            e.revision = segment(&tx, id, &e.id)?
                .revision
                .checked_add(1)
                .ok_or("Vượt giới hạn phiên bản")?;
            write(&tx, id, e)?;
        }
        tx.execute("DELETE FROM changes WHERE seq=?", [seq])?;
        tx.commit()?;
        Ok(entries)
    }

    pub fn dictionary(&self, id: Uuid) -> Result<Dictionary> {
        let data: String = self.db.query_row(
            "SELECT dictionary FROM projects WHERE id=?",
            [id.to_string()],
            |r| r.get(0),
        )?;
        Ok(serde_json::from_str(&data)?)
    }

    pub fn set_dictionary(&self, id: Uuid, d: &Dictionary) -> Result<()> {
        if self.db.execute(
            "UPDATE projects SET dictionary=? WHERE id=?",
            params![serde_json::to_string(d)?, id.to_string()],
        )? != 1
        {
            return Err("Không tìm thấy dự án".into());
        }
        Ok(())
    }

    pub fn suggestions(&self, id: Uuid, key: &str) -> Result<Vec<String>> {
        let e = segment(&self.db, id, key)?;
        let mut stmt=self.db.prepare("SELECT DISTINCT json_extract(data,'$.translation') FROM segments
     WHERE project_id=? AND legacy_id!=? AND json_extract(data,'$.text')=? AND json_extract(data,'$.speaker')=?
     AND json_extract(data,'$.kind')=? AND json_extract(data,'$.file')=?
     AND json_extract(data,'$.context') IS ? AND json_extract(data,'$.reviewed')
     AND NOT json_extract(data,'$.needs_review') AND NOT json_extract(data,'$.skip') LIMIT 10")?;
        let rows = stmt.query_map(
            params![
                id.to_string(),
                key,
                e.text,
                e.speaker,
                e.kind,
                e.file,
                e.extra.get("context").and_then(|v| v.as_str())
            ],
            |r| r.get(0),
        )?;
        Ok(rows.collect::<rusqlite::Result<_>>()?)
    }

    pub fn export(&self, id: Uuid) -> Result<Bundle> {
        let p = self.project(id)?;
        Ok(Bundle {
            schema: 1,
            project_id: id,
            source: p.source_lang,
            target: p.target_lang,
            rows: p
                .entries
                .into_iter()
                .map(|e| Row {
                    id: e.id,
                    revision: e.revision,
                    text: e.text,
                    translation: e.translation,
                })
                .collect(),
        })
    }

    pub fn exchange(&mut self, id: Uuid, bundle: &Bundle) -> Result<Vec<Entry>> {
        let p = self.project(id)?;
        if bundle.schema != 1
            || id != bundle.project_id
            || p.source_lang != bundle.source
            || p.target_lang != bundle.target
        {
            return Err("Sai dự án, cặp ngôn ngữ hoặc phiên bản tệp.".into());
        }
        let mut originals: BTreeMap<_, _> = p.entries.iter().map(|e| (e.id.as_str(), e)).collect();
        let mut edits = Vec::new();
        let mut seen = BTreeSet::new();
        for row in &bundle.rows {
            if !seen.insert(&row.id) {
                return Err(format!("ID trùng: {}", row.id).into());
            }
            let e = originals
                .remove(row.id.as_str())
                .ok_or_else(|| format!("ID thừa: {}", row.id))?;
            if e.text != row.text || e.revision != row.revision {
                return Err(format!("Nguyên văn hoặc phiên bản đã đổi: {}", row.id).into());
            }
            if e.translation != row.translation {
                edits.push(Edit {
                    id: row.id.clone(),
                    revision: row.revision,
                    translation: row.translation.clone(),
                    reviewed: false,
                });
            }
        }
        if let Some(key) = originals.keys().next() {
            return Err(format!("Thiếu {} ID, gồm {}", originals.len(), key).into());
        }
        self.edit(id, &edits)
    }
}

impl Store {
    pub fn engine(&self, id: Uuid) -> Result<String> {
        Ok(self.db.query_row(
            "SELECT json_extract(metadata,'$.engine') FROM projects WHERE id=?",
            [id.to_string()],
            |r| r.get(0),
        )?)
    }
}
