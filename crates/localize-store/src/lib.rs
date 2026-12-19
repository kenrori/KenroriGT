//! SQLite owns a copy. Never open a game file for writing during import.
mod editor;
pub use editor::{Bundle, Dictionary, Edit, Row};
mod library;
pub use library::Summary;
use localize_core::{Entry, Project};
use rusqlite::{params, Connection, DatabaseName, TransactionBehavior};
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{collections::BTreeSet, fs, path::Path};
use uuid::Uuid;

pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error + Send + Sync>>;
pub struct Store {
    db: Connection,
}

#[derive(Serialize, Debug)]
pub struct Report {
    pub total: usize,
    pub missing_root: bool,
    pub duplicates: BTreeSet<String>,
    pub unknown: BTreeSet<String>,
    pub fingerprint: String,
}

fn contains_credentials(value: &serde_json::Value) -> bool {
    match value {
        serde_json::Value::Object(items) => items.iter().any(|(key, v)| {
            matches!(
                key.to_ascii_lowercase().replace(['_', '-'], "").as_str(),
                "apikey"
                    | "apikeys"
                    | "bridgesecret"
                    | "accesstoken"
                    | "authorization"
                    | "password"
            ) || contains_credentials(v)
        }),
        serde_json::Value::Array(items) => items.iter().any(contains_credentials),
        _ => false,
    }
}

fn missing_root(root: &str) -> bool {
    let path = Path::new(root);
    !path.is_absolute() || root.replace('\\', "/").starts_with("//") || !path.is_dir()
}

fn parse(raw: &[u8]) -> Result<(Project, Report)> {
    let data: serde_json::Value =
        serde_json::from_slice(raw.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(raw))?;
    if contains_credentials(&data) {
        return Err("Tệp có trường thông tin xác thực. Hãy loại bỏ trước khi nhập.".into());
    }
    let p: Project = serde_json::from_value(data)?;
    let mut seen = BTreeSet::new();
    let mut duplicates = BTreeSet::new();
    let mut unknown: BTreeSet<_> = p.extra.keys().cloned().collect();
    for e in &p.entries {
        if e.id.trim().is_empty() || !seen.insert(&e.id) {
            duplicates.insert(e.id.clone());
        }
        unknown.extend(e.extra.keys().cloned());
    }
    let report = Report {
        total: p.entries.len(),
        missing_root: missing_root(&p.root),
        duplicates,
        unknown,
        fingerprint: format!("{:x}", Sha256::digest(raw)),
    };
    Ok((p, report))
}

pub fn inspect(raw: &[u8]) -> Result<Report> {
    Ok(parse(raw)?.1)
}

pub fn preview(path: &Path) -> Result<Report> {
    Ok(parse(&fs::read(path)?)?.1)
}

const SCHEMA: &str = "
CREATE TABLE projects (
 id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, metadata TEXT NOT NULL,
 fingerprint TEXT NOT NULL, original BLOB NOT NULL
);
CREATE INDEX project_source ON projects(fingerprint);
CREATE TABLE segments (
 project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
 ordinal INTEGER NOT NULL, legacy_id TEXT NOT NULL, data TEXT NOT NULL,
 PRIMARY KEY(project_id,ordinal), UNIQUE(project_id,legacy_id)
);
PRAGMA user_version=1;";

impl Store {
    pub fn open(path: &Path) -> Result<Self> {
        let backup = path.is_file() && path.metadata()?.len() > 0;
        let mut db = Connection::open(path)?;
        db.pragma_update(None, "foreign_keys", true)?;
        let version: i64 = db.pragma_query_value(None, "user_version", |r| r.get(0))?;
        match version {
            0..=2 => {
                if backup {
                    db.backup(
                        DatabaseName::Main,
                        path.with_extension(format!("{}.bak", Uuid::new_v4())),
                        None,
                    )?;
                }
                let tx = db.transaction_with_behavior(TransactionBehavior::Immediate)?;
                if version == 0 {
                    tx.execute_batch(SCHEMA)?;
                }
                if version < 2 {
                    tx.execute_batch(library::MIGRATION)?;
                }
                tx.execute_batch(editor::MIGRATION)?;
                tx.commit()?;
            }
            3 => {}
            _ => return Err("Phiên bản dữ liệu không được hỗ trợ".into()),
        }
        Ok(Self { db })
    }

    pub fn count(&self) -> Result<usize> {
        Ok(self
            .db
            .query_row("SELECT COUNT(*) FROM projects", [], |r| r.get(0))?)
    }

    pub fn import(&mut self, path: &Path, copy: bool) -> Result<Uuid> {
        self.import_bytes(
            &fs::read(path)?,
            path.file_stem().and_then(|v| v.to_str()).unwrap_or("Dự án"),
            copy,
        )
    }

    pub fn import_bytes(&mut self, raw: &[u8], name: &str, copy: bool) -> Result<Uuid> {
        let (mut p, report) = parse(raw)?;
        if !report.duplicates.is_empty() {
            return Err("ID câu bị thiếu hoặc trùng".into());
        }
        let tx = self
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        if !copy
            && tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM projects WHERE fingerprint=?1)",
                [&report.fingerprint],
                |r| r.get::<_, bool>(0),
            )?
        {
            return Err("Dự án đã được nhập. Có thể chọn tạo bản sao.".into());
        }
        let uuid = if copy {
            Uuid::new_v4()
        } else {
            p.project_id.unwrap_or_else(Uuid::new_v4)
        };
        p.project_id = Some(uuid);
        let id = uuid.to_string();
        let entries = std::mem::take(&mut p.entries);
        tx.execute(
            "INSERT INTO projects(id,name,metadata,fingerprint,original) VALUES(?,?,?,?,?)",
            params![
                id,
                name,
                serde_json::to_string(&p)?,
                report.fingerprint,
                raw
            ],
        )?;
        {
            let mut stmt = tx.prepare(
                "INSERT INTO segments(project_id,ordinal,legacy_id,data) VALUES(?,?,?,?)",
            )?;
            for (index, entry) in entries.iter().enumerate() {
                stmt.execute(params![id, index, entry.id, serde_json::to_string(entry)?])?;
            }
        }
        p.entries = entries;
        if read_project(&tx, uuid)? != p {
            return Err("Dữ liệu nhập không khớp".into());
        }
        tx.commit()?;
        Ok(uuid)
    }

    pub fn source(&self, id: Uuid) -> Result<Vec<u8>> {
        Ok(self.db.query_row(
            "SELECT original FROM projects WHERE id=?",
            [id.to_string()],
            |r| r.get(0),
        )?)
    }

    pub fn project(&self, id: Uuid) -> Result<Project> {
        read_project(&self.db, id)
    }
}

fn read_project(db: &Connection, uuid: Uuid) -> Result<Project> {
    let id = uuid.to_string();
    let data: String = db.query_row("SELECT metadata FROM projects WHERE id=?", [&id], |r| {
        r.get(0)
    })?;
    let mut p: Project = serde_json::from_str(&data)?;
    let mut stmt = db.prepare("SELECT data FROM segments WHERE project_id=? ORDER BY ordinal")?;
    let mut rows = stmt.query([id])?;
    while let Some(row) = rows.next()? {
        p.entries
            .push(serde_json::from_str::<Entry>(&row.get::<_, String>(0)?)?);
    }
    Ok(p)
}
