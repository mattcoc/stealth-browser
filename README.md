# Stealth Browser 🛡️

Un browser desktop completo basato su **Chromium** (`PyQt6-WebEngine`) per Windows che utilizza l'API nativa Win32 `SetWindowDisplayAffinity` (`WDA_EXCLUDEFROMCAPTURE`) per rendersi **completamente invisibile** a screenshot, registrazioni dello schermo e software di screen sharing / monitoraggio (come OBS, Discord, Teams, Veyon, Strumento di cattura di Windows).

## ✨ Caratteristiche

- **🛡️ Invisibile a Cattura Schermo (`WDA_EXCLUDEFROMCAPTURE`)**: la finestra del browser (inclusi menu contestuali del tasto destro, menu a tendina e finestre di dialogo) è visibile normalmente sul tuo monitor fisico ma trasparente per qualsiasi software di cattura schermo.
- **🔘 Toggle ON/OFF in tempo reale**: pulsante direttamente nella barra di navigazione per attivare o disattivare la protezione anti-cattura al volo.
- **🌐 Motore Chromium completo**:
  - Gestione multi-scheda (`Ctrl+T`, `Ctrl+W`, riordinamento drag & drop) e supporto automatico per popup / link `target="_blank"`.
  - **Profilo persistente**: salva cookie, sessioni di login, localStorage e cache in locale (`user_data/`).
  - **Barra dei Preferiti** (`Ctrl+D` o clic su `★`) e **Cronologia** (`Ctrl+H`).
  - **Download Manager** integrato e supporto video a **schermo intero**.
  - Ricerca nella pagina (`Ctrl+F`) e controllo dello zoom (`Ctrl++`, `Ctrl+-`, `Ctrl+0`).

## 🚀 Installazione e Avvio

### Avvio rapido (Windows)
Fai semplicemente doppio clic su **`avvia_browser.bat`**. La prima volta installerà automaticamente le dipendenze necessarie e avvierà il browser in background.

### Avvio manuale da terminale
```powershell
pip install -r requirements.txt
python browser.py
```

## 🔧 Come funziona tecnicamente

A partire da Windows 10 (versione 2004 / build 19041), il Desktop Window Manager (DWM) supporta il flag `WDA_EXCLUDEFROMCAPTURE` (`0x00000011`) tramite l'API `SetWindowDisplayAffinity`:

```python
import ctypes

WDA_NONE = 0x00000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
```

Poiché Windows consente di chiamare `SetWindowDisplayAffinity` esclusivamente su finestre (`HWND`) appartenenti al processo chiamante, **Stealth Browser** incorpora direttamente il motore Chromium nel proprio processo tramite `PyQt6-WebEngine` e applica un filtro globale sugli eventi `QEvent.Type.Show` per proteggere automaticamente anche tutte le finestre popup e i menu contestuali figli.
