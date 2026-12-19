import os
import sys
from enum import Enum


class Packaging(Enum):
    APPIMAGE   = "AppImage"
    FLATPAK    = "Flatpak"
    SNAP       = "Snap"
    RPM        = "RPM"
    UNOFFICIAL = "Unofficial"
    WINDOWS    = "Windows"
    MACOS      = "macOS"


class EnvironmentManager:
    @staticmethod
    def identify_packaging():
        """Identifies the packaging type of the application and returns an Enum."""

        if sys.platform == "win32":
            return Packaging.WINDOWS

        if sys.platform == "darwin":
            return Packaging.MACOS

        if "SNAP" in os.environ:
            return Packaging.SNAP
        elif "APPIMAGE" in os.environ:
            return Packaging.APPIMAGE
        elif "FLATPAK_ID" in os.environ:
            return Packaging.FLATPAK

        # Identification via executable path
        app_path = os.path.abspath(sys.argv[0])

        if app_path.startswith("/usr/bin/") or app_path.startswith("/usr/local/bin/"):
            return Packaging.RPM  # Assuming it's an RPM package

        return Packaging.UNOFFICIAL
