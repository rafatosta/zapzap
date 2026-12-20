"""Browser sidebar components."""

from gettext import gettext as _

from PyQt6.QtCore import QRectF
from PyQt6.QtCore import QSize
from PyQt6.QtCore import Qt
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtGui import QFont
from PyQt6.QtGui import QPainter
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QFrame
from PyQt6.QtWidgets import QPushButton
from PyQt6.QtWidgets import QSizePolicy
from PyQt6.QtWidgets import QSpacerItem
from PyQt6.QtWidgets import QVBoxLayout

from zapzap.core.theme.theme_manager import ThemeManager

class BrowserSidebarButton(QPushButton):
    """Icon-only button used inside the browser sidebar."""

    BUTTON_SIZE = 40
    ICON_SIZE = 20
    BORDER_RADIUS = 10

    def __init__(self, object_name="", parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setText("")
        self.setFlat(True)
        self.setMinimumSize(QSize(self.BUTTON_SIZE, self.BUTTON_SIZE))
        self.setIconSize(QSize(self.ICON_SIZE, self.ICON_SIZE))
        self.setProperty("zapzap", "sidebar-button")
        if object_name:
            self.setObjectName(object_name)


def native_destination_label(destination):
    """Translated label of a WhatsApp destination ID (never persisted)."""
    labels = {
        "chats": _("Chats"),
        "calls": _("Calls"),
        "status": _("Status"),
        "communities": _("Communities"),
        "channels": _("Channels"),
        "meta_ai": _("Meta AI"),
        "media": _("Media"),
        "settings": _("WhatsApp settings"),
        "profile": _("WhatsApp profile"),
    }
    return labels.get(destination, destination)


def paint_count_badge(widget, painter, count, anchor):
    """Paint the sidebar's one counter style: a pill over ``anchor``'s corner.

    Shared by account avatars and WhatsApp destinations so every counter in
    the column looks the same.
    """
    text = "99+" if count > 99 else str(count)
    font = QFont(widget.font())
    font.setPixelSize(10)
    font.setBold(True)
    painter.setFont(font)
    metrics = painter.fontMetrics()
    height = 16.0
    width = max(height, metrics.horizontalAdvance(text) + 8.0)
    right = min(anchor.right() + 4.0, float(widget.width()) - 1.0)
    top = max(anchor.top() - 4.0, 1.0)
    rect = QRectF(right - width, top, width, height)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(widget.palette().color(QPalette.ColorRole.Window))
    painter.setBrush(QColor(ThemeManager.get_color("activity")))
    painter.drawRoundedRect(rect, height / 2, height / 2)
    # Dark text on the activity colour keeps contrast in both themes.
    painter.setPen(QColor("#0b141a"))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
    return rect


class NativeDestinationButton(BrowserSidebarButton):
    """A WhatsApp Web destination (Chats, Calls...) shown in ZapZap's column."""

    def __init__(self, destination, parent=None):
        super().__init__(f"btn_native_{destination}", parent)
        self.destination = destination
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._label = ""
        self._count = 0

    @property
    def count(self):
        return self._count

    def set_label(self, label):
        self._label = label
        self._refresh_text()

    def set_count(self, count):
        count = max(0, int(count or 0))
        if count != self._count:
            self._count = count
            self._refresh_text()
            self.update()

    def _refresh_text(self):
        label = self._label
        if self._count:
            label = _("{label}: {count} unread").format(
                label=self._label, count=self._count
            )
        self.setToolTip(label)
        self.setAccessibleName(label)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._count:
            return
        icon = self.iconSize()
        anchor = QRectF(
            (self.width() - icon.width()) / 2,
            (self.height() - icon.height()) / 2,
            icon.width(),
            icon.height(),
        )
        painter = QPainter(self)
        paint_count_badge(self, painter, self._count, anchor)
        painter.end()


class UpdateIndicatorButton(BrowserSidebarButton):
    """Icon-only update action exposing pointer and keyboard presence."""

    pointer_entered = pyqtSignal()
    pointer_exited = pyqtSignal()
    focus_entered = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__("btn_update_available", parent)

    def enterEvent(self, event):
        self.pointer_entered.emit()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.pointer_exited.emit()
        super().leaveEvent(event)

    def focusInEvent(self, event):
        self.focus_entered.emit()
        super().focusInEvent(event)

class BrowserSidebar(QFrame):
    """Sidebar that hosts account buttons and browser actions."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("browser_sidebar")
        self.setMinimumSize(QSize(50, 0))
        self.setMaximumSize(QSize(50, 16777215))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFrameShadow(QFrame.Shadow.Raised)
        self._setup_ui()
        self.retranslate_ui()

    def _setup_ui(self):
        self.verticalLayout = QVBoxLayout(self)
        self.verticalLayout.setContentsMargins(5, 6, 5, 6)
        self.verticalLayout.setObjectName("verticalLayout")

        self.page_buttons_layout = QVBoxLayout()
        self.page_buttons_layout.setSpacing(3)
        self.page_buttons_layout.setObjectName("page_buttons_layout")
        self.verticalLayout.addLayout(self.page_buttons_layout)

        self.line = QFrame(self)
        self.line.setFrameShape(QFrame.Shape.HLine)
        self.line.setFrameShadow(QFrame.Shadow.Sunken)
        self.line.setObjectName("line")
        self.verticalLayout.addWidget(self.line)

        # Actions live in a nested layout; a container widget added nothing.
        self.layout_2 = QVBoxLayout()
        self.layout_2.setContentsMargins(0, 0, 0, 0)
        self.layout_2.setSpacing(6)
        self.layout_2.setObjectName("layout_2")

        self.btn_new_account = BrowserSidebarButton(
            "btn_new_account",
            self,
        )
        self.btn_new_account.setFlat(False)
        self.layout_2.addWidget(self.btn_new_account)

        spacer = QSpacerItem(
            0,
            0,
            QSizePolicy.Policy.Minimum,
            QSizePolicy.Policy.Expanding,
        )
        self.layout_2.addItem(spacer)

        self.btn_new_chat_number = BrowserSidebarButton(
            "btn_new_chat_number",
            self,
        )
        self.layout_2.addWidget(self.btn_new_chat_number)

        self.btn_new_chat = BrowserSidebarButton(
            "btn_new_chat",
            self,
        )
        self.layout_2.addWidget(self.btn_new_chat)

        self.btn_whatsapp_lock = BrowserSidebarButton(
            "btn_whatsapp_lock",
            self,
        )
        self.btn_whatsapp_lock.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.layout_2.addWidget(self.btn_whatsapp_lock)

        self.btn_donations = BrowserSidebarButton(
            "btn_donations",
            self,
        )
        self.btn_donations.setCheckable(True)
        self.layout_2.addWidget(self.btn_donations)

        self.btn_update_available = UpdateIndicatorButton(
            self,
        )
        self.btn_update_available.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.btn_update_available.setVisible(False)
        self.layout_2.addWidget(self.btn_update_available)

        self.line_2 = QFrame(self)
        self.line_2.setFrameShape(QFrame.Shape.HLine)
        self.line_2.setFrameShadow(QFrame.Shadow.Sunken)
        self.line_2.setObjectName("line_2")
        self.layout_2.addWidget(self.line_2)

        self.btn_mute = BrowserSidebarButton(
            "btn_mute",
            self,
        )
        self.layout_2.addWidget(self.btn_mute)

        self.btn_downloads = BrowserSidebarButton(
            "btn_downloads",
            self,
        )
        self.layout_2.addWidget(self.btn_downloads)

        self.btn_open_settings = BrowserSidebarButton(
            "btn_open_settings",
            self,
        )
        self.layout_2.addWidget(self.btn_open_settings)

        self.verticalLayout.addLayout(self.layout_2)
        self._actions_spacer = spacer

        # Single-column sidebar: created hidden, placed by arrange_actions().
        self.btn_more = BrowserSidebarButton("btn_more", self)
        self.btn_more.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.btn_profile = NativeDestinationButton("profile", self)
        self.btn_profile.setCheckable(False)
        self.destination_buttons = {
            destination: NativeDestinationButton(destination, self)
            for destination in self.NATIVE_BUTTON_DESTINATIONS
        }
        for button in (self.btn_more, self.btn_profile,
                       *self.destination_buttons.values()):
            button.hide()

    # WhatsApp destinations that can appear as buttons; the profile has its
    # own button at the bottom.
    NATIVE_BUTTON_DESTINATIONS = (
        "chats",
        "calls",
        "status",
        "communities",
        "channels",
        "meta_ai",
        "media",
        "settings",
    )
    SPACER = "spacer"

    def arrange_actions(self, widgets):
        """Show exactly ``widgets`` below the accounts, in this order.

        ``BrowserSidebar.SPACER`` marks the stretch between the top and the
        bottom group. Action widgets left out are hidden, never deleted.
        """
        layout = self.layout_2
        known = set()
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                known.add(item.widget())
        widgets = [widget for widget in widgets if widget is not None]
        known.update(widget for widget in widgets if widget is not self.SPACER)
        for widget in widgets:
            if widget is self.SPACER:
                layout.addItem(self._actions_spacer)
            else:
                layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        if self.SPACER not in widgets:
            layout.addItem(self._actions_spacer)
        shown = {widget for widget in widgets if widget is not self.SPACER}
        for widget in known:
            widget.setVisible(widget in shown)

    def retranslate_ui(self):
        self.btn_new_account.setToolTip(_("New account"))
        self.btn_new_chat_number.setToolTip(
            _("New conversation by the phone number")
        )
        self.btn_new_chat.setToolTip(_("New conversation"))
        self.btn_whatsapp_lock.setToolTip(
            _("Lock or configure WhatsApp Web app lock")
        )
        self.btn_whatsapp_lock.setAccessibleName(_("WhatsApp lock"))
        self.btn_whatsapp_lock.setAccessibleDescription(
            _("Lock or configure WhatsApp Web app lock")
        )
        self.btn_donations.setToolTip(_("Support ZapZap"))
        self.btn_donations.setAccessibleName(_("Open donations page"))
        self.btn_donations.setAccessibleDescription(
            _("Show ways to support ZapZap development.")
        )
        self.btn_mute.setToolTip(_("Mute"))
        self.btn_mute.setAccessibleName(_("Mute"))
        self.btn_downloads.setToolTip(_("Downloads"))
        self.btn_downloads.setAccessibleName(_("Downloads"))
        self.btn_open_settings.setToolTip(_("ZapZap Settings"))
        self.btn_open_settings.setAccessibleName(_("ZapZap Settings"))
        self.btn_more.setToolTip(_("More"))
        self.btn_more.setAccessibleName(_("More"))
        self.btn_profile.set_label(native_destination_label("profile"))
        for destination, button in self.destination_buttons.items():
            button.set_label(native_destination_label(destination))

    def set_update_available(self, latest_version=None):
        available = bool(latest_version)
        if available:
            text = _("ZapZap {version} is available").format(
                version=latest_version
            )
            self.btn_update_available.setAccessibleName(text)
            self.btn_update_available.setAccessibleDescription(
                _("Open the official ZapZap website to download it.")
            )
        self.btn_update_available.setToolTip("")
        self.btn_update_available.setVisible(available)
