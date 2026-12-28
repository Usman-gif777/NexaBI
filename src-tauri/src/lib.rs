//! NexaBI desktop shell.
//!
//! Responsibilities (and nothing else - all business logic stays in the Python backend and the React frontend):
//!   1. start the bundled backend ("sidecar") on a free loopback port with a random per-launch secret,
//!   2. wait until it reports ready and its database/storage health check passes,
//!   3. point the window at it (the backend serves the frontend, so the app is same-origin with its API),
//!   4. show a useful error if any of that fails, and
//!   5. stop the backend cleanly when the window closes.

use std::io::{Read, Write};
use std::net::TcpStream;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Manager, RunEvent, State};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

const READY_TIMEOUT: Duration = Duration::from_secs(60);

#[derive(Default)]
struct Backend {
    child: Mutex<Option<CommandChild>>,
    port: Mutex<Option<u16>>,
    secret: Mutex<String>,
    terminated: Arc<AtomicBool>,
}

#[derive(Serialize)]
struct DesktopInfo {
    version: String,
    data_dir: String,
    log_dir: String,
    backend_running: bool,
}

fn random_secret() -> String {
    let mut bytes = [0u8; 32];
    getrandom::getrandom(&mut bytes).expect("the operating system has no random source");
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// Minimal HTTP/1.1 request to the loopback backend (avoids an HTTP client dependency). Returns (status, body).
fn http(port: u16, method: &str, path: &str, secret: &str) -> Option<(u16, String)> {
    let mut stream = TcpStream::connect_timeout(&format!("127.0.0.1:{port}").parse().ok()?, Duration::from_secs(2)).ok()?;
    stream.set_read_timeout(Some(Duration::from_secs(5))).ok()?;
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-NexaBI-Launch-Secret: {secret}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    );
    stream.write_all(req.as_bytes()).ok()?;
    let mut raw = String::new();
    stream.read_to_string(&mut raw).ok()?;
    let status = raw.split_whitespace().nth(1)?.parse().ok()?;
    Some((status, raw.split("\r\n\r\n").nth(1).unwrap_or("").to_string()))
}

fn show_error(app: &AppHandle, reason: &str, detail: &str) {
    if let Some(w) = app.get_webview_window("main") {
        let js = format!(
            "window.nexabiError && window.nexabiError({}, {})",
            serde_json::to_string(reason).unwrap_or_default(),
            serde_json::to_string(detail).unwrap_or_default()
        );
        let _ = w.eval(&js);
    }
}

fn show_status(app: &AppHandle, text: &str) {
    if let Some(w) = app.get_webview_window("main") {
        let js = format!("window.nexabiStatus && window.nexabiStatus({})", serde_json::to_string(text).unwrap_or_default());
        let _ = w.eval(&js);
    }
}

