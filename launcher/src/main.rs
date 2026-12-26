//! `auto-todo`: zero-dependency cross-platform portable launcher for AutoTodo Pro v2.1.
//!
//! Layout expected in the bundle directory (next to this executable):
//!   - `auto-todo-back` (or `auto-todo-back.exe` on Windows): generated Rust API + SQLite server
//!   - `web/` (`index.html`, `assets/`, `fonts/`): compiled Vue production assets
//!   - `pac.at`: Atom package manifest
//!
//! Responsibilities:
//! - `--version`, `--help`, `--self-check`, `--port <N>`, `--data-dir <PATH>`, `--no-open`
//! - Starts `auto-todo-back` on an ephemeral loopback port with isolated user data dir
//! - Serves `web/` and reverse-proxies `/api/*` on `127.0.0.1:<front_port>` (zero Node/Vite needed)
//! - Opens the local desktop browser (unless `--no-open`) and reaps child processes on exit

use std::env;
use std::env::consts::EXE_SUFFIX;
use std::fs;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Component, Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const VERSION: &str = env!("CARGO_PKG_VERSION");

struct ChildGuard {
    child: Option<Child>,
    temp_dir: Option<PathBuf>,
}

impl Drop for ChildGuard {
    fn drop(&mut self) {
        if let Some(mut c) = self.child.take() {
            let _ = c.kill();
            let _ = c.wait();
        }
        if let Some(dir) = self.temp_dir.take() {
            let _ = fs::remove_dir_all(&dir);
        }
    }
}

fn exe_name(base: &str) -> String {
    format!("{base}{EXE_SUFFIX}")
}

fn resolve_bundle_dir() -> Result<PathBuf, String> {
    if let Ok(explicit) = env::var("AUTO_TODO_BUNDLE_DIR") {
        let p = PathBuf::from(explicit);
        if p.join("web").join("index.html").is_file() {
            return Ok(p);
        }
    }
    let exe = env::current_exe().map_err(|e| format!("cannot locate current executable: {e}"))?;
    let exe_dir = exe
        .parent()
        .ok_or_else(|| "executable has no parent directory".to_string())?
        .to_path_buf();
    if exe_dir.join("web").join("index.html").is_file() {
        return Ok(exe_dir);
    }
    if let Ok(cwd) = env::current_dir() {
        if cwd.join("web").join("index.html").is_file() {
            return Ok(cwd);
        }
    }
    Err(format!(
        "bundle directory missing web/index.html (checked {})",
        exe_dir.display()
    ))
}

fn default_data_dir() -> PathBuf {
    if let Ok(v) = env::var("AUTO_TODO_DATA") {
        if !v.trim().is_empty() {
            return PathBuf::from(v);
        }
    }
    #[cfg(target_os = "windows")]
    {
        if let Ok(appdata) = env::var("APPDATA") {
            return PathBuf::from(appdata).join("auto-todo").join("data");
        }
    }
    #[cfg(not(target_os = "windows"))]
    {
        if let Ok(xdg) = env::var("XDG_DATA_HOME") {
            if !xdg.trim().is_empty() {
                return PathBuf::from(xdg).join("auto-todo").join("data");
            }
        }
        if let Ok(home) = env::var("HOME") {
            return PathBuf::from(home)
                .join(".local")
                .join("share")
                .join("auto-todo")
                .join("data");
        }
    }
    env::temp_dir().join("auto-todo-data")
}

fn pick_free_port() -> Result<u16, String> {
    let listener =
        TcpListener::bind("127.0.0.1:0").map_err(|e| format!("cannot bind loopback port: {e}"))?;
    let port = listener
        .local_addr()
        .map_err(|e| format!("cannot inspect bound port: {e}"))?
        .port();
    drop(listener);
    Ok(port)
}

fn http_probe(port: u16, path: &str) -> Result<(u16, String), String> {
    let mut stream = TcpStream::connect(("127.0.0.1", port))
        .map_err(|e| format!("connect 127.0.0.1:{port} failed: {e}"))?;
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));
    let req = format!(
        "GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    stream
        .write_all(req.as_bytes())
        .map_err(|e| format!("write probe failed: {e}"))?;
    let mut buf = String::new();
    stream
        .read_to_string(&mut buf)
        .map_err(|e| format!("read probe failed: {e}"))?;
    let status = buf
        .lines()
        .next()
        .and_then(|line| line.split_whitespace().nth(1))
        .and_then(|code| code.parse::<u16>().ok())
        .ok_or_else(|| format!("malformed HTTP response on {path}"))?;
    let body = buf
        .split_once("\r\n\r\n")
        .map(|(_, b)| b.to_string())
        .unwrap_or_default();
    Ok((status, body))
}

