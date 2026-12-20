# Corretor ortográfico e dicionários

Onde: `core/config/DictionaryStore`, `SetupManager` (bootstrap),
`features/dictionaries/` (`DictionariesManager`, `DictionaryService`,
`dictionary_catalog`, `SystemDictionaryProvisioner`), diálogos
`SpellcheckLanguagePickerDialog` e `DictionaryManagerDialog` em
`ui.components`.

## Modelo

- Seleção global: até dez códigos em `system/spellCheckLanguages`. A escalar
  legada `system/spellCheckLanguage` migra de forma transparente, não é
  apagada e acompanha o primeiro idioma (downgrade e `get_current_dict()`).
  Recentes em `system/recentSpellCheckLanguages`.
- `DictionaryOption.code` é o basename técnico do `.bdic`; `label` é o nome
  legível. Dicionários desconhecidos aparecem pelo basename.
- **Fonte efetiva:** o diretório padrão de `PathManager` só vale como catálogo
  completo se tiver `manifest.json` (schema 1) que corresponda exatamente a
  nomes e tamanhos de todos os `.bdic`. Nesse caso não há cópia, rede,
  importação, remoção nem `DictionaryService`. Ausente, vazio, sem manifesto
  ou divergente, vale o store gravável
  `AppDataLocation/dictionaries`, preparado por `DictionaryStore` com migração
  atômica e não destrutiva de caminhos legados antes de
  `load_webview_factory()`. Ter um `.bdic` não prova completude (a base
  Flatpak traz cinco variantes de inglês).
- Pacotes oficiais (AppImage, Snap, Flatpak) não embarcam `.bdic` nem
  publicam `QTWEBENGINE_DICTIONARIES_PATH` interno; o Flatpak remove o
  diretório herdado da base PyQt. Um teste estrutural cobre essa ausência.

## Invariantes

- Nada de rede no bootstrap. Depois do `QApplication`,
  `SystemDictionaryProvisioner` baixa uma única vez só o idioma do sistema (ou
  variante dele); falha é não fatal e se repete em outra inicialização. Os
  demais idiomas exigem ação do usuário. Nunca reinstale em silêncio após
  remoção nem substitua uma escolha manual.
- Sem seleção válida, o idioma do sistema é gravado; um dicionário sem
  relação é só padrão provisório, não gravado. O onboarding recarrega a lista
  com `dictionary_installed`.
- `DictionaryService`: HTTPS e repositório em allowlist, URL fixada ao commit,
  limites de tamanho e concorrência, SHA-256/SHA Git, escrita temporária e
  commit atômico. Falha nunca substitui um `.bdic` instalado nem deixa parcial
  com extensão final. O catálogo em cache é o fallback offline.
- O seletor é transacional: só **Aplicar** persiste e chama
  `browser.update_spellcheck()`. O menu de contexto tem só o liga/desliga e
  **Idiomas…**; não volte a criar uma `QAction` por dicionário.
- Diagnóstico registra caminho efetivo, resultado da migração, idade do cache
  e categoria da operação; nunca conteúdo de arquivos ou caminhos escolhidos
  pelo usuário.

## Catálogo-fonte

`rafatosta/qtwebengine_dictionaries` mantém `.bdic` planos e um
`manifest.json` determinístico. No checkout daquele repositório:

```bash
python tools/dictionary_manifest.py generate --archive /caminho/locale-qt6.11.zip
python tools/dictionary_manifest.py validate
```

Metadados sem evidência rastreável ficam `null`. Revise licença na fonte real
antes de publicar.

## Testes

`test_dictionary_manager.py`, `test_dictionary_options.py`,
`test_spellcheck_language_picker.py`, `test_initial_setup_ui.py`. Manual:
[dicionários](../manual-checks.md#dicionários).
