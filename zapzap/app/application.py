"""Application bootstrap and lifecycle orchestration."""

import sys

import zapzap
from PyQt6.QtCore import QCoreApplication, QTimer
from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices, QGuiApplication

from zapzap.app.proxy_password_prompt import ask_for_proxy_password
from zapzap.app.single_application import SingleApplication
from zapzap.app.desktop_application_dbus import DesktopApplicationDBus
from zapzap.app.main_window_controller import MainWindowController
from zapzap.features.browser.shell.browser_controller import (
    load_webview_factory,
)
from zapzap.app.startup_options import apply_startup_options, parse_startup_options
from zapzap.app.unix_signal_bridge import install_unix_signal_bridge
from zapzap.app.window_lifecycle import ClientSideWindowHost
from zapzap.core.diagnostics import crash_handler
from zapzap.assets.icons.tray_icon import TrayIcon
from zapzap.core.environment.proxy_manager import ProxyManager
from zapzap.core.config.settings_manager import SettingsManager
from zapzap.core.config.settings.appearance import AppearanceSettings
from zapzap.core.config.settings.system import SystemSettings
from zapzap.core.environment.setup_manager import SetupManager
from zapzap.core.theme.theme_manager import ThemeManager
from zapzap.core.update_checker import UpdateChecker, UpdateState
from zapzap.core.i18n.translation_manager import TranslationManager
from zapzap.features.notifications.notification_service import (
    NotificationService,
    is_flatpak,
)
from zapzap.core.reporting.capture import CrashSessionMonitor
from zapzap.core.diagnostics.webengine_probe import probe


def __getattr__(name):
    """Resolve feature entry points lazily for compatibility and patching."""
    if name == "DonationController":
        from zapzap.features.donation.controller import DonationController
        return DonationController
    if name == "InitialSetupController":
        from zapzap.features.initial_setup.controller import (
            InitialSetupController,
        )
        return InitialSetupController
    if name == "ReportingCoordinator":
        from zapzap.features.reporting.coordinator import ReportingCoordinator
        return ReportingCoordinator
    if name == "SystemDictionaryProvisioner":
        from zapzap.features.dictionaries.system_dictionary_provisioner import (
            SystemDictionaryProvisioner,
        )
        return SystemDictionaryProvisioner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _dictionary_provisioning_may_be_needed():
    """Cheap pre-check matching the provisioner's persistent early exits."""
    from zapzap.core.config.settings_manager import SettingsManager
    from zapzap.features.dictionaries.dictionaries_manager import (
        DictionariesManager,
    )

    if not DictionariesManager.is_management_available():
        return False
    locale = DictionariesManager.get_system_language()
    if not locale:
        return False
    return (
        SettingsManager.get("system/spellCheckProvisionedLocale", "")
        != locale
    )


def _start_system_dictionary_provisioner(app):
    """Create the provisioner only when it has work to start."""
    if not _dictionary_provisioning_may_be_needed():
        return None

    from zapzap.features.dictionaries.system_dictionary_provisioner import (
        SystemDictionaryProvisioner,
    )

    provisioner = SystemDictionaryProvisioner(app)
    provisioner.dictionary_installed.connect(
        lambda _code: app.getWindow().browser.update_spellcheck()
    )
    if not provisioner.start():
        provisioner.setParent(None)
        provisioner.deleteLater()
        return None
    return provisioner


def create_main_window(
    webview_factory=None,
    update_state=None,
    update_checker=None,
):
    """Build a fresh MainWindow instance using the current runtime settings."""
    content = MainWindowController(
        webview_factory=webview_factory,
        update_state=update_state,
        update_checker=update_checker,
    )
    appearance = AppearanceSettings()
    window = (
        ClientSideWindowHost(content)
        if appearance.csr_enabled
        else content
    )
    from zapzap.features.donation.model import DonationModel

    if DonationModel.should_show_reminder():
        from zapzap.features.donation.controller import DonationController

        if DonationController.should_show():
            DonationController.showMessage(parent=window)
    return window


