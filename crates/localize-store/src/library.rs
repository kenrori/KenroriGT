use crate::{Result, Store};
use rusqlite::params;
use serde::Serialize;
use uuid::Uuid;

pub const MIGRATION: &str = "
ALTER TABLE projects ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0;
ALTER TABLE projects ADD COLUMN archived INTEGER NOT NULL DEFAULT 0;
ALTER TABLE projects ADD COLUMN last_file TEXT NOT NULL DEFAULT '';
ALTER TABLE projects ADD COLUMN last_id TEXT NOT NULL DEFAULT '';
ALTER TABLE projects ADD COLUMN opened INTEGER NOT NULL DEFAULT 0;
PRAGMA user_version=2;";

#[derive(Debug, Serialize)]
pub struct Summary {
    pub id: Uuid,
    pub name: String,
    pub engine: String,
    pub root: String,
    pub missing_root: bool,
    pub source: String,
    pub target: String,
    pub pinned: bool,
    pub archived: bool,
    pub last_file: String,
    pub last_id: String,
    pub opened: i64,
    pub build: String,
    pub patch: String,
    pub total: usize,
    pub translated: usize,
    pub reviewed: usize,
}

impl Store {
    pub fn list(&self) -> Result<Vec<Summary>> {
        let mut stmt=self.db.prepare("SELECT p.id,name,metadata,pinned,archived,last_file,last_id,opened,
            COUNT(s.ordinal),COUNT(CASE WHEN translated THEN 1 END),
            COUNT(CASE WHEN translated AND json_extract(data,'$.reviewed') THEN 1 END)
            FROM projects p LEFT JOIN (
                SELECT *,trim(json_extract(data,'$.translation'))<>'' AND NOT json_extract(data,'$.needs_review') AS translated
                FROM segments WHERE NOT json_extract(data,'$.skip') AND trim(json_extract(data,'$.text'))<>''
            ) s ON s.project_id=p.id GROUP BY p.id ORDER BY pinned DESC, opened DESC, p.rowid DESC")?;
        let mut rows = stmt.query([])?;
        let mut result = Vec::new();
        while let Some(r) = rows.next()? {
            let meta: serde_json::Value = serde_json::from_str(&r.get::<_, String>(2)?)?;
            let field = |key: &str| meta[key].as_str().unwrap_or_default().to_string();
            result.push(Summary {
                id: r.get::<_, String>(0)?.parse()?,
                name: r.get(1)?,
                engine: field("engine"),
                root: field("root"),
                missing_root: super::missing_root(&field("root")),
                source: field("source_lang"),
                target: field("target_lang"),
                build: field("game_version"),
                patch: field("patch_version"),
                pinned: r.get(3)?,
                archived: r.get(4)?,
                last_file: r.get(5)?,
                last_id: r.get(6)?,
                opened: r.get(7)?,
                total: r.get(8)?,
                translated: r.get(9)?,
                reviewed: r.get(10)?,
            });
        }
        Ok(result)
    }

    pub fn set_flags(&self, id: Uuid, pinned: bool, archived: bool) -> Result<()> {
        if self.db.execute(
            "UPDATE projects SET pinned=?,archived=? WHERE id=?",
            params![pinned, archived, id.to_string()],
        )? != 1
        {
            return Err("Không tìm thấy dự án".into());
        }
        Ok(())
    }

    pub fn resume(&self, id: Uuid, file: &str, segment: &str) -> Result<()> {
        if self.db.execute("UPDATE projects SET last_file=?2,last_id=?3,opened=unixepoch() WHERE id=?1
            AND EXISTS(SELECT 1 FROM segments WHERE project_id=?1 AND legacy_id=?3 AND json_extract(data,'$.file')=?2)",
            params![id.to_string(),file,segment])?!=1{
            return Err("Không tìm thấy câu trong dự án".into())
        }
        Ok(())
    }
}