fn start_backend(app: &AppHandle) -> Result<(), String> {
    let state = app.state::<Backend>();
    if state.child.lock().unwrap().is_some() {
        return Ok(()); // never run two backends from one app instance
    }
    let data_dir = app.path().app_local_data_dir().map_err(|e| format!("No data folder: {e}"))?;
    std::fs::create_dir_all(&data_dir).map_err(|e| format!("Cannot create the data folder: {e}"))?;
    let web_dir = app.path().resource_dir().map_err(|e| e.to_string())?.join("web");
    let secret = random_secret();
    *state.secret.lock().unwrap() = secret.clone();
    state.terminated.store(false, Ordering::SeqCst);

    let command = app
        .shell()
        .sidecar("nexabi-backend")
        .map_err(|e| format!("The bundled backend is missing: {e}"))?
        .args(["--data-dir", &data_dir.to_string_lossy(), "--static-dir", &web_dir.to_string_lossy()])
        .env("NEXABI_LAUNCH_SECRET", &secret);
    let (mut rx, child) = command.spawn().map_err(|e| format!("Could not start the backend: {e}"))?;
    *state.child.lock().unwrap() = Some(child);

    let handle = app.clone();
    let terminated = state.terminated.clone();
    tauri::async_runtime::spawn(async move {
        let mut tail: Vec<String> = Vec::new();
        let mut ready = false;
        while let Some(event) = rx.recv().await {
            match event {
                CommandEvent::Stdout(line) => {
                    let text = String::from_utf8_lossy(&line).to_string();
                    if let Some(p) = text.trim().strip_prefix("NEXABI_READY port=").and_then(|p| p.parse::<u16>().ok()) {
                        ready = true;
                        let h = handle.clone();
                        let secret = h.state::<Backend>().secret.lock().unwrap().clone();
                        *h.state::<Backend>().port.lock().unwrap() = Some(p);
                        tauri::async_runtime::spawn_blocking(move || open_when_healthy(&h, p, &secret));
                    }
                }
                CommandEvent::Stderr(line) => {
                    tail.push(String::from_utf8_lossy(&line).trim_end().to_string());
                    if tail.len() > 15 {
                        tail.remove(0);
                    }
                }
                CommandEvent::Terminated(p) => {
                    terminated.store(true, Ordering::SeqCst);
                    *handle.state::<Backend>().child.lock().unwrap() = None;
                    *handle.state::<Backend>().port.lock().unwrap() = None;
                    if !ready {
                        let reason = match p.code {
                            Some(3) => "NexaBI is already running for this Windows account (its data folder is in use).".to_string(),
                            Some(c) => format!("The local analytics engine stopped during start-up (exit code {c})."),
                            None => "The local analytics engine stopped during start-up.".to_string(),
                        };
                        show_error(&handle, &reason, &tail.join("\n"));
                    }
                }
                CommandEvent::Error(e) => show_error(&handle, "The local analytics engine reported an error.", &e),
                _ => {}
            }
        }
    });
    Ok(())
}

fn open_when_healthy(app: &AppHandle, port: u16, secret: &str) {
    show_status(app, "Checking the database and storage…");
    let deadline = Instant::now() + READY_TIMEOUT;
    while Instant::now() < deadline {
        if let Some((200, _)) = http(port, "GET", "/api/v1/health/ready", secret) {
            if let Some(w) = app.get_webview_window("main") {
                let url = format!("http://127.0.0.1:{port}/__launch?secret={secret}");
                match url.parse() {
                    Ok(u) => {
                        let _ = w.navigate(u);
                    }
                    Err(_) => show_error(app, "Internal error: bad start-up address.", ""),
                }
            }
            return;
        }
        std::thread::sleep(Duration::from_millis(300));
    }
    show_error(app, "The local analytics engine did not become healthy in time.", "Open the log folder from Settings → Desktop for details.");
}

/// Ask the backend to stop (so SQLite closes cleanly), wait briefly, and only then force it.
fn stop_backend(app: &AppHandle) {
    let state = app.state::<Backend>();
    let port = *state.port.lock().unwrap();
    let secret = state.secret.lock().unwrap().clone();
    if let Some(p) = port {
        let _ = http(p, "POST", "/__shutdown", &secret);
        let deadline = Instant::now() + Duration::from_secs(5);
        while Instant::now() < deadline && !state.terminated.load(Ordering::SeqCst) {
            std::thread::sleep(Duration::from_millis(100));
        }
    }
    let child = state.child.lock().unwrap().take();
    if let Some(child) = child {
        let _ = child.kill();
    }
}

#[tauri::command]
fn desktop_info(app: AppHandle, state: State<Backend>) -> DesktopInfo {
    let data = app.path().app_local_data_dir().map(|p| p.to_string_lossy().to_string()).unwrap_or_default();
    DesktopInfo {
        version: app.package_info().version.to_string(),
        log_dir: format!("{data}\\logs"),
        data_dir: data,
        backend_running: state.child.lock().unwrap().is_some(),
    }
}

#[tauri::command]
fn restart_backend(app: AppHandle) -> Result<(), String> {
    show_status(&app, "Starting the local analytics engine…");
    start_backend(&app)
}

pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_notification::init())
        .manage(Backend::default())
        .invoke_handler(tauri::generate_handler![desktop_info, restart_backend])
        .setup(|app| {
            if let Err(e) = start_backend(app.handle()) {
                show_error(app.handle(), "NexaBI could not start its local analytics engine.", &e);
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the NexaBI desktop application");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            stop_backend(handle);
        }
    });
}
