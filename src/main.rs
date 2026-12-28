#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fs;
use std::path::PathBuf;
use tao::{
    dpi::{LogicalPosition, LogicalSize},
    event::{Event, WindowEvent},
    event_loop::{ControlFlow, EventLoopBuilder, EventLoopProxy},
    platform::windows::WindowExtWindows,
    window::{Window, WindowBuilder},
};
use wry::{
    dpi::{LogicalPosition as WryPos, LogicalSize as WrySize},
    Rect, WebContext, WebView, WebViewBuilder,
};

const APP_VERSION: &str = env!("CARGO_PKG_VERSION");
const GITHUB_RELEASES_API: &str = "https://api.github.com/repos/mattcoc/stealth-browser/releases/latest";
const GITHUB_RELEASES_URL: &str = "https://github.com/mattcoc/stealth-browser/releases/latest";

const WDA_NONE: u32 = 0x00000000;
const WDA_EXCLUDEFROMCAPTURE: u32 = 0x00000011;
const GWL_EXSTYLE: i32 = -20;
const WS_EX_LAYERED: isize = 0x00080000;
const WS_EX_TOOLWINDOW: isize = 0x00000080;
const WS_EX_APPWINDOW: isize = 0x00040000;
const LWA_ALPHA: u32 = 0x00000002;
const WM_SETICON: u32 = 0x0080;
const ICON_SMALL: usize = 0;
const ICON_BIG: usize = 1;
const IMAGE_ICON: u32 = 1;
const LR_LOADFROMFILE: u32 = 0x00000010;

const ICO_AUTOCAD: &[u8] = include_bytes!("../assets/icons/autocad.ico");
const ICO_EXCEL: &[u8] = include_bytes!("../assets/icons/excel.ico");
const ICO_VSCODE: &[u8] = include_bytes!("../assets/icons/vscode.ico");
const ICO_NOTEPAD: &[u8] = include_bytes!("../assets/icons/notepad.ico");

#[cfg(target_os = "windows")]
#[link(name = "user32")]
extern "system" {
    fn SetWindowDisplayAffinity(hwnd: isize, dw_affinity: u32) -> i32;
    fn GetWindowLongPtrW(hwnd: isize, n_index: i32) -> isize;
    fn SetWindowLongPtrW(hwnd: isize, n_index: i32, dw_new_long: isize) -> isize;
    fn SetLayeredWindowAttributes(hwnd: isize, cr_key: u32, b_alpha: u8, dw_flags: u32) -> i32;
    fn ShowWindow(hwnd: isize, n_cmd_show: i32) -> i32;
    fn LoadImageW(hinst: isize, name: *const u16, type_: u32, cx: i32, cy: i32, fu_load: u32) -> isize;
    fn SendMessageW(hwnd: isize, msg: u32, wparam: usize, lparam: isize) -> isize;
    fn DestroyIcon(hicon: isize) -> i32;
}

fn apply_disguise_icon(hwnd: isize, data_dir: &PathBuf, mode: &str) {
    let icons_dir = data_dir.join("icons");
    let _ = fs::create_dir_all(&icons_dir);
    let (fname, bytes) = match mode {
        "excel" => ("excel.ico", ICO_EXCEL),
        "vscode" => ("vscode.ico", ICO_VSCODE),
        "notepad" => ("notepad.ico", ICO_NOTEPAD),
        _ => ("autocad.ico", ICO_AUTOCAD),
    };
    let ico_path = icons_dir.join(fname);
    if !ico_path.exists() {
        let _ = fs::write(&ico_path, bytes);
    }
    #[cfg(target_os = "windows")]
    unsafe {
        let wide: Vec<u16> = ico_path.to_string_lossy().encode_utf16().chain(std::iter::once(0)).collect();
        let hicon_big = LoadImageW(0, wide.as_ptr(), IMAGE_ICON, 48, 48, LR_LOADFROMFILE);
        let hicon_small = LoadImageW(0, wide.as_ptr(), IMAGE_ICON, 16, 16, LR_LOADFROMFILE);
        if hicon_big != 0 {
            let old = SendMessageW(hwnd, WM_SETICON, ICON_BIG, hicon_big);
            if old != 0 {
                DestroyIcon(old);
            }
        }
        if hicon_small != 0 {
            let old = SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hicon_small);
            if old != 0 {
                DestroyIcon(old);
            }
        }
    }
}