fn wait_backend_ready(port: u16, child: &mut Child, timeout: Duration) -> Result<(), String> {
    let start = Instant::now();
    while start.elapsed() < timeout {
        if let Ok(Some(exit)) = child.try_wait() {
            return Err(format!("auto-todo-back exited early with status {exit}"));
        }
        if let Ok((200, _)) = http_probe(port, "/api/items") {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(80));
    }
    Err(format!(
        "auto-todo-back did not become ready on 127.0.0.1:{port} within {}s",
        timeout.as_secs()
    ))
}

fn content_type_for(path: &Path) -> &'static str {
    match path
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("")
        .to_ascii_lowercase()
        .as_str()
    {
        "html" | "htm" => "text/html; charset=utf-8",
        "js" | "mjs" => "application/javascript; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "json" => "application/json; charset=utf-8",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "ico" => "image/x-icon",
        "ttf" => "font/ttf",
        "woff2" => "font/woff2",
        "woff" => "font/woff",
        _ => "application/octet-stream",
    }
}

fn sanitize_rel_path(raw_path: &str) -> Option<PathBuf> {
    let clean = raw_path.split('?').next().unwrap_or(raw_path);
    let trimmed = clean.trim_start_matches('/');
    let rel = if trimmed.is_empty() {
        PathBuf::from("index.html")
    } else {
        PathBuf::from(trimmed)
    };
    let mut out = PathBuf::new();
    for comp in rel.components() {
        match comp {
            Component::Normal(p) => out.push(p),
            Component::CurDir => {}
            _ => return None,
        }
    }
    Some(out)
}

fn write_simple_response(stream: &mut TcpStream, status: &str, content_type: &str, body: &[u8]) {
    let header = format!(
        "HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\nContent-Length: {}\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n",
        body.len()
    );
    let _ = stream.write_all(header.as_bytes());
    let _ = stream.write_all(body);
}

fn proxy_api_request(
    client: &mut TcpStream,
    back_port: u16,
    method: &str,
    target: &str,
    headers: &[(String, String)],
    body: &[u8],
) {
    let mut upstream = match TcpStream::connect(("127.0.0.1", back_port)) {
        Ok(s) => s,
        Err(e) => {
            let msg = format!("{{\"ok\":false,\"err_code\":\"backend_unreachable\",\"detail\":\"{e}\"}}");
            write_simple_response(client, "502 Bad Gateway", "application/json; charset=utf-8", msg.as_bytes());
            return;
        }
    };
    let _ = upstream.set_read_timeout(Some(Duration::from_secs(30)));
    let _ = upstream.set_write_timeout(Some(Duration::from_secs(30)));

    let mut req = format!("{method} {target} HTTP/1.1\r\nHost: 127.0.0.1:{back_port}\r\nConnection: close\r\n");
    for (k, v) in headers {
        let lower = k.to_ascii_lowercase();
        if lower == "host" || lower == "connection" || lower == "accept-encoding" {
            continue;
        }
        req.push_str(&format!("{k}: {v}\r\n"));
    }
    req.push_str("\r\n");

    if upstream.write_all(req.as_bytes()).is_err() || (!body.is_empty() && upstream.write_all(body).is_err()) {
        write_simple_response(client, "502 Bad Gateway", "text/plain; charset=utf-8", b"upstream write failed");
        return;
    }

    let mut buf = [0u8; 16384];
    loop {
        match upstream.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => {
                if client.write_all(&buf[..n]).is_err() {
                    break;
                }
            }
            Err(_) => break,
        }
    }
}

