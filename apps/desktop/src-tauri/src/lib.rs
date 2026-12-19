mod editor;
pub use editor::Command;
use localize_core::{progress, Entry, Progress};
use localize_store::{Result, Store, Summary};
use serde::Serialize;
use std::{
    collections::BTreeMap,
    fs,
    path::{Path, PathBuf},
};
use uuid::Uuid;

pub struct Library(Store);
#[derive(Serialize)]
pub struct View {
    pub dictionary: localize_store::Dictionary,
    pub notices: BTreeMap<String, localize_core::Qa>,
    pub entries: Vec<Entry>,
    pub tree: BTreeMap<String, Progress>,
    pub issues: BTreeMap<String, usize>,
}

impl Library {
    pub fn open(path: &Path) -> Result<Self> {
        Ok(Self(Store::open(path)?))
    }
    pub fn list(&self) -> Result<Vec<Summary>> {
        self.0.list()
    }
    pub fn import(&mut self, bytes: &[u8], name: &str, copy: bool) -> Result<Uuid> {
        self.0.import_bytes(bytes, name, copy)
    }
    pub fn set_flags(&self, id: Uuid, pinned: bool, archived: bool) -> Result<()> {
        self.0.set_flags(id, pinned, archived)
    }
    pub fn resume(&self, id: Uuid, file: &str, segment: &str) -> Result<()> {
        self.0.resume(id, file, segment)
    }
    pub fn open_project(&self, id: Uuid) -> Result<View> {
        let mut entries = self.0.project(id)?.entries;
        let tree = progress(&entries);
        let mut issues: BTreeMap<String, usize> = BTreeMap::new();
        let notices = editor::redact(&self.0.engine(id)?, &mut entries);
        for entry in &entries {
            if notices.contains_key(&entry.id) {
                let path = entry.file.replace('\\', "/");
                let mut key = path.as_str();
                loop {
                    *issues.entry(key.to_string()).or_default() += 1;
                    if key.is_empty() {
                        break;
                    }
                    key = key.rsplit_once('/').map_or("", |(s, _)| s);
                }
            }
        }
        Ok(View {
            notices,
            dictionary: self.0.dictionary(id)?,
            entries,
            tree,
            issues,
        })
    }
}

#[derive(Serialize)]
pub struct Detection {
    pub root: PathBuf,
    pub engine: String,
    pub evidence: Vec<String>,
    pub capabilities: Capabilities,
}

#[derive(Serialize)]
pub struct Capabilities {
    pub detect: bool,
    pub extract: bool,
    pub write: bool,
    pub font: bool,
    pub patch: bool,
    pub remove: bool,
}

pub fn local_path(path: &Path, folder: bool) -> Result<PathBuf> {
    let raw = path.to_string_lossy();
    if !path.is_absolute()
        || raw.starts_with(r"\\")
        || raw.starts_with("//")
        || path.is_symlink()
        || (if folder {
            !path.is_dir()
        } else {
            !path.is_file()
                || path
                    .extension()
                    .is_none_or(|s| !s.eq_ignore_ascii_case("json"))
        })
    {
        return Err("Hãy chọn tệp JSON hoặc thư mục cục bộ hợp lệ.".into());
    }
    Ok(path.canonicalize()?)
}

/// Walk the user-selected folder only. Never interpret JavaScript or follow links.
pub fn scan(selected: &Path) -> Result<Vec<Detection>> {
    let root = local_path(selected, true)?;
    let mut stack = vec![(root.clone(), 0)];
    let mut hits = Vec::new();
    let mut visited = 0;
    while let Some((dir, depth)) = stack.pop() {
        let safe = |rel: &str| {
            let path = dir.join(rel);
            path.is_file()
                && !path.is_symlink()
                && path
                    .canonicalize()
                    .is_ok_and(|p| p == path && p.starts_with(&root))
        };
        if safe("data/System.json") {
            for (engine, core) in [
                ("rpgmaker_mv", "js/rpg_core.js"),
                ("rpgmaker_mz", "js/rmmz_core.js"),
            ] {
                if safe(core) {
                    hits.push(Detection {
                        root: dir.clone(),
                        engine: engine.into(),
                        evidence: vec!["data/System.json".into(), core.into()],
                        capabilities: Capabilities {
                            detect: true,
                            extract: false,
                            write: false,
                            font: false,
                            patch: false,
                            remove: false,
                        },
                    });
                }
            }
        }
        if depth < 4 {
            for item in fs::read_dir(&dir)? {
                let item = item?;
                visited += 1;
                if visited > 50000 {
                    return Err("Thư mục quá lớn. Hãy chọn gần thư mục game hơn.".into());
                }
                if item.file_type()?.is_dir()
                    && item
                        .path()
                        .canonicalize()
                        .is_ok_and(|p| p == item.path() && p.starts_with(&root))
                {
                    stack.push((item.path(), depth + 1));
                }
            }
        }
    }
    hits.sort_by(|a, b| a.root.cmp(&b.root));
    Ok(hits)
}