#[cfg(target_os = "windows")]
#[link(name = "shell32")]
extern "system" {
    fn SetCurrentProcessExplicitAppUserModelID(app_id: *const u16) -> i32;
}

fn set_app_user_model_id(app_id: &str) {
    #[cfg(target_os = "windows")]
    unsafe {
        let wide: Vec<u16> = app_id.encode_utf16().chain(std::iter::once(0)).collect();
        let _ = SetCurrentProcessExplicitAppUserModelID(wide.as_ptr());
    }
}

fn set_capture_protection(hwnd: isize, enable: bool) {
    #[cfg(target_os = "windows")]
    unsafe {
        let affinity = if enable { WDA_EXCLUDEFROMCAPTURE } else { WDA_NONE };
        let _ = SetWindowDisplayAffinity(hwnd, affinity);
    }
}

fn set_window_opacity(hwnd: isize, percent: u8) {
    #[cfg(target_os = "windows")]
    unsafe {
        let ex_style = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
        if percent >= 100 {
            SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex_style & !WS_EX_LAYERED);
        } else {
            SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex_style | WS_EX_LAYERED);
            let alpha = ((percent.clamp(35, 100) as u32 * 255) / 100) as u8;
            let _ = SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA);
        }
    }
}

fn set_ghost_taskbar(hwnd: isize, ghost: bool) {
    #[cfg(target_os = "windows")]
    unsafe {
        let ex_style = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
        let new_style = if ghost {
            (ex_style | WS_EX_TOOLWINDOW) & !WS_EX_APPWINDOW
        } else {
            (ex_style & !WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
        };
        ShowWindow(hwnd, 0); // SW_HIDE briefly so taskbar refreshes button state
        SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new_style);
        ShowWindow(hwnd, 5); // SW_SHOW
    }
}

#[derive(Clone, Serialize, Deserialize)]
struct Bookmark {
    title: String,
    url: String,
}

#[derive(Clone, Serialize, Deserialize)]
struct HistoryItem {
    title: String,
    url: String,
    time: String,
}

#[derive(Clone, Serialize, Deserialize)]
struct Settings {
    disguise_mode: String,
    ghost_taskbar: bool,
    opacity: u8,
    home_url: String,
    search_engine: String,
    show_bookmarks_bar: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            disguise_mode: "autocad".to_string(),
            ghost_taskbar: false,
            opacity: 100,
            home_url: "https://www.google.com".to_string(),
            search_engine: "Google".to_string(),
            show_bookmarks_bar: true,
        }
    }
}

#[derive(Clone, Serialize)]
struct TabMeta {
    id: u32,
    title: String,
    url: String,
}

#[derive(Serialize)]
struct UiState<'a> {
    tabs: Vec<TabMeta>,
    active_tab: u32,
    active_url: String,
    stealth: bool,
    settings: &'a Settings,
    bookmarks: &'a Vec<Bookmark>,
    history: &'a Vec<HistoryItem>,
    update_version: Option<String>,
}

enum UserEvent {
    IpcMessage(String),
    TabTitleChanged(u32, String),
    TabUrlChanged(u32, String),
    OpenNewTab(String),
    UpdateAvailable(String, String),
}

