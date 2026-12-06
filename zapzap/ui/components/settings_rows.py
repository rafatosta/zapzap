from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractButton,
    QBoxLayout,
    QHBoxLayout,
    QSizePolicy,
    QWidget,
    QWIDGETSIZE_MAX,
    QVBoxLayout,
)

from zapzap.ui.primitives import (
    Button,
    ComboBox,
    Label,
    LineEdit,
    SegmentedControl,
    SegmentedControlRadius,
    SegmentedControlSize,
    ToggleSwitch,
)


class SettingsToggleSwitch(ToggleSwitch):
    """
    Toggle switch específico para telas de configurações.

    Especializa o componente genérico ToggleSwitch apenas para definir um
    objectName próprio, permitindo estilização específica via QSS/CSS.
    """

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.setObjectName("SettingsToggleSwitch")


class _BaseRow(QWidget):
    """
    Classe base para linhas de configuração.

    Fornece a estrutura visual comum das linhas de configurações:
    título, descrição opcional e um controle alinhado à direita.

    Esta classe deve ser usada como base para componentes mais específicos,
    como linhas com switch, combo box, botão, campo de texto ou seletor de caminho.
    """

    def __init__(
        self,
        title,
        description="",
        control=None,
        parent=None,
        control_stretch=0,
    ):
        super().__init__(parent)

        self.setMinimumHeight(64)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(16)

        text_col = QWidget()
        col = QVBoxLayout(text_col)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)

        self.title_label = Label(title, "row_title")
        self.title_label.setObjectName("SettingsRowTitle")
        col.addWidget(self.title_label)

        self.description_label = None

        if description:
            self.description_label = Label(description, "row_description")
            self.description_label.setObjectName("SettingsRowDescription")
            self.description_label.setWordWrap(True)
            col.addWidget(self.description_label)

        layout.addWidget(text_col, 1)

        if control is not None:
            layout.addWidget(
                control,
                control_stretch,
                Qt.AlignmentFlag.AlignVCenter,
            )
            # Assistive technology gets the row's visible copy unless the page
            # set its own. A button keeps its text as its name, so voice
            # control still finds "Apply", and gets the row title as context.
            labeled = isinstance(control, QAbstractButton) and bool(control.text())
            if not labeled and not control.accessibleName():
                control.setAccessibleName(title)
            if not control.accessibleDescription():
                control.setAccessibleDescription(
                    title if labeled else description or title
                )

        self.control = control


class SettingsLabelRow(_BaseRow):

    def __init__(self, title, description="", parent=None):
        super().__init__(title, description, parent=parent)


class SettingsSubgroupHeader(QWidget):
    """Compact label that names a set of dependent controls."""

    def __init__(self, title, description="", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 4)
        layout.setSpacing(4)

        self.title_label = Label(title, "row_title")
        self.title_label.setObjectName("SettingsSubgroupTitle")
        layout.addWidget(self.title_label)

        self.description_label = None
        if description:
            self.description_label = Label(description, "row_description")
            self.description_label.setObjectName("SettingsSubgroupDescription")
            self.description_label.setWordWrap(True)
            layout.addWidget(self.description_label)


