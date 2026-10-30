# Stealth Browser 🛡️

[![Latest Release](https://img.shields.io/github/v/release/mattcoc/stealth-browser?label=Download%20.EXE&logo=github&color=2ea44f)](https://github.com/mattcoc/stealth-browser/releases/latest)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Engine](https://img.shields.io/badge/Engine-Chromium%20(QtWebEngine)-4285F4?logo=googlechrome&logoColor=white)
![UI](https://img.shields.io/badge/UI-Firefox%20Proton%20Dark-FF7139?logo=firefox&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Stealth Browser** is a full-featured, Chromium-based desktop web browser for Windows with a **Firefox Proton Dark UI** that leverages the native Win32 Desktop Window Manager (DWM) API (`SetWindowDisplayAffinity` with `WDA_EXCLUDEFROMCAPTURE`) to remain **completely invisible to screen capture, screenshots, and screen-sharing software**.

While the browser window is rendered normally on your physical monitor, any screen capture tool—such as **OBS Studio, Discord, Microsoft Teams, Zoom, Veyon, or the Windows Snipping Tool (`Win + Shift + S`)**—will see right through the browser to whatever window or desktop wallpaper lies behind it.

![Physical Monitor vs Screen Capture Comparison](assets/hero_comparison.png)

---

## 📥 Download & Quick Start

### Option 1: Direct `.exe` Download (Recommended)
1. Download **`StealthBrowser.exe`** (or the full standalone `.zip` bundle) from the [**Latest GitHub Release**](https://github.com/mattcoc/stealth-browser/releases/latest).
2. Double-click **`StealthBrowser.exe`** (disguised with the **Autodesk AutoCAD 2026** icon and metadata).

### Option 2: Run from Source
```powershell
git clone https://github.com/mattcoc/stealth-browser.git
cd stealth-browser
pip install -r requirements.txt
python browser.py
```

---

## ✨ Key Features

- **🛡️ Hardware-Level Capture Exclusion (`WDA_EXCLUDEFROMCAPTURE`)**
  Uses the official Windows 10 (2004+) / Windows 11 DWM display affinity flag (`0x00000011`) to exclude the browser from all screen capture buffers (`BitBlt`, `DXGI Desktop Duplication`, `Windows.Graphics.Capture`).
- **🔄 Built-in GitHub Auto-Update Checker**
  Automatically queries the GitHub Releases API in the background on startup (configurable in Settings). Whenever a new version is published on GitHub, an **`⬇️ Update vX.Y.Z`** button appears directly on the browser's navigation toolbar for one-click downloading.
- **🎭 Multi-Preset Taskbar Disguise & Ghost Mode**
  - **Built-in Disguise Presets**: Uses an explicit Windows `AppUserModelID` and custom high-DPI vector taskbar icons + window titles to blend into your taskbar as:
    - **Autodesk AutoCAD 2026** (`Autodesk AutoCAD 2026 - [Drawing1.dwg]`)
    - **Microsoft Excel** (`Book1.xlsx - Excel`)
    - **Visual Studio Code** (`main.py - workspace - Visual Studio Code`)
    - **Windows Notepad** (`notes.txt - Notepad`)
  - **👻 Ghost Taskbar Mode**: One-click option to completely hide the browser icon from both the **Windows Taskbar** and the **`Alt + Tab` switcher**.
  - **Boss Key (`Alt + Q`)**: Instantly minimize or restore the window with a single shortcut.
- **⚙️ Built-in Preferences & Live Window Opacity (`Ctrl + ,`)**
  Customize your startup behavior, default search engine (**Google, DuckDuckGo, Brave Search, Bing, Startpage**), default page zoom (`75%–200%`), **live window opacity slider (`35%–100%`)**, bookmarks toolbar visibility, and one-click cookie/cache clearing.
- **🔒 Child Popup & Dialog Protection**
  Includes a global Qt event filter (`WindowProtectionFilter`) that automatically applies `WDA_EXCLUDEFROMCAPTURE` to every right-click context menu (`QMenu`) and dialog box (`QDialog`) spawned by the browser.
- **⚡ Real-Time Stealth Toggle**
  Switch screen-capture invisibility **ON** or **OFF** on the fly with a single click from the navigation toolbar without restarting the browser.
- **🌐 Full Everyday Chromium Browser with Firefox Proton UI**
  - **Multi-Tab Browsing**: Floating Proton pill tabs with live website favicons, `target="_blank"` / `window.open()` popup interception into new tabs, clean media teardown on tab close, and full-screen HTML5 video support.
  - **Persistent User Profile**: Automatically saves cookies, login sessions, `localStorage`, and cache locally inside `user_data/` so you stay signed in across restarts.
  - **Bookmarks Bar & History Manager**: One-click bookmarking (`★` / `Ctrl+D`), interactive bookmarks bar, and searchable browsing history (`Ctrl+H`).
  - **Built-in Download Manager**: Native file download handling with progress indicator.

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

## 🔧 How It Works Under the Hood

Starting with Windows 10 version 2004 (Build 19041), Microsoft introduced the `WDA_EXCLUDEFROMCAPTURE` (`0x00000011`) flag for the `SetWindowDisplayAffinity` API in `user32.dll`. Unlike the older `WDA_MONITOR` (`0x00000001`) flag—which renders a noticeable solid black rectangle in screenshots—`WDA_EXCLUDEFROMCAPTURE` instructs the Desktop Window Manager (DWM) to omit the window entirely from the composited capture frame:

```python
import ctypes

WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

def set_window_capture_protection(hwnd: int, enable: bool = True) -> bool:
    affinity = WDA_EXCLUDEFROMCAPTURE if enable else WDA_NONE
    return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(hwnd), affinity))
```

### Why Build a Dedicated Browser?
Windows enforces a strict security boundary on `SetWindowDisplayAffinity`: **the target `HWND` must belong to the calling process** (calling it on an external `chrome.exe` window returns `ERROR_ACCESS_DENIED` unless using invasive DLL injection).

By embedding Chromium directly within our own process via **`PyQt6-WebEngine`**, **Stealth Browser** owns the top-level window handle and all child popup handles, enabling clean, native, and 100% reliable capture exclusion without process injection.

---

## 🧪 How to Verify It Works

1. Open **Stealth Browser** and ensure the top-right toggle button says **`🛡️ Stealth: ON`** (green).
2. Press **`Win + Shift + S`** (Windows Snipping Tool) or **`PrtScn`**, or add a *Display Capture* source in **OBS Studio** / **Discord**.
3. Look at the captured image or stream preview: the browser window will be completely invisible, revealing the desktop or applications behind it.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
