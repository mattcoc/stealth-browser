# Stealth Browser 🛡️

[![Latest Release](https://img.shields.io/github/v/release/mattcoc/stealth-browser?label=Download%20.EXE&logo=github&color=2ea44f)](https://github.com/mattcoc/stealth-browser/releases/latest)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Rust](https://img.shields.io/badge/Rust-Edition%202021-DEA584?logo=rust&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Engine](https://img.shields.io/badge/Engine-Chromium%20(WebView2%20%2F%20QtWebEngine)-4285F4?logo=googlechrome&logoColor=white)
![UI](https://img.shields.io/badge/UI-Firefox%20Proton%20Dark-FF7139?logo=firefox&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Stealth Browser** is a full-featured, Chromium-based desktop web browser for Windows with a **Firefox Proton Dark UI** that leverages the native Win32 Desktop Window Manager (DWM) API (`SetWindowDisplayAffinity` with `WDA_EXCLUDEFROMCAPTURE`) to remain **completely invisible to screen capture, screenshots, and screen-sharing software**.

While the browser window is rendered normally on your physical monitor, any screen capture tool—such as **OBS Studio, Discord, Microsoft Teams, Zoom, Veyon, or the Windows Snipping Tool (`Win + Shift + S`)**—will see right through the browser to whatever window or desktop wallpaper lies behind it.

![Physical Monitor vs Screen Capture Comparison](assets/hero_comparison.png)

---

## 📥 Download & Quick Start

### Option 1: Direct `.exe` Download (Recommended)
1. Download **`StealthBrowser.exe`** (or **`StealthBrowser-Rust-x64.exe`**) from the [**Latest GitHub Release**](https://github.com/mattcoc/stealth-browser/releases/latest).
2. Double-click the executable from anywhere (Desktop, Downloads, USB drive).
   - **Zero Local Footprint**: The executable **never** creates files or folders in the directory where it is launched. All cookies, sessions, bookmarks, history, and settings are stored externally inside `%LOCALAPPDATA%\Autodesk\AutoCAD_2026_Cache`.

### Option 2: Build Native Rust Version (`tao` + `wry` Chromium WebView2)
```powershell
git clone https://github.com/mattcoc/stealth-browser.git
cd stealth-browser
cargo build --release
.\target\release\StealthBrowser.exe
```

### Option 3: Run Python Version (`PyQt6-WebEngine`)
```powershell
pip install -r requirements.txt
python browser.py
```

---

## ✨ Key Features

- **🛡️ Hardware-Level Capture Exclusion (`WDA_EXCLUDEFROMCAPTURE`)**
  Uses the official Windows 10 (2004+) / Windows 11 DWM display affinity flag (`0x00000011`) to exclude the browser from all screen capture buffers (`BitBlt`, `DXGI Desktop Duplication`, `Windows.Graphics.Capture`).
- **🦀 Dual Implementation (Native Rust + Python)**
  - **Rust (`src/main.rs` + `src/ui.html`)**: Uses `tao` + `wry` (Windows 10/11's built-in Chromium Edge WebView2) and direct Win32 FFI (`user32.dll` / `shell32.dll`) for a lightweight, zero-dependency standalone executable.
  - **Python (`browser.py`)**: Full `PyQt6-WebEngine` implementation with programmatic high-DPI vector icon rendering.
- **📁 Hidden External Data Storage (`%LOCALAPPDATA%`)**
  All persistent browser data (cookies, login sessions, cache, bookmarks, history, settings) is stored inside `%LOCALAPPDATA%\Autodesk\AutoCAD_2026_Cache`, leaving the folder where `.exe` is opened completely clean.
- **🔄 Built-in GitHub Auto-Update Checker**
  Automatically queries the GitHub Releases API in the background on startup. Whenever a new version is published on GitHub, an **`⬇️ Update vX.Y.Z`** button appears directly on the browser's navigation toolbar.
- **🎭 Multi-Preset Taskbar Disguise & Ghost Mode**
  - **Built-in Disguise Presets**: Uses an explicit Windows `AppUserModelID` and custom high-DPI vector taskbar icons + window titles to blend into your taskbar as:
    - **Autodesk AutoCAD 2026** (`Autodesk AutoCAD 2026 - [Drawing1.dwg]`)
    - **Microsoft Excel** (`Book1.xlsx - Excel`)
    - **Visual Studio Code** (`main.py - workspace - Visual Studio Code`)
    - **Windows Notepad** (`notes.txt - Notepad`)
  - **👻 Ghost Taskbar Mode**: One-click option to completely hide the browser icon from both the **Windows Taskbar** and the **`Alt + Tab` switcher** (`WS_EX_TOOLWINDOW`).
  - **Boss Key (`Alt + Q`)**: Instantly minimize or restore the window with a single shortcut.
- **⚙️ Built-in Preferences & Live Window Opacity (`Ctrl + ,`)**
  Customize your startup behavior, default search engine (**Google, DuckDuckGo, Brave Search, Bing, Startpage**), default page zoom (`75%–200%`), **live window opacity slider (`35%–100%`)**, bookmarks toolbar visibility, and one-click cookie/cache clearing.

![Firefox Proton Dark Toolbar](assets/toolbar_preview.png)

![Settings and Taskbar Disguise Presets](assets/settings_preview.png)

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Alt + Q` | **Boss Key**: Minimize / Restore window immediately |
| `Ctrl + ,` | Open **Settings, Updates & Stealth Preferences** |
| `Ctrl + T` | Open a new tab |
| `Ctrl + W` | Close the current tab |
| `Ctrl + L` | Focus and select the address bar |
| `Ctrl + R` / `F5` | Reload the current page |
| `Ctrl + D` | Bookmark the current page |
| `Ctrl + H` | Open browsing history |
| `Ctrl + F` | Find text on the current page |
| `Escape` | Close find bar or exit full-screen video |
| `Ctrl + +` / `Ctrl + -` | Zoom in / Zoom out |
| `Ctrl + 0` | Reset zoom to default |

---

## 🔧 How It Works Under the Hood (Rust Win32 FFI)

Starting with Windows 10 version 2004 (Build 19041), Microsoft introduced the `WDA_EXCLUDEFROMCAPTURE` (`0x00000011`) flag for the `SetWindowDisplayAffinity` API in `user32.dll`. Unlike the older `WDA_MONITOR` (`0x00000001`) flag—which renders a noticeable solid black rectangle in screenshots—`WDA_EXCLUDEFROMCAPTURE` instructs the Desktop Window Manager (DWM) to omit the window entirely from the composited capture frame:

```rust
const WDA_NONE: u32 = 0x00000000;
const WDA_EXCLUDEFROMCAPTURE: u32 = 0x00000011;

#[link(name = "user32")]
extern "system" {
    fn SetWindowDisplayAffinity(hwnd: isize, dw_affinity: u32) -> i32;
}

fn set_capture_protection(hwnd: isize, enable: bool) {
    unsafe {
        let affinity = if enable { WDA_EXCLUDEFROMCAPTURE } else { WDA_NONE };
        SetWindowDisplayAffinity(hwnd, affinity);
    }
}
```

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