class SettingsSwitchGroup(QWidget):
    """Labeled switch rows that wrap from columns to a vertical stack."""

    STACK_BREAKPOINT = 480
    MAX_COLUMN_WIDTH = 320

    def __init__(self, title, *rows, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.header = SettingsSubgroupHeader(title, parent=self)
        layout.addWidget(self.header)

        self.rows_container = QWidget(self)
        self.rows_layout = QBoxLayout(
            QBoxLayout.Direction.LeftToRight,
            self.rows_container,
        )
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(20)
        self.rows = tuple(rows)
        for row in self.rows:
            row.setMaximumWidth(self.MAX_COLUMN_WIDTH)
            self.rows_layout.addWidget(row)
        self.rows_layout.addStretch(1)
        layout.addWidget(self.rows_container)

    def resizeEvent(self, event):
        stacked = event.size().width() < self.STACK_BREAKPOINT
        direction = (
            QBoxLayout.Direction.TopToBottom
            if stacked
            else QBoxLayout.Direction.LeftToRight
        )
        maximum_width = (
            QWIDGETSIZE_MAX if stacked else self.MAX_COLUMN_WIDTH
        )
        for row in self.rows:
            row.setMaximumWidth(maximum_width)
        if self.rows_layout.direction() != direction:
            self.rows_layout.setDirection(direction)
        super().resizeEvent(event)


class SettingsSwitchRow(_BaseRow):
    """
    Linha de configuração com switch liga/desliga.

    Indicada para opções booleanas, como habilitar notificações,
    iniciar minimizado ou ativar algum recurso experimental.
    """

    def __init__(self, title, description="", checked=False, parent=None):
        self.checkbox = SettingsToggleSwitch()
        self.checkbox.setChecked(checked)
        super().__init__(title, description, self.checkbox, parent)


class SettingsComboBox(ComboBox):
    """
    ComboBox específico para telas de configurações.

    Define um objectName próprio para manter a estilização visual consistente
    com os demais componentes de configuração.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsComboBox")


class SettingsSelectRow(_BaseRow):
    """
    Linha de configuração com lista suspensa.

    Indicada para configurações que exigem a escolha de uma opção entre várias,
    como idioma, tema, modo de execução ou perfil de desempenho.
    """

    def __init__(self, title, description="", items=None, parent=None):
        self.combo = SettingsComboBox()

        if items:
            self.combo.addItems(items)

        super().__init__(title, description, self.combo, parent)


class SettingsSegmentedRow(_BaseRow):
    """Settings row backed by a reusable exclusive segmented control."""

    def __init__(
        self,
        title,
        description="",
        options=(),
        value=None,
        size=SegmentedControlSize.MEDIUM,
        radius=SegmentedControlRadius.LARGE,
        parent=None,
    ):
        self.segmented = SegmentedControl(
            options=options,
            value=value,
            size=size,
            radius=radius,
        )
        self.segmented.setAccessibleName(title)
        super().__init__(title, description, self.segmented, parent)


class SettingsPathRow(_BaseRow):
    """
    Linha de configuração para caminhos de arquivos ou diretórios.

    Combina um campo de texto expansível com um botão de navegação,
    normalmente usado para abrir um QFileDialog.
    """

    def __init__(
        self,
        title,
        description="",
        path="",
        button_text="Browse…",
        parent=None,
    ):
        box = QWidget()
        box.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)

        self.line_edit = LineEdit(path)
        self.line_edit.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        self.button = Button(button_text)
        # The row's control is this container, so name the field itself.
        self.line_edit.setAccessibleName(title)
        self.line_edit.setAccessibleDescription(description or title)
        self.button.setAccessibleDescription(title)

        layout.addWidget(self.line_edit, 1)
        layout.addWidget(self.button)

        super().__init__(
            title,
            description,
            box,
            parent,
            control_stretch=1,
        )
        # Named above on the field; the container would only repeat it.
        box.setAccessibleName("")
        box.setAccessibleDescription("")


class SettingsActionRow(_BaseRow):
    """
    Linha de configuração com botão de ação.

    Indicada para comandos diretos, como abrir logs, limpar cache,
    restaurar configurações ou testar uma funcionalidade.
    """

    def __init__(self, title, description="", button_text="Open", parent=None):
        self.button = Button(button_text)
        super().__init__(title, description, self.button, parent)


class SettingsTextRow(_BaseRow):
    """
    Linha de configuração com campo de texto simples.

    Indicada para valores textuais editáveis, como nome, URL,
    comando customizado ou outro valor livre.
    """

    def __init__(self, title, description="", text="", parent=None):
        self.line_edit = LineEdit(text)
        super().__init__(title, description, self.line_edit, parent)


class SettingsPasswordRow(SettingsTextRow):
    """
    Linha de configuração com campo de senha.

    Reutiliza SettingsTextRow, mas configura o LineEdit para ocultar
    o conteúdo digitado usando EchoMode.Password.
    """

    def __init__(self, title, description="", text="", parent=None):
        super().__init__(title, description, text, parent)
        self.line_edit.setEchoMode(LineEdit.EchoMode.Password)
