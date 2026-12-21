"""Automatic WebEngine permission grants and the screen sharing switch."""

from __future__ import annotations

from zapzap.core.config.settings_manager import SettingsManager


class PermissionSettings:
    """Persisted auto-grant choices, one boolean per stable permission ID."""

    KEY_PREFIX = "permissions/auto_grant"
    SCREEN_SHARING_PERMISSIONS = ("screen_contents", "screen_contents_audio")
    # Screen sharing used to be a separate switch in Performance experimental
    # (7.5.2 development only). It is migrated into the two permissions above.
    LEGACY_SCREEN_SHARING_KEY = "performance/screen_sharing"

    @classmethod
    def key_for(cls, permission_id: str) -> str:
        return f"{cls.KEY_PREFIX}/{permission_id}"

    @classmethod
    def get_auto_grant(cls, permission_id: str) -> bool:
        return bool(SettingsManager.get(cls.key_for(permission_id), False))

    @classmethod
    def set_auto_grant(cls, permission_id: str, enabled: bool) -> None:
        SettingsManager.set(cls.key_for(permission_id), bool(enabled))

    @classmethod
    def migrate_legacy_screen_sharing(cls) -> None:
        """Carry the old Performance experimental switch into Permissions."""
        key = cls.LEGACY_SCREEN_SHARING_KEY
        if not SettingsManager.contains(key):
            return
        if bool(SettingsManager.get(key, False)):
            for permission_id in cls.SCREEN_SHARING_PERMISSIONS:
                cls.set_auto_grant(permission_id, True)
        SettingsManager.remove(key)

    @classmethod
    def screen_sharing_enabled(cls) -> bool:
        """Return whether calls may share the screen (read once at startup)."""
        cls.migrate_legacy_screen_sharing()
        return any(
            cls.get_auto_grant(permission_id)
            for permission_id in cls.SCREEN_SHARING_PERMISSIONS
        )
