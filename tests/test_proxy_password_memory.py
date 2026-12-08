"""Regression tests for a proxy password kept in memory instead of the settings."""

import ast
from pathlib import Path
import unittest

from PyQt6.QtCore import QTimer
from PyQt6.QtNetwork import QNetworkProxy
from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit

from qt_test_case import QtTestCase
from zapzap.app import proxy_password_prompt
from zapzap.app.proxy_password_prompt import ask_for_proxy_password
from zapzap.core.config.settings_manager import SettingsManager
from zapzap.core.environment.proxy_manager import ProxyManager
from zapzap.features.settings.pages.network_privacy.model import (
    NetworkPrivacySettingsModel,
)


class ProxyPasswordTestCase(QtTestCase):

    def setUp(self):
        super().setUp()
        SettingsManager.clear()
        ProxyManager.set_session_password("")
        previous = QNetworkProxy.applicationProxy()
        self.addCleanup(QNetworkProxy.setApplicationProxy, previous)
        self.addCleanup(ProxyManager.set_session_password, "")
        self.addCleanup(SettingsManager.clear)
        self.model = NetworkPrivacySettingsModel()

    def _save(self, remember_password, password="secret", **settings):
        values = {
            "enabled": True,
            "proxy_type": "HttpProxy",
            "host": "proxy.example.com",
            "port": "3128",
            "user": "rafael",
            "password": password,
            "remember_password": remember_password,
        }
        values.update(settings)
        self.model.save_proxy_settings(**values)


class ProxyPasswordStorageTests(ProxyPasswordTestCase):

    def test_a_remembered_password_is_saved_as_before(self):
        self._save(remember_password=True)

        self.assertEqual(SettingsManager.get("proxy/password", ""), "secret")
        self.assertTrue(self.model.load_proxy_settings()["remember_password"])
        self.assertEqual(self.model.load_proxy_settings()["password"], "secret")

    def test_existing_settings_keep_remembering_the_password(self):
        SettingsManager.set("proxy/password", "saved")

        self.assertTrue(ProxyManager.remember_password())
        self.assertEqual(ProxyManager.password(), "saved")

    def test_the_switch_read_back_from_the_settings_file_is_a_bool(self):
        # QSettings returns INI values as strings after a restart.
        SettingsManager.set("proxy/rememberPassword", "false")

        self.assertIs(ProxyManager.remember_password(), False)

    def test_a_password_not_remembered_leaves_the_settings_and_stays_in_memory(self):
        self._save(remember_password=True)

        self._save(remember_password=False, password="typed")

        self.assertFalse(SettingsManager.contains("proxy/password"))
        self.assertFalse(SettingsManager.get("proxy/rememberPassword", True))
        loaded = self.model.load_proxy_settings()
        self.assertFalse(loaded["remember_password"])
        self.assertEqual(loaded["password"], "typed")

    def test_remembering_again_saves_the_password_and_forgets_the_session_copy(self):
        self._save(remember_password=False, password="typed")

        self._save(remember_password=True, password="typed")

        self.assertEqual(SettingsManager.get("proxy/password", ""), "typed")
        self.assertEqual(ProxyManager._session_password, "")

    def test_restoring_the_proxy_remembers_passwords_again(self):
        self._save(remember_password=False, password="typed")

        self.model.restore_proxy_settings()

        self.assertTrue(ProxyManager.remember_password())
        self.assertEqual(ProxyManager.password(), "")

    def test_the_application_proxy_gets_the_session_password(self):
        self._save(remember_password=False, password="typed")

        self.assertTrue(ProxyManager.apply().success)

        proxy = QNetworkProxy.applicationProxy()
        self.assertEqual((proxy.user(), proxy.password()), ("rafael", "typed"))


class ProxyPasswordPromptTests(ProxyPasswordTestCase):

    def test_startup_asks_only_for_a_password_that_is_not_remembered(self):
        cases = {
            "remembered": dict(remember_password=True),
            "proxy off": dict(remember_password=False, enabled=False),
            "system proxy": dict(remember_password=False, proxy_type="DefaultProxy"),
            "no user": dict(remember_password=False, user=""),
            "no server": dict(remember_password=False, host=" "),
        }
        for name, settings in cases.items():
            with self.subTest(name):
                self._save(**settings, password="")
                asked = []

                self.assertFalse(ask_for_proxy_password(lambda *args: asked.append(args) or "x"))
                self.assertEqual(asked, [])

    def test_the_entered_password_is_kept_for_the_session(self):
        self._save(remember_password=False, password="")
        asked = []

        entered = ask_for_proxy_password(lambda *args: asked.append(args) or "typed")

        self.assertTrue(entered)
        self.assertEqual(asked, [("rafael", "proxy.example.com:3128")])
        self.assertEqual(ProxyManager.password(), "typed")
        # Asked once per run: the session copy answers the next request.
        self.assertIsNone(ProxyManager.session_password_request())

    def test_cancelling_the_prompt_starts_without_a_password(self):
        self._save(remember_password=False, password="")

        self.assertFalse(ask_for_proxy_password(lambda *_args: ""))
        self.assertEqual(ProxyManager.password(), "")

    def test_the_dialog_hides_the_password_and_names_user_and_server(self):
        seen = {}

        def answer(accept, attempts=250):
            dialog = QApplication.activeModalWidget()
            if not isinstance(dialog, QInputDialog):
                if attempts:
                    QTimer.singleShot(20, lambda: answer(accept, attempts - 1))
                elif dialog is not None:
                    dialog.close()
                return
            seen["label"] = dialog.labelText()
            seen["title"] = dialog.windowTitle()
            seen["skip"] = dialog.cancelButtonText()
            seen["echo"] = dialog.textEchoMode()
            dialog.setTextValue("typed")
            dialog.accept() if accept else dialog.reject()

        for accept, expected in ((True, "typed"), (False, "")):
            with self.subTest(accept=accept):
                QTimer.singleShot(0, lambda: answer(accept))

                password = proxy_password_prompt._ask_with_dialog("rafael", "proxy.example.com:3128")

                self.assertEqual(password, expected)
                self.assertEqual(seen["echo"], QLineEdit.EchoMode.Password)
                self.assertEqual(seen["title"], "Enter proxy password")
                self.assertEqual(seen["skip"], "Skip")
                self.assertIn("rafael", seen["label"])
                self.assertIn("proxy.example.com:3128", seen["label"])


class StartupOrderTests(unittest.TestCase):

    def test_the_prompt_runs_themed_before_any_profile_and_a_signal_still_quits(self):
        source = Path(__file__).resolve().parents[1] / "zapzap" / "app" / "application.py"
        main = next(
            node for node in ast.parse(source.read_text(encoding="utf-8")).body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )

        def first_line(predicate):
            return min(node.lineno for node in ast.walk(main) if predicate(node))

        def call_of(owner, name):
            return lambda node: (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == owner
                and node.func.attr == name
            )

        prompt = first_line(
            lambda node: isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "ask_for_proxy_password"
        )
        quit_check = first_line(
            lambda node: isinstance(node, ast.Attribute) and node.attr == "quit_requested"
        )

        self.assertLess(first_line(call_of("ThemeManager", "start")), prompt)
        self.assertLess(prompt, first_line(
            lambda node: isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "UpdateChecker"
        ))
        self.assertLess(prompt, first_line(call_of("app", "startInterface")))
        self.assertLess(prompt, quit_check)
        self.assertLess(quit_check, first_line(call_of("app", "exec")))


if __name__ == "__main__":
    unittest.main()
