"""Tests for how SetupManager composes QTWEBENGINE_CHROMIUM_FLAGS."""

from contextlib import ExitStack
import os
import unittest
from unittest.mock import PropertyMock, patch

from zapzap.core.config.dictionary_store import (
    DictionaryStore,
    DictionaryStorePreparation,
)
from zapzap.core.config.settings.performance import PerformanceSettings
from zapzap.core.config.settings_manager import SettingsManager
from zapzap.core.environment.setup_manager import (
    ORIGINAL_CHROMIUM_FLAGS_MARKER,
    SetupManager,
)


MANDATORY_FLAG = "--disable-features=FFmpegAllowLists"


class ChromiumFlagCompositionTestCase(unittest.TestCase):
    """Runs SetupManager.apply() against a private, mutable environment."""

    def setUp(self):
        self.settings = {}
        self.js_memory_limit_mb = 0
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {}, clear=True))
        stack.enter_context(patch.object(
            DictionaryStore,
            "prepare",
            return_value=DictionaryStorePreparation("/tmp/dictionaries"),
        ))
        stack.enter_context(patch(
            "zapzap.core.environment.setup_manager.preferred_render_node",
            return_value=None,
        ))
        stack.enter_context(patch(
            "zapzap.core.environment.setup_manager."
            "has_headless_secondary_gpu",
            return_value=False,
        ))
        stack.enter_context(patch.object(
            SettingsManager,
            "get",
            side_effect=lambda key, default=None: self.settings.get(
                key, default
            ),
        ))
        stack.enter_context(patch.object(
            PerformanceSettings,
            "js_memory_limit_mb",
            new_callable=PropertyMock,
            side_effect=lambda: self.js_memory_limit_mb,
        ))
        stack.enter_context(patch.object(
            PerformanceSettings,
            "get_boolean_setting",
            side_effect=lambda name: bool(
                self.settings.get(f"performance/{name}", False)
            ),
        ))

    def apply(self):
        SetupManager.apply()
        return os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]


class ChromiumFlagRestartTests(ChromiumFlagCompositionTestCase):

    def test_restart_recomposes_flags_without_the_previous_process_options(self):
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--user-flag"
        self.settings.update({
            "QTWEBENGINE_CHROMIUM_FLAGS": "--hidden-flag",
            "performance/in_process_gpu": True,
            "performance/disable_gpu": True,
            "performance/process_per_site": True,
        })
        first = self.apply().split()
        self.assertIn("--in-process-gpu", first)
        self.assertIn("--disable-gpu", first)
        self.assertIn("--process-per-site", first)

        # The restart child inherits this environment as it is.
        self.settings.update({
            "performance/in_process_gpu": False,
            "performance/disable_gpu": False,
            "performance/process_per_site": False,
        })
        second = self.apply().split()

        for removed in (
            "--in-process-gpu",
            "--disable-gpu",
            "--process-per-site",
        ):
            self.assertNotIn(removed, second)
        self.assertEqual(second.count("--user-flag"), 1)
        self.assertEqual(second.count("--hidden-flag"), 1)
        self.assertEqual(second.count(MANDATORY_FLAG), 1)

    def test_restart_applies_options_turned_on_after_the_first_start(self):
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--user-flag"
        self.settings["performance/process_per_site"] = False
        self.assertNotIn("--in-process-gpu", self.apply().split())

        self.settings["performance/in_process_gpu"] = True
        flags = self.apply().split()

        self.assertEqual(flags.count("--in-process-gpu"), 1)
        self.assertEqual(flags.count("--user-flag"), 1)

    def test_repeated_applies_do_not_grow_the_flags(self):
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--user-flag"
        self.settings["QTWEBENGINE_CHROMIUM_FLAGS"] = "--hidden-flag"
        first = self.apply()

        self.assertEqual(self.apply(), first)
        self.assertEqual(self.apply(), first)

    def test_marker_keeps_what_the_process_was_started_with(self):
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--user-flag --other"
        self.apply()
        self.assertEqual(
            os.environ[ORIGINAL_CHROMIUM_FLAGS_MARKER],
            "--user-flag --other",
        )

    def test_marker_is_empty_when_no_flags_were_inherited(self):
        self.apply()
        self.assertEqual(os.environ[ORIGINAL_CHROMIUM_FLAGS_MARKER], "")
        self.settings["performance/in_process_gpu"] = True
        self.apply()
        self.assertEqual(os.environ[ORIGINAL_CHROMIUM_FLAGS_MARKER], "")
        self.settings["performance/in_process_gpu"] = False
        self.assertNotIn("--in-process-gpu", self.apply().split())


if __name__ == "__main__":
    unittest.main()