fn handle_client(mut stream: TcpStream, web_root: Arc<PathBuf>, back_port: u16) {
    let _ = stream.set_read_timeout(Some(Duration::from_secs(15)));
    let mut reader = BufReader::new(match stream.try_clone() {
        Ok(s) => s,
        Err(_) => return,
    });

    let mut request_line = String::new();
    if reader.read_line(&mut request_line).unwrap_or(0) == 0 {
        return;
    }
    let mut parts = request_line.trim_end().split_whitespace();
    let method = parts.next().unwrap_or("").to_string();
    let target = parts.next().unwrap_or("/").to_string();
    if method.is_empty() {
        return;
    }

    let mut headers: Vec<(String, String)> = Vec::new();
    let mut content_length: usize = 0;
    loop {
        let mut line = String::new();
        if reader.read_line(&mut line).unwrap_or(0) == 0 {
            break;
        }
        let trimmed = line.trim_end_matches(['\r', '\n']);
        if trimmed.is_empty() {
            break;
        }
        if let Some((k, v)) = trimmed.split_once(':') {
            let key = k.trim().to_string();
            let val = v.trim().to_string();
            if key.eq_ignore_ascii_case("content-length") {
                content_length = val.parse::<usize>().unwrap_or(0);
            }
            headers.push((key, val));
        }
    }

    let mut body = vec![0u8; content_length.min(16 * 1024 * 1024)];
    if !body.is_empty() && reader.read_exact(&mut body).is_err() {
        write_simple_response(&mut stream, "400 Bad Request", "text/plain; charset=utf-8", b"incomplete body");
        return;
    }

    if target == "/api" || target.starts_with("/api/") || target.starts_with("/api?") {
        proxy_api_request(&mut stream, back_port, &method, &target, &headers, &body);
        return;
    }

    if method != "GET" && method != "HEAD" {
        write_simple_response(&mut stream, "405 Method Not Allowed", "text/plain; charset=utf-8", b"method not allowed");
        return;
    }

    let rel = match sanitize_rel_path(&target) {
        Some(r) => r,
        None => {
            write_simple_response(&mut stream, "403 Forbidden", "text/plain; charset=utf-8", b"forbidden");
            return;
        }
    };
    let candidate = web_root.join(&rel);
    let file_path = if candidate.is_file() {
        candidate
    } else {
        web_root.join("index.html")
    };

    match fs::read(&file_path) {
        Ok(bytes) => {
            let ct = content_type_for(&file_path);
            if method == "HEAD" {
                let header = format!(
                    "HTTP/1.1 200 OK\r\nContent-Type: {ct}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                    bytes.len()
                );
                let _ = stream.write_all(header.as_bytes());
            } else {
                write_simple_response(&mut stream, "200 OK", ct, &bytes);
            }
        }
        Err(_) => {
            write_simple_response(&mut stream, "404 Not Found", "text/plain; charset=utf-8", b"not found");
        }
    }
}

fn spawn_backend(bundle_dir: &Path, back_port: u16, data_dir: &Path) -> Result<Child, String> {
    let back_exe = bundle_dir.join(exe_name("auto-todo-back"));
    if !back_exe.is_file() {
        return Err(format!("missing backend binary: {}", back_exe.display()));
    }
    fs::create_dir_all(data_dir)
        .map_err(|e| format!("cannot create data dir {}: {e}", data_dir.display()))?;

    Command::new(&back_exe)
        .current_dir(bundle_dir)
        .env("PORT", back_port.to_string())
        .env("AUTO_HTTP_PORT", back_port.to_string())
        .env("AUTO_TODO_DATA", data_dir)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("failed to spawn {}: {e}", back_exe.display()))
}

fn open_browser(url: &str) {
    #[cfg(target_os = "windows")]
    {
        let _ = Command::new("cmd")
            .args(["/C", "start", "", url])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();
    }
    #[cfg(target_os = "macos")]
    {
        let _ = Command::new("open")
            .arg(url)
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        let _ = Command::new("xdg-open")
            .arg(url)
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();
    }
}

fn run_self_check() -> Result<(), String> {
    let bundle_dir = resolve_bundle_dir()?;
    let web_root = Arc::new(bundle_dir.join("web"));
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis();
    let temp_data = env::temp_dir().join(format!("auto-todo-selfcheck-{}-{stamp}", std::process::id()));

    let back_port = pick_free_port()?;
    let mut guard = ChildGuard {
        child: Some(spawn_backend(&bundle_dir, back_port, &temp_data)?),
        temp_dir: Some(temp_data),
    };
    wait_backend_ready(back_port, guard.child.as_mut().unwrap(), Duration::from_secs(15))?;

    let listener = TcpListener::bind("127.0.0.1:0")
        .map_err(|e| format!("cannot bind self-check front port: {e}"))?;
    let front_port = listener
        .local_addr()
        .map_err(|e| format!("local_addr failed: {e}"))?
        .port();

    let web_for_thread = Arc::clone(&web_root);
    thread::spawn(move || {
        for conn in listener.incoming().flatten() {
            let w = Arc::clone(&web_for_thread);
            thread::spawn(move || handle_client(conn, w, back_port));
        }
    });

    let (st_html, html) = http_probe(front_port, "/")?;
    if st_html != 200 || !html.contains("AutoTodo") {
        return Err(format!("front index check failed: HTTP {st_html}"));
    }
    let (st_items, items_body) = http_probe(front_port, "/api/items")?;
    if st_items != 200 || !items_body.contains("\"ok\":true") {
        return Err(format!("proxied /api/items check failed: HTTP {st_items}"));
    }
    let (st_trash, trash_body) = http_probe(front_port, "/api/trash")?;
    if st_trash != 200 || !trash_body.contains("\"ok\":true") {
        return Err(format!("proxied /api/trash check failed: HTTP {st_trash}"));
    }

    println!(
        "AUTOTODO_SELF_CHECK_OK version={VERSION} bundle={} front={front_port} back={back_port}",
        bundle_dir.display()
    );
    Ok(())
}

