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

    # Up to 7.5.1 these two permissions only granted requests while capture
    # stayed off, so "Allow all" and old setups left them on. Since 7.5.2 they
    # also turn capture on at startup, which on Wayland forces a surfaceless
    # EGL platform that can leave the page blank on some multi-GPU systems.
    # This marker records that inherited values were already reset once.
    SCREEN_SHARING_RESET_KEY = "permissions/screen_sharing_reset"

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
    def migrate_screen_sharing(cls) -> None:
        """Turn screen sharing off once, unless it was chosen explicitly.

        Only the old Performance experimental switch, which existed solely
        to turn capture on, counts as an explicit choice; any other value
        may come from "Allow all" before it skipped these permissions.
        """
        if SettingsManager.contains(cls.SCREEN_SHARING_RESET_KEY):
            return
        legacy_key = cls.LEGACY_SCREEN_SHARING_KEY
        enabled = bool(SettingsManager.get(legacy_key, False))
        for permission_id in cls.SCREEN_SHARING_PERMISSIONS:
            cls.set_auto_grant(permission_id, enabled)
        if SettingsManager.contains(legacy_key):
            SettingsManager.remove(legacy_key)
        SettingsManager.set(cls.SCREEN_SHARING_RESET_KEY, True)

    @classmethod
    def screen_sharing_enabled(cls) -> bool:
        """Return whether calls may share the screen (read once at startup)."""
        cls.migrate_screen_sharing()
        return any(
            cls.get_auto_grant(permission_id)
            for permission_id in cls.SCREEN_SHARING_PERMISSIONS
        )
