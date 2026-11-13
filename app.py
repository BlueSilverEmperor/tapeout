"""
TAPEOUT: Computer Architecture & Organization (25CSE211) Sandbox
Primary Application Entry Point

Usage:
    python app.py           # Launches the Native Desktop GUI application (PySide6)
    python app.py --web     # Launches the Web EDA Server and opens your default browser
    python app.py --cli     # Runs terminal benchmark simulation
"""

import sys
import argparse
import webbrowser
import threading
import time

def launch_web():
    import uvicorn
    from tapeout.ui.server import app

    def open_browser():
        time.sleep(1.2)
        webbrowser.open("http://localhost:8000")

    threading.Thread(target=open_browser, daemon=True).start()
    print("=" * 72)
    print("  TAPEOUT // Silicon Hardware-Software Co-Design Sandbox (25CSE211)")
    print("  Web EDA Server running at http://localhost:8000 (Opening browser...)")
    print("=" * 72)
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")

def launch_gui():
    try:
        from tapeout.gui import run_gui
        print("[+] Starting Tapeout Native Desktop GUI (PySide6)...")
        run_gui()
    except Exception as e:
        print(f"[!] Desktop GUI failed to launch ({e}). Falling back to Web UI...")
        launch_web()

def launch_cli(workload: str):
    from tapeout.cli import run_workload_cli
    run_workload_cli(workload)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tapeout Co-Design Application")
    parser.add_argument("--web", action="store_true", help="Launch Web EDA Server in browser")
    parser.add_argument("--cli", nargs="?", const="image_blur", default=None, help="Run CLI benchmark mode")
    args = parser.parse_args()

    if args.web:
        launch_web()
    elif args.cli:
        launch_cli(args.cli)
    else:
        # Default is desktop GUI app
        launch_gui()

