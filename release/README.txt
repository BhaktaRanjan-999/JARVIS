====================================================================
  JARVIS Windows Desktop AI Assistant — Version 1.0.0
====================================================================

1. WHAT IS JARVIS?
------------------
JARVIS is a modular, production-grade personal AI desktop assistant built
specifically for Windows 10 and Windows 11 (64-bit). It unifies natural
language conversation, Windows desktop operations, file and window control,
browser automation, long-term memory, background tasks & automations, a
sandboxed coding developer agent, computer vision/OCR, and an extensible
plugin system under a strict 5-tier security permission architecture.

2. SYSTEM REQUIREMENTS
----------------------
- Operating System: Windows 10 (Build 19041+) or Windows 11 (64-bit)
- Processor: x86-64 / AMD64 dual-core processor or better
- Memory (RAM): Minimum 4 GB (8 GB recommended)
- Disk Space: ~450 MB free space
- External Dependencies: None! Python and Git are NOT required. All
  runtimes and dependencies are fully bundled within the distribution.

3. INSTALLATION INSTRUCTIONS
----------------------------
A. Recommended Installer:
   1. Double-click `JARVIS-Setup-v1.0.0.exe`.
   2. Follow the setup wizard. No Administrator privileges or UAC elevation
      are required; JARVIS installs safely to your user profile:
      `%LOCALAPPDATA%\Programs\JARVIS`
   3. Choose whether to create a Desktop shortcut and whether to launch
      JARVIS automatically when Windows starts.
   4. Click "Install" and then "Finish".

B. Portable Zip Package:
   1. Extract `JARVIS-v1.0.0-windows-x64.zip` to your preferred user directory.
   2. Double-click `JARVIS.exe` to launch immediately.

4. FIRST LAUNCH & USAGE
-----------------------
- When launched, JARVIS initializes quietly in the Windows System Tray
  (notification area next to the clock).
- Click or right-click the JARVIS tray icon to access quick commands:
  - Open Assistant Window (or double-click the tray icon)
  - System Diagnostics
  - Settings
  - Exit
- Main Window: Allows natural language text conversations, viewing
  active tasks and reminders, managing memories, inspecting developer
  workspaces, and approving security-sensitive actions.

5. AI PROVIDER CONFIGURATION
----------------------------
JARVIS includes an out-of-the-box Mock AI provider for offline use and
immediate testing. To connect your preferred cloud or local AI engine:
1. Locate `.env` in the application directory (copy from `.env.example`).
2. Configure your provider:
   - OpenAI:       JARVIS_AI__PROVIDER=openai
                   JARVIS_AI__OPENAI_API_KEY=your_key_here
   - Anthropic:    JARVIS_AI__PROVIDER=anthropic
                   JARVIS_AI__ANTHROPIC_API_KEY=your_key_here
   - Google:       JARVIS_AI__PROVIDER=gemini
                   JARVIS_AI__GEMINI_API_KEY=your_key_here
   - Ollama Local: JARVIS_AI__PROVIDER=ollama
                   JARVIS_AI__OLLAMA_BASE_URL=http://localhost:11434
3. Restart JARVIS to apply your configuration.

6. MICROPHONE & AUDIO SETUP
---------------------------
- Voice input uses your Windows default recording device.
- Configure device name or audio parameters via `.env`:
  `JARVIS_VOICE__ENABLED=true`
  `JARVIS_VOICE__MICROPHONE_DEVICE=Default`
- TTS speech synthesis operates via Windows audio output.

7. BROWSER AUTOMATION
---------------------
- Built-in Playwright browser automation operates under strict SSRF
  containment (local loopback addresses and private subnets are blocked).
- Web navigation, searches, and webpage reading run in safe read-only mode.
- Interactive clicks, form inputs, and downloads require user confirmation.

8. WHERE USER DATA IS STORED
----------------------------
All persistent user data is stored strictly locally on your computer:
- Installed Mode: `%LOCALAPPDATA%\Programs\JARVIS\data\`
  - `data/jarvis.db`      — SQLite database (tasks, reminders, automations, conversations)
  - `data/logs/`          — Application diagnostic logs
  - `data/screenshots/`   — Captured screen regions
  - `data/backups/`       — Point-in-time state archives
- Portable Mode:  `<Extracted-Folder>\data\`

9. HOW TO UNINSTALL
-------------------
To uninstall JARVIS:
1. Open Windows Settings -> Apps -> Installed Apps (or Add/Remove Programs).
2. Locate "JARVIS Desktop Assistant" and click "Uninstall".
   (Or run `%LOCALAPPDATA%\Programs\JARVIS\unins000.exe`).
3. You will be asked whether you wish to permanently delete your user data:
   - Click "No" to preserve your database and memories for future reinstalls.
   - Click "Yes" to remove all user data completely.
All binaries, Start Menu shortcuts, and Desktop shortcuts will be cleanly removed.

10. PRIVACY & SECURITY
----------------------
- Strict 5-tier permission model: READ, SAFE_EXECUTE, CONFIRM_REQUIRED, SENSITIVE, ADMIN.
- Critical actions (file deletion, arbitrary shell commands, code modifications)
  pause for explicit user approval.
- Long-term memory enforces an automated privacy guard that rejects passwords,
  API tokens, private keys, and credit card numbers from persistence.
- Zero telemetry or unconsented background analytics.

11. KNOWN LIMITATIONS
---------------------
- Cloud third-party integrations (GitHub, Discord, Calendar, Email, Smart Home)
  operate through simulated software adapters in this initial release.
- Sandboxed terminal commands enforce strict whitelisting; administrative
  and raw shell commands are prohibited for safety.
- Camera frame analysis requires explicit manual configuration enablement.

====================================================================
  JARVIS Team — https://github.com/jarvis-assistant
====================================================================