fn get_data_dir() -> PathBuf {
    let base = std::env::var("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|_| std::env::temp_dir());
    let dir = base.join("Autodesk").join("AutoCAD_2026_Cache");
    let _ = fs::create_dir_all(&dir);
    dir
}

fn load_json<T: for<'de> Deserialize<'de>>(path: &PathBuf, default: T) -> T {
    fs::read_to_string(path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or(default)
}

fn save_json<T: Serialize>(path: &PathBuf, data: &T) {
    if let Ok(s) = serde_json::to_string_pretty(data) {
        let _ = fs::write(path, s);
    }
}

fn parse_version(v: &str) -> Vec<u32> {
    v.trim()
        .trim_start_matches(['v', 'V'])
        .split('-')
        .next()
        .unwrap_or("0")
        .split('.')
        .map(|s| s.parse::<u32>().unwrap_or(0))
        .collect()
}

fn check_github_updates(proxy: EventLoopProxy<UserEvent>) {
    std::thread::spawn(move || {
        if let Ok(resp) = ureq::get(GITHUB_RELEASES_API)
            .set("User-Agent", &format!("StealthBrowser/{}", APP_VERSION))
            .timeout(std::time::Duration::from_secs(10))
            .call()
        {
            if let Ok(json) = resp.into_json::<serde_json::Value>() {
                if let Some(tag) = json.get("tag_name").and_then(|t| t.as_str()) {
                    if parse_version(tag) > parse_version(APP_VERSION) {
                        let url = json
                            .get("html_url")
                            .and_then(|u| u.as_str())
                            .unwrap_or(GITHUB_RELEASES_URL)
                            .to_string();
                        let _ = proxy.send_event(UserEvent::UpdateAvailable(
                            tag.trim_start_matches(['v', 'V']).to_string(),
                            url,
                        ));
                    }
                }
            }
        }
    });
}

fn disguise_window_title(mode: &str, tab_title: &str) -> String {
    match mode {
        "excel" => "Book1.xlsx - Excel".to_string(),
        "vscode" => "main.py - workspace - Visual Studio Code".to_string(),
        "notepad" => "notes.txt - Notepad".to_string(),
        "dynamic" => format!("{} — Mozilla Firefox", tab_title),
        _ => "Autodesk AutoCAD 2026 - [Drawing1.dwg]".to_string(),
    }
}

fn resolve_url_or_search(input: &str, engine: &str) -> String {
    let trimmed = input.trim();
    if trimmed.is_empty() {
        return "https://www.google.com".to_string();
    }
    if (trimmed.contains('.') || trimmed.starts_with("localhost")) && !trimmed.contains(' ') {
        if trimmed.starts_with("http://") || trimmed.starts_with("https://") {
            trimmed.to_string()
        } else {
            format!("https://{}", trimmed)
        }
    } else {
        let base = match engine {
            "DuckDuckGo" => "https://duckduckgo.com/?q=",
            "Brave" => "https://search.brave.com/search?q=",
            "Bing" => "https://www.bing.com/search?q=",
            _ => "https://www.google.com/search?q=",
        };
        let encoded: String = trimmed
            .bytes()
            .map(|b| match b {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' => (b as char).to_string(),
                b' ' => "+".to_string(),
                _ => format!("%{:02X}", b),
            })
            .collect();
        format!("{}{}", base, encoded)
    }
}

fn main() {
    set_app_user_model_id("Autodesk.AutoCAD.2026.Stealth");

    let data_dir = get_data_dir();
    let settings_file = data_dir.join("settings.json");
    let bookmarks_file = data_dir.join("bookmarks.json");
    let history_file = data_dir.join("history.json");

    let mut settings: Settings = load_json(&settings_file, Settings::default());
    let mut bookmarks: Vec<Bookmark> = load_json(
        &bookmarks_file,
        vec![
            Bookmark { title: "Google".into(), url: "https://www.google.com".into() },
            Bookmark { title: "YouTube".into(), url: "https://www.youtube.com".into() },
            Bookmark { title: "ChatGPT".into(), url: "https://chatgpt.com".into() },
            Bookmark { title: "GitHub".into(), url: "https://github.com".into() },
        ],
    );
    let mut history: Vec<HistoryItem> = load_json(&history_file, Vec::new());

    let event_loop = EventLoopBuilder::<UserEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();

    let window: Window = WindowBuilder::new()
        .with_title(disguise_window_title(&settings.disguise_mode, "New Tab"))
        .with_inner_size(LogicalSize::new(1280.0, 820.0))
        .build(&event_loop)
        .expect("Failed to create window");

    let hwnd = window.hwnd() as isize;
    apply_disguise_icon(hwnd, &data_dir, &settings.disguise_mode);
    let mut stealth_enabled = true;
    set_capture_protection(hwnd, stealth_enabled);
    if settings.opacity < 100 {
        set_window_opacity(hwnd, settings.opacity);
    }
    if settings.ghost_taskbar {
        set_ghost_taskbar(hwnd, true);
        set_capture_protection(hwnd, stealth_enabled);
    }

    let mut web_context = WebContext::new(Some(data_dir.join("webview2_profile")));

    // Top Chrome Bar WebView
    let ipc_proxy = proxy.clone();
    let chrome_height = if settings.show_bookmarks_bar { 108.0 } else { 80.0 };
    let win_size = window.inner_size().to_logical::<f64>(window.scale_factor());

    let ui_webview = WebViewBuilder::new_with_web_context(&mut web_context)
        .with_html(include_str!("ui.html"))
        .with_bounds(Rect {
            position: WryPos::new(0.0, 0.0).into(),
            size: WrySize::new(win_size.width, chrome_height).into(),
        })
        .with_ipc_handler(move |req| {
            let _ = ipc_proxy.send_event(UserEvent::IpcMessage(req.body().to_string()));
        })
        .build_as_child(&window)
        .expect("Failed to create UI WebView");

    let mut tabs: HashMap<u32, WebView> = HashMap::new();
    let mut tab_metas: Vec<TabMeta> = Vec::new();
    let mut next_tab_id: u32 = 1;
    let mut active_tab: u32 = 0;
    let mut overlay_open = false;
    let mut update_info: Option<(String, String)> = None;

    let spawn_tab = |id: u32,
                     url: String,
                     win: &Window,
                     ctx: &mut WebContext,
                     prx: EventLoopProxy<UserEvent>,
                     top_offset: f64|
     -> WebView {
        let sz = win.inner_size().to_logical::<f64>(win.scale_factor());
        let p_title = prx.clone();
        let p_nav = prx.clone();
        let p_new = prx.clone();

        WebViewBuilder::new_with_web_context(ctx)
            .with_url(&url)
            .with_bounds(Rect {
                position: WryPos::new(0.0, top_offset).into(),
                size: WrySize::new(sz.width, (sz.height - top_offset).max(10.0)).into(),
            })
            .with_document_title_changed_handler(move |title| {
                let _ = p_title.send_event(UserEvent::TabTitleChanged(id, title));
            })
            .with_navigation_handler(move |nav_url| {
                let _ = p_nav.send_event(UserEvent::TabUrlChanged(id, nav_url));
                true
            })
            .with_new_window_req_handler(move |popup_url| {
                let _ = p_new.send_event(UserEvent::OpenNewTab(popup_url));
                false
            })
            .build_as_child(win)
            .expect("Failed to build tab WebView")
    };

    // Create initial tab
    let first_id = next_tab_id;
    next_tab_id += 1;
    let first_wv = spawn_tab(
        first_id,
        settings.home_url.clone(),
        &window,
        &mut web_context,
        proxy.clone(),
        chrome_height,
    );
    tabs.insert(first_id, first_wv);
    tab_metas.push(TabMeta {
        id: first_id,
        title: "New Tab".into(),
        url: settings.home_url.clone(),
    });
    active_tab = first_id;

    // Background update check on startup
    check_github_updates(proxy.clone());

    let sync_ui = |ui_wv: &WebView,
                   metas: &Vec<TabMeta>,
                   act_id: u32,
                   stealth: bool,
                   cfg: &Settings,
                   bms: &Vec<Bookmark>,
                   hist: &Vec<HistoryItem>,
                   upd: &Option<(String, String)>| {
        let act_url = metas
            .iter()
            .find(|t| t.id == act_id)
            .map(|t| t.url.clone())
            .unwrap_or_default();
        let state = UiState {
            tabs: metas.clone(),
            active_tab: act_id,
            active_url: act_url,
            stealth,
            settings: cfg,
            bookmarks: bms,
            history: hist,
            update_version: upd.as_ref().map(|(v, _)| v.clone()),
        };
        if let Ok(json) = serde_json::to_string(&state) {
            let _ = ui_wv.evaluate_script(&format!("window.updateUI && window.updateUI({});", json));
        }
    };

    let relayout = |win: &Window,
                    ui_wv: &WebView,
                    all_tabs: &HashMap<u32, WebView>,
                    act_id: u32,
                    cfg: &Settings,
                    is_overlay: bool| {
        let sz = win.inner_size().to_logical::<f64>(win.scale_factor());
        let top_h = if cfg.show_bookmarks_bar { 108.0 } else { 80.0 };
        if is_overlay {
            let _ = ui_wv.set_bounds(Rect {
                position: WryPos::new(0.0, 0.0).into(),
                size: WrySize::new(sz.width, sz.height).into(),
            });
            for wv in all_tabs.values() {
                let _ = wv.set_visible(false);
            }
        } else {
            let _ = ui_wv.set_bounds(Rect {
                position: WryPos::new(0.0, 0.0).into(),
                size: WrySize::new(sz.width, top_h).into(),
            });
            for (&tid, wv) in all_tabs.iter() {
                if tid == act_id {
                    let _ = wv.set_bounds(Rect {
                        position: WryPos::new(0.0, top_h).into(),
                        size: WrySize::new(sz.width, (sz.height - top_h).max(10.0)).into(),
                    });
                    let _ = wv.set_visible(true);
                } else {
                    let _ = wv.set_visible(false);
                }
            }
        }
    };

    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::Wait;

        match event {
            Event::WindowEvent {
                event: WindowEvent::CloseRequested,
                ..
            } => {
                *control_flow = ControlFlow::Exit;
            }
            Event::WindowEvent {
                event: WindowEvent::Resized(_),
                ..
            } => {
                relayout(&window, &ui_webview, &tabs, active_tab, &settings, overlay_open);
            }
            Event::UserEvent(user_evt) => match user_evt {
                UserEvent::TabTitleChanged(tid, title) => {
                    if let Some(m) = tab_metas.iter_mut().find(|t| t.id == tid) {
                        m.title = title.clone();
                    }
                    if tid == active_tab {
                        window.set_title(&disguise_window_title(&settings.disguise_mode, &title));
                    }
                    sync_ui(
                        &ui_webview,
                        &tab_metas,
                        active_tab,
                        stealth_enabled,
                        &settings,
                        &bookmarks,
                        &history,
                        &update_info,
                    );
                }
                UserEvent::TabUrlChanged(tid, url) => {
                    if !url.starts_with("about:") {
                        if let Some(m) = tab_metas.iter_mut().find(|t| t.id == tid) {
                            m.url = url.clone();
                            let entry = HistoryItem {
                                title: m.title.clone(),
                                url: url.clone(),
                                time: "Recent".into(),
                            };
                            if history.first().map(|h| &h.url) != Some(&url) {
                                history.insert(0, entry);
                                history.truncate(300);
                                save_json(&history_file, &history);
                            }
                        }
                        sync_ui(
                            &ui_webview,
                            &tab_metas,
                            active_tab,
                            stealth_enabled,
                            &settings,
                            &bookmarks,
                            &history,
                            &update_info,
                        );
                    }
                }
                UserEvent::OpenNewTab(target_url) => {
                    let tid = next_tab_id;
                    next_tab_id += 1;
                    let top_h = if settings.show_bookmarks_bar { 108.0 } else { 80.0 };
                    let wv = spawn_tab(
                        tid,
                        target_url.clone(),
                        &window,
                        &mut web_context,
                        proxy.clone(),
                        top_h,
                    );
                    tabs.insert(tid, wv);
                    tab_metas.push(TabMeta {
                        id: tid,
                        title: "Loading...".into(),
                        url: target_url,
                    });
                    active_tab = tid;
                    relayout(&window, &ui_webview, &tabs, active_tab, &settings, overlay_open);
                    sync_ui(
                        &ui_webview,
                        &tab_metas,
                        active_tab,
                        stealth_enabled,
                        &settings,
                        &bookmarks,
                        &history,
                        &update_info,
                    );
                }
                UserEvent::UpdateAvailable(ver, url) => {
                    update_info = Some((ver, url));
                    sync_ui(
                        &ui_webview,
                        &tab_metas,
                        active_tab,
                        stealth_enabled,
                        &settings,
                        &bookmarks,
                        &history,
                        &update_info,
                    );
                }
                UserEvent::IpcMessage(raw) => {
                    if let Ok(msg) = serde_json::from_str::<serde_json::Value>(&raw) {
                        let cmd = msg.get("cmd").and_then(|c| c.as_str()).unwrap_or("");
                        match cmd {
                            "navigate" => {
                                if let Some(u) = msg.get("url").and_then(|u| u.as_str()) {
                                    let final_url = resolve_url_or_search(u, &settings.search_engine);
                                    if let Some(wv) = tabs.get(&active_tab) {
                                        let _ = wv.load_url(&final_url);
                                    }
                                }
                            }
                            "back" => {
                                if let Some(wv) = tabs.get(&active_tab) {
                                    let _ = wv.evaluate_script("history.back();");
                                }
                            }
                            "forward" => {
                                if let Some(wv) = tabs.get(&active_tab) {
                                    let _ = wv.evaluate_script("history.forward();");
                                }
                            }
                            "reload" => {
                                if let Some(wv) = tabs.get(&active_tab) {
                                    let _ = wv.evaluate_script("location.reload();");
                                }
                            }
                            "home" => {
                                if let Some(wv) = tabs.get(&active_tab) {
                                    let _ = wv.load_url(&settings.home_url);
                                }
                            }
                            "new_tab" => {
                                let _ = proxy.send_event(UserEvent::OpenNewTab(settings.home_url.clone()));
                            }
                            "switch_tab" => {
                                if let Some(id) = msg.get("id").and_then(|i| i.as_u64()) {
                                    active_tab = id as u32;
                                    relayout(&window, &ui_webview, &tabs, active_tab, &settings, overlay_open);
                                    sync_ui(
                                        &ui_webview,
                                        &tab_metas,
                                        active_tab,
                                        stealth_enabled,
                                        &settings,
                                        &bookmarks,
                                        &history,
                                        &update_info,
                                    );
                                }
                            }
                            "close_tab" => {
                                if let Some(id) = msg.get("id").and_then(|i| i.as_u64()) {
                                    let tid = id as u32;
                                    if tab_metas.len() > 1 {
                                        tabs.remove(&tid);
                                        tab_metas.retain(|t| t.id != tid);
                                        if active_tab == tid {
                                            active_tab = tab_metas.last().map(|t| t.id).unwrap_or(0);
                                        }
                                        relayout(&window, &ui_webview, &tabs, active_tab, &settings, overlay_open);
                                        sync_ui(
                                            &ui_webview,
                                            &tab_metas,
                                            active_tab,
                                            stealth_enabled,
                                            &settings,
                                            &bookmarks,
                                            &history,
                                            &update_info,
                                        );
                                    }
                                }
                            }
                            "toggle_stealth" => {
                                stealth_enabled = !stealth_enabled;
                                set_capture_protection(hwnd, stealth_enabled);
                                sync_ui(
                                    &ui_webview,
                                    &tab_metas,
                                    active_tab,
                                    stealth_enabled,
                                    &settings,
                                    &bookmarks,
                                    &history,
                                    &update_info,
                                );
                            }
                            "set_overlay" => {
                                overlay_open = msg.get("open").and_then(|o| o.as_bool()).unwrap_or(false);
                                relayout(&window, &ui_webview, &tabs, active_tab, &settings, overlay_open);
                                sync_ui(
                                    &ui_webview,
                                    &tab_metas,
                                    active_tab,
                                    stealth_enabled,
                                    &settings,
                                    &bookmarks,
                                    &history,
                                    &update_info,
                                );
                            }
                            "add_bookmark" => {
                                if let Some(m) = tab_metas.iter().find(|t| t.id == active_tab) {
                                    bookmarks.push(Bookmark {
                                        title: m.title.chars().take(20).collect(),
                                        url: m.url.clone(),
                                    });
                                    save_json(&bookmarks_file, &bookmarks);
                                    sync_ui(
                                        &ui_webview,
                                        &tab_metas,
                                        active_tab,
                                        stealth_enabled,
                                        &settings,
                                        &bookmarks,
                                        &history,
                                        &update_info,
                                    );
                                }
                            }
                            "remove_bookmark" => {
                                if let Some(idx) = msg.get("index").and_then(|i| i.as_u64()) {
                                    let i = idx as usize;
                                    if i < bookmarks.len() {
                                        bookmarks.remove(i);
                                        save_json(&bookmarks_file, &bookmarks);
                                        sync_ui(
                                            &ui_webview,
                                            &tab_metas,
                                            active_tab,
                                            stealth_enabled,
                                            &settings,
                                            &bookmarks,
                                            &history,
                                            &update_info,
                                        );
                                    }
                                }
                            }
                            "clear_history" => {
                                history.clear();
                                save_json(&history_file, &history);
                                sync_ui(
                                    &ui_webview,
                                    &tab_metas,
                                    active_tab,
                                    stealth_enabled,
                                    &settings,
                                    &bookmarks,
                                    &history,
                                    &update_info,
                                );
                            }
                            "check_updates" => {
                                check_github_updates(proxy.clone());
                            }
                            "open_update" => {
                                let url = update_info
                                    .as_ref()
                                    .map(|(_, u)| u.clone())
                                    .unwrap_or_else(|| GITHUB_RELEASES_URL.to_string());
                                let _ = proxy.send_event(UserEvent::OpenNewTab(url));
                            }
                            "update_settings" => {
                                let prev_ghost = settings.ghost_taskbar;
                                if let Some(dm) = msg.get("disguise_mode").and_then(|v| v.as_str()) {
                                    settings.disguise_mode = dm.to_string();
                                    apply_disguise_icon(hwnd, &data_dir, &settings.disguise_mode);
                                }
                                if let Some(gt) = msg.get("ghost_taskbar").and_then(|v| v.as_bool()) {
                                    settings.ghost_taskbar = gt;
                                }
                                if let Some(op) = msg.get("opacity").and_then(|v| v.as_u64()) {
                                    settings.opacity = op as u8;
                                    set_window_opacity(hwnd, settings.opacity);
                                }
                                if let Some(hu) = msg.get("home_url").and_then(|v| v.as_str()) {
                                    settings.home_url = hu.to_string();
                                }
                                if let Some(se) = msg.get("search_engine").and_then(|v| v.as_str()) {
                                    settings.search_engine = se.to_string();
                                }
                                if let Some(sb) = msg.get("show_bookmarks_bar").and_then(|v| v.as_bool()) {
                                    settings.show_bookmarks_bar = sb;
                                }
                                if settings.ghost_taskbar != prev_ghost {
                                    set_ghost_taskbar(hwnd, settings.ghost_taskbar);
                                    set_capture_protection(hwnd, stealth_enabled);
                                }
                                let cur_title = tab_metas
                                    .iter()
                                    .find(|t| t.id == active_tab)
                                    .map(|t| t.title.as_str())
                                    .unwrap_or("New Tab");
                                window.set_title(&disguise_window_title(&settings.disguise_mode, cur_title));
                                save_json(&settings_file, &settings);
                                relayout(&window, &ui_webview, &tabs, active_tab, &settings, overlay_open);
                                sync_ui(
                                    &ui_webview,
                                    &tab_metas,
                                    active_tab,
                                    stealth_enabled,
                                    &settings,
                                    &bookmarks,
                                    &history,
                                    &update_info,
                                );
                            }
                            _ => {}
                        }
                    }
                }
            },
            _ => {}
        }
    });
}
