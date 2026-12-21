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

    # Screen sharing is on by default since 7.5.3. Up to 7.5.2 both switches
    # defaulted off and the first-run setup saved that value, so a stored
    # False does not tell a choice from the old default: this marker records
    # that both were turned on once, and from then on the user's switches win.
    SCREEN_SHARING_DEFAULT_ON_KEY = "permissions/screen_sharing_default_on"
    # Marker of an unreleased 7.5.3 development step that turned both off.
    OBSOLETE_SCREEN_SHARING_RESET_KEY = "permissions/screen_sharing_reset"

    @classmethod
    def key_for(cls, permission_id: str) -> str:
        return f"{cls.KEY_PREFIX}/{permission_id}"

    @classmethod
    def default_auto_grant(cls, permission_id: str) -> bool:
        return permission_id in cls.SCREEN_SHARING_PERMISSIONS

    @classmethod
    def get_auto_grant(cls, permission_id: str) -> bool:
        return bool(SettingsManager.get(
            cls.key_for(permission_id), cls.default_auto_grant(permission_id)
        ))

    @classmethod
    def set_auto_grant(cls, permission_id: str, enabled: bool) -> None:
        SettingsManager.set(cls.key_for(permission_id), bool(enabled))

    @classmethod
    def migrate_screen_sharing(cls) -> None:
        """Turn both screen sharing permissions on once for existing users."""
        if SettingsManager.contains(cls.SCREEN_SHARING_DEFAULT_ON_KEY):
            return
        for permission_id in cls.SCREEN_SHARING_PERMISSIONS:
            cls.set_auto_grant(permission_id, True)
        for key in (
            cls.LEGACY_SCREEN_SHARING_KEY,
            cls.OBSOLETE_SCREEN_SHARING_RESET_KEY,
        ):
            if SettingsManager.contains(key):
                SettingsManager.remove(key)
        SettingsManager.set(cls.SCREEN_SHARING_DEFAULT_ON_KEY, True)

    @classmethod
    def screen_sharing_enabled(cls) -> bool:
        """Return whether calls may share the screen (read once at startup)."""
        cls.migrate_screen_sharing()
        return any(
            cls.get_auto_grant(permission_id)
            for permission_id in cls.SCREEN_SHARING_PERMISSIONS
        )
