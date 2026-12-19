use kenrori_localize::{local_path, scan, Detection, Library, View};
use localize_store::{inspect, Report, Summary};
use serde::Serialize;
use std::{fs, sync::Mutex};
use tauri::{Manager, State};
use uuid::Uuid;

struct Pending {
    token: Uuid,
    name: String,
    data: Vec<u8>,
}
struct Session {
    lib: Mutex<Library>,
    pending: Mutex<Option<Pending>>,
    smoke: bool,
}
type Reply<T> = Result<T, String>;
fn message(err: impl std::fmt::Display) -> String {
    err.to_string()
}

#[derive(Serialize)]
struct Preview {
    token: Uuid,
    name: String,
    report: Report,
}

#[tauri::command]
fn choose_project(state: State<'_, Session>) -> Reply<Option<Preview>> {
    let Some(file) = rfd::FileDialog::new()
        .add_filter("JSON", &["json"])
        .pick_file()
    else {
        return Ok(None);
    };
    let file = local_path(&file, false).map_err(message)?;
    if file.metadata().map_err(message)?.len() > 256 * 1024 * 1024 {
        return Err("Tệp vượt 256 MiB.".into());
    }
    let name = file
        .file_stem()
        .unwrap_or_default()
        .to_string_lossy()
        .into_owned();
    let data = fs::read(file).map_err(message)?;
    let report = inspect(&data).map_err(message)?;
    let token = Uuid::new_v4();
    *state.pending.lock().map_err(message)? = Some(Pending {
        token,
        name: name.clone(),
        data,
    });
    Ok(Some(Preview {
        token,
        name,
        report,
    }))
}

#[tauri::command]
fn import_project(state: State<'_, Session>, token: Uuid, copy: bool) -> Reply<Uuid> {
    let mut pending = state.pending.lock().map_err(message)?;
    let p = pending
        .as_ref()
        .filter(|p| p.token == token)
        .ok_or("Hãy chọn lại dự án.")?;
    let id = state
        .lib
        .lock()
        .map_err(message)?
        .import(&p.data, &p.name, copy)
        .map_err(message)?;
    *pending = None;
    Ok(id)
}

#[tauri::command]
fn scan_folder() -> Reply<Option<Vec<Detection>>> {
    rfd::FileDialog::new()
        .pick_folder()
        .map(|p| scan(&p).map_err(message))
        .transpose()
}

#[tauri::command]
fn list_projects(state: State<'_, Session>) -> Reply<Vec<Summary>> {
    state.lib.lock().map_err(message)?.list().map_err(message)
}
#[tauri::command]
fn open_project(state: State<'_, Session>, id: Uuid) -> Reply<View> {
    state
        .lib
        .lock()
        .map_err(message)?
        .open_project(id)
        .map_err(message)
}
#[tauri::command]
fn set_flags(state: State<'_, Session>, id: Uuid, pinned: bool, archived: bool) -> Reply<()> {
    state
        .lib
        .lock()
        .map_err(message)?
        .set_flags(id, pinned, archived)
        .map_err(message)
}
#[tauri::command]
fn resume(state: State<'_, Session>, id: Uuid, file: String, segment: String) -> Reply<()> {
    state
        .lib
        .lock()
        .map_err(message)?
        .resume(id, &file, &segment)
        .map_err(message)
}
#[tauri::command]
fn ready(state: State<'_, Session>, window: tauri::WebviewWindow, loaded: usize) -> Reply<()> {
    if state.smoke && loaded == 1 && window.title().map_err(message)? == "Kenrori Localize" {
        window.app_handle().exit(0);
    }
    Ok(())
}

#[tauri::command]
fn editor(
    state: State<'_, Session>,
    id: Uuid,
    command: kenrori_localize::Command,
) -> Reply<serde_json::Value> {
    state
        .lib
        .lock()
        .map_err(message)?
        .editor(id, command)
        .map_err(message)
}

#[tauri::command]
fn export_rows(state: State<'_, Session>, id: Uuid) -> Reply<bool> {
    use std::io::Write;
    let Some(path) = rfd::FileDialog::new()
        .set_file_name("kenrori-localize.json")
        .add_filter("JSON", &["json"])
        .save_file()
    else {
        return Ok(false);
    };
    let dir = local_path(path.parent().ok_or("Đường dẫn không hợp lệ")?, true).map_err(message)?;
    if path
        .extension()
        .is_none_or(|s| !s.eq_ignore_ascii_case("json"))
    {
        return Err("Chọn tên tệp .json mới.".into());
    }
    let bytes = state
        .lib
        .lock()
        .map_err(message)?
        .export_rows(id)
        .map_err(message)?;
    let mut f = fs::File::create_new(dir.join(path.file_name().ok_or("Thiếu tên tệp")?))
        .map_err(|_| "Chọn tệp mới và kiểm tra quyền ghi.")?;
    f.write_all(&bytes).map_err(message)?;
    f.sync_all().map_err(message)?;
    Ok(true)
}

#[tauri::command]
fn import_rows(state: State<'_, Session>, id: Uuid) -> Reply<Option<serde_json::Value>> {
    let Some(path) = rfd::FileDialog::new()
        .add_filter("JSON", &["json"])
        .pick_file()
    else {
        return Ok(None);
    };
    let path = local_path(&path, false).map_err(message)?;
    if path.metadata().map_err(message)?.len() > 256 * 1024 * 1024 {
        return Err("Tệp vượt 256 MiB.".into());
    }
    let bytes = fs::read(path).map_err(message)?;
    state
        .lib
        .lock()
        .map_err(message)?
        .import_rows(id, &bytes)
        .map(Some)
        .map_err(message)
}

pub fn start() {
    tauri::Builder::default()
        .setup(|app| {
            let smoke = std::env::args().any(|a| a == "--smoke-test");
            let dir = if smoke {
                std::env::temp_dir().join(Uuid::new_v4().to_string())
            } else {
                app.path().app_local_data_dir()?
            };
            fs::create_dir_all(&dir)?;
            let mut lib = Library::open(&dir.join("library.sqlite"))
                .map_err(|e| std::io::Error::other(e.to_string()))?;
            if smoke {
                let id = lib
                    .import(
                        include_bytes!("../../../../crates/localize-store/tests/fixtures/p0.json"),
                        "Mẫu",
                        false,
                    )
                    .map_err(|e| std::io::Error::other(e.to_string()))?;
                if lib
                    .open_project(id)
                    .map_err(|e| std::io::Error::other(e.to_string()))?
                    .entries
                    .len()
                    != 1
                {
                    return Err("Không đọc được câu mẫu".into());
                }
            }
            app.manage(Session {
                lib: Mutex::new(lib),
                pending: Mutex::new(None),
                smoke,
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            editor,
            export_rows,
            import_rows,
            choose_project,
            import_project,
            scan_folder,
            list_projects,
            open_project,
            set_flags,
            resume,
            ready
        ])
        .run(tauri::generate_context!())
        .expect("Không mở được Kenrori Localize");
}