def main():
    # Desativa todos os prints do código
    # sys.stdout = open(os.devnull, 'w')

    args, _unknown = parse_startup_options()
    apply_startup_options(args)

    # QStandardPaths must know the stable application identity before the
    # managed WebEngine dictionary directory is resolved by SetupManager.
    QCoreApplication.setApplicationName(zapzap.__appname__)
    QCoreApplication.setOrganizationDomain(zapzap.__domain__)

    SetupManager.apply()
    # The single-instance socket and the files Qt WebEngine writes for a
    # drag out of the page both live in the temporary directory.
    SetupManager.apply_flatpak_temp_dir(zapzap.__appid__)
    TranslationManager.apply()

    # Qt requires QWebEngineView to be imported (or the corresponding
    # application attribute to be set) before constructing QCoreApplication.
    # Resolve the real factory here; isolated tools inject their QWidget stub.
    webview_factory = load_webview_factory()

    # Instala o handler de crash
    crash_handler.install()

    # Pre-configure the desktop file name statically before instantiating the
    # application so that xdg-desktop-portal associates the D-Bus connection with
    # the correct application ID during initial platform integration.
    QGuiApplication.setDesktopFileName(zapzap.__desktopid__)

    # Define application attributes
    app = SingleApplication(
        zapzap.__appid__, sys.argv + SetupManager.get_argv())
    app.setApplicationName(zapzap.__appname__)
    app.setApplicationVersion(zapzap.__version__)
    app.setOrganizationDomain(zapzap.__domain__)
    crash_session_monitor = CrashSessionMonitor(
        faulthandler_path=crash_handler.faulthandler_path,
    )
    crash_session_monitor.start()
    probe.configure(crash_handler.dump_dir, crash_session_monitor.session_id)
    app.setWindowIcon(TrayIcon.getIcon())
    unix_signal_bridge = install_unix_signal_bridge(app)

    SetupManager.apply_qt_scale_factor_rounding_policy()

    # QNetworkProxy is application-wide. Apply the sole global configuration
    # before any controller can construct a functional WebEngine profile.
    ProxyManager.apply()

    def handle_instance_message(result):
        if result == app.RESTART_MESSAGE:
            app.restartApplication()
            return

        window = app.getWindow()
        # A link can arrive while the proxy password prompt is still open,
        # before the window exists.
        if window is None:
            return
        window.xdgOpenChat(result)

    # Callback instance
    app.messageReceived.connect(handle_instance_message)

    # Initialize ThemeManager
    ThemeManager.start()

    # Still before any WebEngine profile, and themed: a password that is not
    # remembered is asked for once and joins the global proxy.
    if ask_for_proxy_password():
        ProxyManager.apply()

    # The session state survives interface-only restarts, preventing a second
    # request while restoring an already-known update in the rebuilt UI.
    update_state = UpdateState(app)
    update_checker = UpdateChecker(update_state, app)

    # Create main window
    main_window = app.startInterface(
        lambda: create_main_window(
            webview_factory,
            update_state,
            update_checker,
        )
    )

    system_dictionary_provisioner = _start_system_dictionary_provisioner(app)
    desktop_application_dbus = None
    if is_flatpak():
        desktop_application_dbus = DesktopApplicationDBus(app)
        desktop_application_dbus.start()

    # Compatibilidade com comportamento legado de primeiro acesso
    if SettingsManager.get("website/open_page", True):
        QDesktopServices.openUrl(QUrl(zapzap.__website__))
        SettingsManager.set("website/open_page", False)

    from zapzap.features.initial_setup.model import InitialSetupModel

    should_show_initial_setup = not InitialSetupModel.is_completed()

    if (
        SystemSettings().start_in_background or '--hideStart' in sys.argv
    ) and not should_show_initial_setup:
        main_window.hide()
    else:
        main_window.show()

    if should_show_initial_setup:
        def show_initial_setup():
            from zapzap.features.initial_setup.controller import (
                InitialSetupController,
            )

            initial_setup = InitialSetupController(app.getWindow())
            if system_dictionary_provisioner is not None:
                system_dictionary_provisioner.dictionary_installed.connect(
                    initial_setup.reload_dictionaries
                )
            initial_setup.exec()
            if system_dictionary_provisioner is not None:
                system_dictionary_provisioner.dictionary_installed.disconnect(
                    initial_setup.reload_dictionaries
                )

        QTimer.singleShot(0, show_initial_setup)
    else:
        from zapzap.core.config.settings.reporting import ReportingSettings
        from zapzap.core.reporting.store import LocalReportStore

        if ReportingSettings().crash_prompts_enabled:
            report_store = LocalReportStore()
            if report_store.records(
                report_type="automatic_crash",
                status="pending_review",
            ):
                from zapzap.features.reporting.coordinator import (
                    ReportingCoordinator,
                )

                reporting_coordinator = ReportingCoordinator(
                    app.getWindow(), store=report_store
                )
                app._reporting_coordinator = reporting_coordinator
                QTimer.singleShot(
                    0, reporting_coordinator.show_prepared_crash
                )

    app.aboutToQuit.connect(crash_session_monitor.mark_shutdown)
    app.aboutToQuit.connect(NotificationService.shutdown)
    if system_dictionary_provisioner is not None:
        app.aboutToQuit.connect(system_dictionary_provisioner.close)
    if desktop_application_dbus is not None:
        app.aboutToQuit.connect(desktop_application_dbus.stop)
    app.aboutToQuit.connect(ThemeManager.stop)
    app.aboutToQuit.connect(app.shutdownInterface)
    app.aboutToQuit.connect(SettingsManager.sync)
    if unix_signal_bridge is not None:
        app.aboutToQuit.connect(unix_signal_bridge.close)

    if unix_signal_bridge is not None and unix_signal_bridge.quit_requested:
        # SIGTERM came before the main loop, for example during the proxy
        # password prompt; leave through the normal exit path below.
        QTimer.singleShot(0, app.quit)

    crash_session_monitor.mark_running()
    exit_code = app.exec()

    # Defensive fallback for abnormal shutdown paths where aboutToQuit may not have run.
    crash_session_monitor.mark_shutdown()
    NotificationService.shutdown()
    ThemeManager.stop()
    app.shutdownInterface()
    SettingsManager.sync()
    if unix_signal_bridge is not None:
        unix_signal_bridge.close()

    # Keep the marker through shutdown, including the defensive fallback.
    probe.record("session_end", phase="clean-exit")
    probe.close()
    crash_session_monitor.close()

    return exit_code
