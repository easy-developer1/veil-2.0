# Veil 2.0, a Tor-routed browser

Files: `veil.py` (browser and Tor), `ui.py` (theme, start page, panels, settings).

## Run
Install Python 3.12+, then double-click `run.bat`.
To make an exe, double-click `build_exe.bat`, then open `dist\Veil\Veil.exe`
(keep the whole `dist\Veil` folder together).

## Connecting
- Auto connect: uses a running Tor, or downloads the official Tor bundle once
  (over your normal connection) and starts it.
- Manual connect: enter the host and port of your own Tor SOCKS proxy.
- Browse without Tor: a normal connection. Not private.

## Features
Tabs, .onion sites, DuckDuckGo onion search, memory-only profile, HTTPS upgrade,
small tracker blocklist, Safest mode (no JavaScript), Wipe session.

## Limits (important)
Veil is a learning project and is NOT as anonymous as Tor Browser.
- Websites can still fingerprint it (screen, fonts, canvas, engine differences).
- It does not isolate circuits per site, and Wipe session does not change your Tor circuit.
- It has not had a security audit.

If your safety depends on anonymity, use the official Tor Browser.

## Implementation notes (2.0)
- Settings (homepage, engine, accent, layout, privacy toggles, bookmarks) are saved to
  `%LOCALAPPDATA%\\Veil\\settings.json`. No history, cookies or telemetry are written.
- The shield panel shows real state only. Tracker blocking is a small built-in list, so it
  reads "Limited protection". Fingerprinting is never shown as protected.
- Not implemented: custom title bar, animated shield, tab transition animations,
  app icon assets, "default browser" (shown as unavailable).
