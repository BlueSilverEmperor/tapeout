"""
TAPEOUT: Main Launcher
Redirects to app.py
"""

from app import launch_gui, launch_web
import sys

if __name__ == "__main__":
    if "--web" in sys.argv:
        launch_web()
    else:
        launch_gui()