fn print_help() {
    println!(
        "AutoTodo Pro v{VERSION}\n\
         Usage:\n\
         \x20 auto-todo [--port <N>] [--data-dir <PATH>] [--no-open]\n\
         \x20 auto-todo --self-check\n\
         \x20 auto-todo --version\n"
    );
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    let mut front_port_opt: Option<u16> = None;
    let mut data_dir_opt: Option<PathBuf> = None;
    let mut no_open = false;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--version" | "-V" => {
                println!("auto-todo {VERSION}");
                return;
            }
            "--help" | "-h" => {
                print_help();
                return;
            }
            "--self-check" => {
                if let Err(err) = run_self_check() {
                    eprintln!("AUTOTODO_SELF_CHECK_FAILED: {err}");
                    std::process::exit(1);
                }
                return;
            }
            "--no-open" => {
                no_open = true;
            }
            "--port" => {
                i += 1;
                if i >= args.len() {
                    eprintln!("--port requires a numeric argument");
                    std::process::exit(2);
                }
                front_port_opt = Some(args[i].parse::<u16>().unwrap_or_else(|_| {
                    eprintln!("invalid --port: {}", args[i]);
                    std::process::exit(2);
                }));
            }
            "--data-dir" => {
                i += 1;
                if i >= args.len() {
                    eprintln!("--data-dir requires a path argument");
                    std::process::exit(2);
                }
                data_dir_opt = Some(PathBuf::from(&args[i]));
            }
            other => {
                eprintln!("unknown argument: {other}");
                print_help();
                std::process::exit(2);
            }
        }
        i += 1;
    }

    let bundle_dir = match resolve_bundle_dir() {
        Ok(d) => d,
        Err(err) => {
            eprintln!("AutoTodo startup failed: {err}");
            std::process::exit(1);
        }
    };
    let data_dir = data_dir_opt.unwrap_or_else(default_data_dir);
    let back_port = match pick_free_port() {
        Ok(p) => p,
        Err(err) => {
            eprintln!("AutoTodo startup failed: {err}");
            std::process::exit(1);
        }
    };

    let mut guard = match spawn_backend(&bundle_dir, back_port, &data_dir) {
        Ok(child) => ChildGuard {
            child: Some(child),
            temp_dir: None,
        },
        Err(err) => {
            eprintln!("AutoTodo startup failed: {err}");
            std::process::exit(1);
        }
    };

    if let Err(err) = wait_backend_ready(back_port, guard.child.as_mut().unwrap(), Duration::from_secs(15)) {
        eprintln!("AutoTodo startup failed: {err}");
        std::process::exit(1);
    }

    let bind_addr = format!("127.0.0.1:{}", front_port_opt.unwrap_or(0));
    let listener = match TcpListener::bind(&bind_addr) {
        Ok(l) => l,
        Err(err) => {
            eprintln!("AutoTodo cannot bind {bind_addr}: {err}");
            std::process::exit(1);
        }
    };
    let front_port = listener.local_addr().unwrap().port();
    let url = format!("http://127.0.0.1:{front_port}/");
    println!(
        "AUTOTODO_READY version={VERSION} url={url} back=http://127.0.0.1:{back_port} data={}",
        data_dir.display()
    );

    if !no_open {
        open_browser(&url);
    }

    let web_root = Arc::new(bundle_dir.join("web"));
    for stream in listener.incoming().flatten() {
        let w = Arc::clone(&web_root);
        thread::spawn(move || handle_client(stream, w, back_port));
    }
}
