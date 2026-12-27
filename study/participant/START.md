# Dock review | Participant guide

The project is called ATHER in the study. The installed tab reads **AETHER Review**. A teammate has left a proposed change for a Godot scene. Your job is to review it and make a recommendation. You can stop at any time. You are testing the tool, and your experience is what matters.

## Before the clock starts

1. Use a private, writable folder on a Windows or Linux x86-64 computer. Use standard Godot 4.8 stable and Python 3.10 or later. No pip packages, AI account, export templates or online services are needed. Use the study organizer's approved installers.
2. Extract the entire participant ZIP once in a fresh location. Keep Harbor and Inlet separate. Each contains a game folder, a review runner and an example. Open only the case named by the observer.
3. Verify Python with `py -3 --version` in Windows PowerShell or `python3 --version` in a Linux terminal. If the launcher is missing, set AETHER_PYTHON to the absolute Python executable and launch Godot from that same shell. For example, on Windows use `$env:AETHER_PYTHON = 'C:\Python312\python.exe'` with your actual path. On Linux use `export AETHER_PYTHON="$(command -v python3)"`.
4. Run `py -3 integrity.py` or `python3 integrity.py` from the extracted participant folder. Start only if both scenes match the supplied references. If setup fails, stop and tell the observer.
5. Import the assigned case's `game/project.godot` in Godot. Open dock.tscn without saving it. If the tab is absent, stop and report the setup issue. Wait for the observer before reading TASKS.md.

Only use the reviewed study copies. Opening Godot projects with editor plugins can run code. Project scripts run with your user permissions. Do not open personal projects or enter credentials. You may decline any prompt. Do not save changes, install other plugins or switch to an AI or web assistant. Tell the observer if the session becomes uncomfortable or you need a break.
