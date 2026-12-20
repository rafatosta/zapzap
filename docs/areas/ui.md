# Tema, componentes e traduções

Onde: `core/theme/` (`ThemeManager`), `ui/primitives/`, `ui/components/`,
`core/i18n/`, `po/`.

## Componentes

- Controles básicos em `ui.primitives`, composições reutilizáveis em
  `ui.components`. Uma classe visual não fica escondida na feature do seu
  primeiro consumidor; views completas podem ficar perto da feature.
- Cores da `QPalette`, `QFont` e `Typography`; nada de cores ou pesos
  paralelos. QSS pode sobrescrever fontes: aplique `setFont()` depois de
  `setStyleSheet()`.
- Corrija primeiro o componente central e audite os consumidores.
- `SegmentedControl`: valor estável em `SegmentOption.value`, rótulo traduzido
  em `label`; um único foco de teclado e estados nativos de botão.
- `CheckBox` herda de `QCheckBox` (sinais, tri-state, atalhos, papel
  acessível). Variantes: `SURFACE` em formulários, `SOFT` em opções discretas,
  `CLASSIC` em confirmações; pintura vetorial a partir da paleta.
- Ações marcáveis de `QMenu` continuam `QAction.setCheckable(True)`, com o
  indicador do tema; não embuta `CheckBox` por `QWidgetAction`.
- Verifique normal, hover, pressed, disabled, foco e alto contraste.
  `offscreen` valida propriedades e sinais, não cursor, foco do compositor ou
  aparência.

## Traduções

- Texto visível usa `gettext`. IDs persistidos ficam em `itemData` e
  `currentData`; só o rótulo é traduzido.
- Ao alterar texto: atualize extração e catálogos, preserve placeholders, URLs
  e atalhos, valide e gere os `.mo` distribuídos (comandos em
  [manutenção](../maintenance.md#traduções)).

## Testes

`test_component_typography.py`, `test_check_box.py`,
`test_segmented_control.py`, `test_shortcuts_model.py`,
`test_translations.py`, `test_turkish_translation.py`,
`test_indonesian_translation.py`.
