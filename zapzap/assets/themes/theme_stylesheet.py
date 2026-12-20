from pathlib import Path

from zapzap.ui.typography import Typography


class ThemeStylesheet:
    """Global styles for Qt-owned widgets that cannot be wrapped reliably."""

    # Menu actions keep their native QAction semantics while matching the
    # geometry of CheckBoxSize.SMALL. Exclusive actions remain radio-shaped.
    MENU_INDICATOR_SIZE = 16
    MENU_CHECKBOX_RADIUS = 4
    MENU_RADIO_RADIUS = MENU_INDICATOR_SIZE // 2
    _ICON_DIRECTORY = Path(__file__).resolve().parent.parent / "icons"
    _MENU_CHECK_ICON = (_ICON_DIRECTORY / "menu_check.svg").as_posix()
    _MENU_RADIO_ICON = (_ICON_DIRECTORY / "menu_radio.svg").as_posix()

    GLOBAL_COMPONENTS = """
        QToolTip {
            background-color: palette(base);
            color: palette(text);
            border: 1px solid palette(mid);
            border-radius: 10px;
            padding: 8px 10px;
            font-size: @font-small;
            opacity: 245;
        }

        QScrollArea {
            background: palette(window);
            border: 0;
        }
        QScrollArea > QWidget > QWidget {
            background: palette(window);
        }
        QScrollBar:vertical {
            background: transparent;
            width: 10px;
            margin: 2px;
            border: 0;
        }
        QScrollBar::handle:vertical {
            background: palette(mid);
            min-height: 24px;
            border-radius: 5px;
        }
        QScrollBar::handle:vertical:hover {
            background: palette(highlight);
        }
        QScrollBar::add-line:vertical,
        QScrollBar::sub-line:vertical {
            height: 0;
            background: transparent;
            border: 0;
        }
        QScrollBar:horizontal {
            background: transparent;
            height: 10px;
            margin: 2px;
            border: 0;
        }
        QScrollBar::handle:horizontal {
            background: palette(mid);
            min-width: 24px;
            border-radius: 5px;
        }
        QScrollBar::handle:horizontal:hover {
            background: palette(highlight);
        }
        QScrollBar::add-line:horizontal,
        QScrollBar::sub-line:horizontal {
            width: 0;
            background: transparent;
            border: 0;
        }
        QMenuBar {
            background-color: palette(window);
            color: palette(text);
            border: none;
            border-bottom: 1px solid palette(mid);
            padding: 2px 6px;
            spacing: 2px;
            font-size: @font-body;
        }
        QMenuBar::item {
            background: transparent;
            color: palette(text);
            padding: 6px 10px;
            margin: 2px 1px;
            border-radius: 8px;
        }
        QMenuBar::item:selected {
            background-color: palette(alternate-base);
            color: palette(highlight);
        }
        QMenuBar::item:pressed {
            background-color: palette(highlight);
            color: palette(highlighted-text);
        }
        QMenuBar::item:disabled {
            color: palette(placeholder-text);
        }
        QMenu {
            background-color: palette(base);
            border: 1px solid palette(mid);
            border-radius: 10px;
            padding: 6px;
            color: palette(text);
            font-size: @font-body;
        }
        QMenu::item {
            background-color: transparent;
            padding: 8px 28px 8px 12px;
            margin: 2px 0;
            border-radius: 7px;
        }
        QMenu::item:selected {
            background-color: palette(alternate-base);
            color: palette(highlight);
        }
        QMenu::item:pressed {
            background-color: palette(highlight);
            color: palette(highlighted-text);
        }
        QMenu:disabled {
            background-color: palette(base);
            border: 1px solid palette(mid);
            color: palette(placeholder-text);
        }
        QMenu::item:disabled {
            color: palette(placeholder-text);
            background-color: transparent;
        }
        QMenu::separator {
            height: 1px;
            background-color: palette(mid);
            margin: 6px 8px;
        }
        QMenu::indicator {
            width: @menu-indicator-size;
            height: @menu-indicator-size;
        }
        QMenu::indicator:non-exclusive:unchecked {
            border: 1px solid palette(mid);
            border-radius: @menu-checkbox-radius;
            background-color: palette(base);
        }
        QMenu::indicator:non-exclusive:checked {
            image: url("@menu-check-icon");
            background-color: palette(highlight);
            border: 1px solid palette(highlight);
            border-radius: @menu-checkbox-radius;
        }
        QMenu::indicator:exclusive:unchecked {
            border: 1px solid palette(mid);
            border-radius: @menu-radio-radius;
            background-color: palette(base);
        }
        QMenu::indicator:exclusive:checked {
            image: url("@menu-radio-icon");
            background-color: palette(highlight);
            border: 1px solid palette(highlight);
            border-radius: @menu-radio-radius;
        }
        QMenu::indicator:disabled {
            background-color: palette(alternate-base);
            border-color: palette(mid);
        }
        QMenu::indicator:checked:disabled {
            background-color: palette(mid);
            border-color: palette(mid);
        }
        QMenu::right-arrow {
            padding-left: 8px;
        }
        QMessageBox {
            background-color: palette(window);
            color: palette(text);
            font-size: @font-body;
        }
        QMessageBox QLabel {
            background-color: transparent;
            color: palette(text);
        }
        QMessageBox QLabel#qt_msgbox_label,
        QMessageBox QLabel#qt_msgbox_informativelabel {
            max-width: 560px;
            padding: 2px 0;
        }
        QMessageBox QDialogButtonBox {
            background-color: transparent;
            button-layout: 0;
        }
        QMessageBox QPushButton {
            min-width: 84px;
            min-height: 26px;
            border: 1px solid palette(mid);
            border-radius: 8px;
            padding: 6px 12px;
            background-color: palette(button);
            color: palette(button-text);
        }
        QMessageBox QPushButton:hover {
            border-color: palette(highlight);
            background-color: palette(alternate-base);
        }
        QMessageBox QPushButton:pressed,
        QMessageBox QPushButton:default {
            border-color: palette(highlight);
            background-color: palette(highlight);
            color: palette(highlighted-text);
        }
        QMessageBox QPushButton:disabled {
            border-color: palette(mid);
            background-color: palette(window);
            color: palette(placeholder-text);
        }
        QMessageBox QCheckBox {
            background-color: transparent;
            color: palette(text);
            spacing: 8px;
        }
        QMessageBox QCheckBox::indicator {
            width: 16px;
            height: 16px;
            border: 1px solid palette(mid);
            border-radius: 4px;
            background-color: palette(base);
        }
        QMessageBox QCheckBox::indicator:checked {
            background-color: palette(highlight);
            border-color: palette(highlight);
        }
    """
    GLOBAL_COMPONENTS = (
        GLOBAL_COMPONENTS
        .replace("@font-small", Typography.px(Typography.SMALL))
        .replace("@font-body", Typography.px(Typography.BODY))
        .replace("@menu-indicator-size", f"{MENU_INDICATOR_SIZE}px")
        .replace("@menu-checkbox-radius", f"{MENU_CHECKBOX_RADIUS}px")
        .replace("@menu-radio-radius", f"{MENU_RADIO_RADIUS}px")
        .replace("@menu-check-icon", _MENU_CHECK_ICON)
        .replace("@menu-radio-icon", _MENU_RADIO_ICON)
    )

    # ZapZap primitives and repeated components. Each widget marks itself
    # with the ``zapzap`` dynamic property (and ``labelVariant`` or
    # ``buttonVariant``) instead of carrying its own copy of these rules,
    # which made every instance parse a style sheet and keep its own
    # cascade. Ancestor style sheets still win over these rules.
    PRIMITIVES = """
        QLabel[labelVariant] {
            color: palette(text);
        }
        QLabel[labelVariant="description"],
        QLabel[labelVariant="section_description"],
        QLabel[labelVariant="row_description"],
        QLabel[labelVariant="muted"],
        QLabel[labelVariant]:disabled {
            color: palette(placeholder-text);
        }

        QPushButton[buttonVariant] {
            min-height: 26px;
            border: 1px solid palette(mid);
            border-radius: 8px;
            padding: 6px 12px;
            background: palette(button);
            color: palette(button-text);
        }
        QPushButton[buttonVariant="primary"] {
            border-color: @accent_border;
            background: @accent;
            color: @accent_text;
        }
        QPushButton[buttonVariant="warning"] {
            color: @warning;
        }
        QPushButton[buttonVariant="danger"] {
            color: @bright_text;
        }
        QPushButton[buttonVariant]:hover {
            border-color: palette(highlight);
            background: palette(alternate-base);
        }
        QPushButton[buttonVariant="primary"]:hover {
            border-color: @accent_border;
            background: @accent_hover;
        }
        QPushButton[buttonVariant="warning"]:hover {
            border-color: @warning_hover;
        }
        QPushButton[buttonVariant="danger"]:hover {
            border-color: @danger_hover;
        }
        QPushButton[buttonVariant]:pressed {
            border-color: palette(highlight);
            background: palette(mid);
        }
        QPushButton[buttonVariant="primary"]:pressed {
            border-color: @accent_border;
            background: @accent_border;
        }
        QPushButton[buttonVariant="warning"]:pressed {
            border-color: @warning_border;
        }
        QPushButton[buttonVariant="danger"]:pressed {
            border-color: @danger_border;
        }
        QPushButton[buttonVariant]:focus {
            border: 2px solid palette(highlight);
        }
        QPushButton[buttonVariant]:disabled {
            color: palette(placeholder-text);
            background: palette(window);
            border-color: palette(mid);
        }

        QPushButton[zapzap="close-button"] {
            min-width: 28px;
            min-height: 28px;
            max-width: 28px;
            max-height: 28px;
            border: 1px solid transparent;
            border-radius: 8px;
            padding: 0;
            background: transparent;
            color: palette(button-text);
        }
        QPushButton[zapzap="close-button"]:hover {
            background: palette(bright-text);
            border-color: palette(bright-text);
            color: palette(highlighted-text);
        }
        QPushButton[zapzap="close-button"]:pressed {
            background: palette(highlight);
            border-color: palette(highlight);
            color: palette(highlighted-text);
        }
        QPushButton[zapzap="close-button"]:focus {
            border: 2px solid palette(highlight);
        }
        QPushButton[zapzap="close-button"]:disabled {
            background: transparent;
            border-color: transparent;
            color: palette(placeholder-text);
        }
        QPushButton[zapzap="close-button"][circular="true"] {
            border-radius: 14px;
        }

        QPushButton[zapzap="navigation-item"] {
            border: 0;
            border-radius: 10px;
            padding: 10px 12px;
            text-align: left;
            color: palette(text);
            background: transparent;
        }
        QPushButton[zapzap="navigation-item"]:hover {
            background: palette(alternate-base);
            color: palette(text);
        }
        QPushButton[zapzap="navigation-item"]:disabled {
            background: palette(alternate-base);
            color: palette(highlight);
        }

        QPushButton[zapzap="sidebar-button"] {
            min-width: 40px;
            min-height: 40px;
            border: 1px solid transparent;
            border-radius: 10px;
            padding: 0;
            background-color: transparent;
            color: palette(button-text);
        }
        QPushButton[zapzap="sidebar-button"]:hover {
            background-color: palette(alternate-base);
            border-color: palette(mid);
        }
        QPushButton[zapzap="sidebar-button"]:pressed {
            background-color: palette(highlight);
            border-color: palette(highlight);
            color: palette(highlighted-text);
        }
        QPushButton[zapzap="sidebar-button"]:checked {
            background-color: palette(alternate-base);
            border-color: palette(highlight);
        }
        QPushButton[zapzap="sidebar-button"]:disabled {
            background-color: transparent;
            border-color: transparent;
            color: palette(placeholder-text);
        }

        QLineEdit[zapzap="line-edit"] {
            min-height: 26px;
            border: 1px solid palette(mid);
            border-radius: 8px;
            padding: 6px 10px;
            background: palette(base);
            color: palette(text);
            selection-background-color: palette(highlight);
            selection-color: palette(highlighted-text);
        }
        QLineEdit[zapzap="line-edit"]:hover {
            border-color: palette(highlight);
            background: palette(alternate-base);
        }
        QLineEdit[zapzap="line-edit"]:focus {
            border: 1px solid palette(highlight);
        }
        QLineEdit[zapzap="line-edit"][invalid="true"] {
            border: 1px solid palette(bright-text);
        }
        QLineEdit[zapzap="line-edit"]:disabled,
        QLineEdit[zapzap="line-edit"]:read-only {
            color: palette(placeholder-text);
            background: palette(window);
        }

        QTextEdit[zapzap="text-edit"] {
            border: 1px solid palette(mid);
            border-radius: 8px;
            padding: 6px 10px;
            background: palette(base);
            color: palette(text);
            selection-background-color: palette(highlight);
            selection-color: palette(highlighted-text);
        }
        QTextEdit[zapzap="text-edit"]:hover {
            border-color: palette(highlight);
            background: palette(alternate-base);
        }
        QTextEdit[zapzap="text-edit"]:focus {
            border: 1px solid palette(highlight);
        }
        QTextEdit[zapzap="text-edit"]:disabled,
        QTextEdit[zapzap="text-edit"]:read-only {
            color: palette(placeholder-text);
            background: palette(window);
        }

        QComboBox[zapzap="combo-box"] {
            min-height: 26px;
            border: 1px solid palette(mid);
            border-radius: 10px;
            padding: 4px 34px 4px 10px;
            background: palette(window);
            color: palette(text);
            selection-background-color: palette(highlight);
            selection-color: palette(highlighted-text);
            combobox-popup: 0;
        }
        QComboBox[zapzap="combo-box"]:hover {
            border-color: palette(highlight);
            background: palette(alternate-base);
        }
        QComboBox[zapzap="combo-box"]:focus {
            border: 1px solid palette(highlight);
        }
        QComboBox[zapzap="combo-box"]:disabled {
            color: palette(placeholder-text);
            background: palette(window);
        }
        QComboBox[zapzap="combo-box"]::drop-down {
            subcontrol-origin: padding;
            subcontrol-position: top right;
            width: 30px;
            border-left: 1px solid palette(mid);
            border-top-right-radius: 10px;
            border-bottom-right-radius: 10px;
            background: transparent;
        }
        QComboBox[zapzap="combo-box"]::down-arrow {
            image: none;
            width: 0;
            height: 0;
            border-left: 5px solid transparent;
            border-right: 5px solid transparent;
            border-top: 6px solid palette(placeholder-text);
            margin-right: 10px;
        }
        QComboBox[zapzap="combo-box"]::down-arrow:on {
            border-top-color: palette(highlight);
        }
        QComboBox[zapzap="combo-box"] QAbstractItemView {
            border: 1px solid palette(mid);
            border-radius: 10px;
            padding: 4px;
            background: palette(base);
            color: palette(text);
            outline: 0;
            selection-background-color: palette(alternate-base);
            selection-color: palette(text);
        }
        QComboBox[zapzap="combo-box"] QAbstractItemView::item {
            min-height: 28px;
            padding: 4px 8px;
            border-radius: 6px;
        }
        QComboBox[zapzap="combo-box"] QAbstractItemView::item:hover,
        QComboBox[zapzap="combo-box"] QAbstractItemView::item:selected {
            background: palette(highlight);
            color: palette(highlighted-text);
        }

        QRadioButton[zapzap="radio-button"] {
            background: transparent;
            color: palette(text);
            spacing: 12px;
            padding: 12px 16px;
        }
        QRadioButton[zapzap="radio-button"]:hover {
            background: palette(alternate-base);
        }
        QRadioButton[zapzap="radio-button"]::indicator {
            width: 14px;
            height: 14px;
            border-radius: 9px;
            border: 2px solid palette(mid);
            background: palette(base);
        }
        QRadioButton[zapzap="radio-button"]::indicator:hover {
            border-color: palette(highlight);
        }
        QRadioButton[zapzap="radio-button"]::indicator:checked {
            border-color: palette(highlight);
            background: palette(highlight);
        }
        QRadioButton[zapzap="radio-button"]::indicator:disabled {
            border-color: palette(mid);
            background: palette(window);
        }
        QRadioButton[zapzap="radio-button"]:disabled {
            color: palette(placeholder-text);
        }

        QFrame[zapzap="divider"] {
            color: palette(mid);
            max-height: 1px;
        }
        QFrame[zapzap="settings-card"] {
            background: palette(base);
            border: 1px solid palette(mid);
            border-radius: 14px;
        }
        QFrame[zapzap="settings-restart-bar"] {
            background: palette(alternate-base);
            border: 1px solid palette(mid);
            border-radius: 12px;
        }
        QScrollArea[zapzap="settings-page"] {
            border: 0;
            background: transparent;
        }
        QScrollArea[zapzap="settings-page"] > QWidget > QWidget {
            background: palette(window);
            color: palette(text);
        }

        QLabel[zapzap="settings-badge"] {
            border-radius: 8px;
            padding: 3px 8px;
            background: palette(alternate-base);
            color: palette(highlight);
        }
        QLabel[zapzap="settings-badge"][kind="warning"],
        QLabel[zapzap="settings-badge"][kind="danger"] {
            color: palette(bright-text);
        }
        QFrame[zapzap="settings-info-box"] {
            border-radius: 12px;
            padding: 6px;
            background: palette(alternate-base);
            border: 2px solid palette(mid);
            color: palette(text);
        }
        QFrame[zapzap="settings-info-box"][kind="warning"],
        QFrame[zapzap="settings-info-box"][kind="danger"] {
            border-color: palette(bright-text);
            color: palette(bright-text);
        }
        QFrame[zapzap="settings-info-box"][kind="warning"] QLabel[labelVariant],
        QFrame[zapzap="settings-info-box"][kind="danger"] QLabel[labelVariant] {
            color: palette(bright-text);
        }
    """

    _PRIMITIVE_COLORS = (
        "accent",
        "accent_border",
        "accent_hover",
        "accent_text",
        "bright_text",
        "danger_border",
        "danger_hover",
        "warning",
        "warning_border",
        "warning_hover",
    )

    @staticmethod
    def get_primitives_stylesheet(palette_colors=None) -> str:
        """Return the QSS of ZapZap primitives for one palette."""
        if palette_colors is None:
            from zapzap.core.theme.theme_manager import ThemeManager

            palette_colors = ThemeManager.get_current_palette_colors()
        stylesheet = ThemeStylesheet.PRIMITIVES
        # Longest names first, so "@accent" never eats "@accent_border".
        for name in sorted(
            ThemeStylesheet._PRIMITIVE_COLORS, key=len, reverse=True
        ):
            stylesheet = stylesheet.replace(
                f"@{name}", palette_colors.get(name, "palette(highlight)")
            )
        return stylesheet

    @staticmethod
    def get_global_components_stylesheet(palette_colors=None) -> str:
        """Return global QSS for Qt-owned popups, menus and primitives."""
        return (
            ThemeStylesheet.GLOBAL_COMPONENTS
            + ThemeStylesheet.get_primitives_stylesheet(palette_colors)
        )
