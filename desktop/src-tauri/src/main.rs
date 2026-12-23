// DevCrew desktop shell: start the local backend if needed, then show it in a window.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::time::Duration;

use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

const ADDRESS: &str = "127.0.0.1:8000";
const URL: &str = "http://127.0.0.1:8000";

fn backend_running() -> bool {
    TcpStream::connect_timeout(&ADDRESS.parse().unwrap(), Duration::from_millis(400)).is_ok()
}

fn find_root() -> PathBuf {
    if let Ok(root) = std::env::var("DEVCREW_ROOT") {
        return PathBuf::from(root);
    }
    if let Ok(exe) = std::env::current_exe() {
        let mut dir = exe.parent().map(|p| p.to_path_buf());
        while let Some(folder) = dir {
            if folder.join("backend").join("app").join("main.py").is_file() {
                return folder;
            }
            dir = folder.parent().map(|p| p.to_path_buf());
        }
    }
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

fn python_for(root: &PathBuf) -> String {
    if let Ok(python) = std::env::var("DEVCREW_PYTHON") {
        return python;
    }
    let venv = root.join(".venv").join("bin").join("python");
    if venv.is_file() {
        return venv.to_string_lossy().to_string();
    }
    "python3".to_string()
}

fn start_backend(root: &PathBuf) -> Option<Child> {
    if backend_running() {
        return None;
    }
    let python = python_for(root);
    Command::new(python)
        .args(["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"])
        .current_dir(root.join("backend"))
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .ok()
}

// CPU-only Linux machines have no GPU device. WebKitGTK needs software
// rendering there. Set it only when the user has not set these values.
#[cfg(target_os = "linux")]
fn enable_software_rendering_if_needed() {
    let has_gpu = std::path::Path::new("/dev/dri").is_dir()
        || std::path::Path::new("/dev/nvidia0").exists();
    if has_gpu {
        return;
    }
    for (key, value) in [
        ("WEBKIT_DISABLE_DMABUF_RENDERER", "1"),
        ("LIBGL_ALWAYS_SOFTWARE", "1"),
    ] {
        if std::env::var_os(key).is_none() {
            std::env::set_var(key, value);
        }
    }
}

fn main() {
    #[cfg(target_os = "linux")]
    enable_software_rendering_if_needed();
    tauri::Builder::default()
        .setup(|app| {
            let root = find_root();
            let child = start_backend(&root);
            app.manage(std::sync::Mutex::new(child));
            for _ in 0..50 {
                if backend_running() {
                    break;
                }
                std::thread::sleep(Duration::from_millis(200));
            }
            let url = URL.parse().expect("valid DevCrew URL");
            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(url))
                .title("DevCrew")
                .inner_size(1400.0, 900.0)
                .min_inner_size(900.0, 600.0)
                .build()?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                if let Some(state) = window.try_state::<std::sync::Mutex<Option<Child>>>() {
                    if let Ok(mut guard) = state.lock() {
                        if let Some(mut child) = guard.take() {
                            let _ = child.kill();
                        }
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running DevCrew");
}
