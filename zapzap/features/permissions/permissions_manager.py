"""Persistence helpers for WebEngine feature permissions."""

from __future__ import annotations

from zapzap.core.config.settings.permissions import PermissionSettings


class PermissionsManager:
    """Centralizes user preferences for automatic WebEngine permissions."""

    PERMISSIONS = (
        ("MediaAudioCapture", "microphone"),
        ("MediaVideoCapture", "camera"),
        ("MediaAudioVideoCapture", "camera_microphone"),
        ("Geolocation", "location"),
        ("DesktopVideoCapture", "screen_contents"),
        ("DesktopAudioVideoCapture", "screen_contents_audio"),
        ("MouseLock", "mouse_lock"),
    )

    @classmethod
    def key_for(cls, permission_id: str) -> str:
        return PermissionSettings.key_for(permission_id)

    @classmethod
    def feature_key(cls, feature) -> str | None:
        """Resolve WebEngine enum values only on the real browser path."""
        from PyQt6.QtWebEngineCore import QWebEnginePage

        for feature_name, permission_id in cls.PERMISSIONS:
            if feature == getattr(QWebEnginePage.Feature, feature_name):
                return cls.key_for(permission_id)
        return None

    @classmethod
    def is_auto_grant_enabled(cls, feature) -> bool:
        key = cls.feature_key(feature)
        if key is None:
            return False
        permission_id = key.removeprefix(f"{PermissionSettings.KEY_PREFIX}/")
        return PermissionSettings.get_auto_grant(permission_id)

    @classmethod
    def get_auto_grant(cls, permission_id: str) -> bool:
        return PermissionSettings.get_auto_grant(permission_id)

    @classmethod
    def set_auto_grant(cls, permission_id: str, enabled: bool) -> None:
        PermissionSettings.set_auto_grant(permission_id, enabled)
