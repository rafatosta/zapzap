# Configurações e preferências

Onde: domínios em `core/config/settings/`, shell em
`features/settings/shell/`, páginas em `features/settings/pages/<nome>/`,
onboarding em `features/initial_setup/`, linhas e cards em
`ui/components/settings_*`.

## Nova preferência

1. Chave, tipo e padrão numa classe de domínio de `core/config/settings/`,
   com propriedade de semântica de produto (inversões de chaves legadas ficam
   escondidas no domínio).
2. Chave antiga preservada ou migração explícita.
3. Decida quando o valor é lido: se for antes de `QApplication` ou do perfil
   WebEngine, a mudança pede reinício completo
   (`SettingsPage.set_restart_required()`).
4. Atualize onboarding e páginas irmãs que expõem a mesma preferência.
5. Teste padrão, persistência, alteração e restauração.

Use `SettingsManager` direto só em código legado; não crie outra abstração
dentro de uma página.

## Nova página

1. Pacote `pages/<nome>/` com `model.py` (valores e opções), `view.py`
   (widgets, texto, acessibilidade), `controller.py` (sinais, persistência,
   efeitos) e `__init__.py`; inclua o pacote em `pyproject.toml`.
2. Registre um descritor lazy com ID estável em `SettingsController._pages()`.
   Só o shell e a página `accounts` são construídos ao abrir; as demais na
   primeira seleção, singleton até fechar o painel. Navegue sempre por ID ou
   tipo público, nunca pelo índice do `QStackedWidget`.
3. PyInstaller (macOS, Windows) precisa da coleta explícita de
   `zapzap.features.settings.pages` por causa dos loaders dinâmicos.
4. Reutilize `SettingsPage`, `SettingsSection`, `SettingsCard` (divisores
   automáticos) e as linhas de `settings_rows`, que derivam nome e descrição
   acessíveis do título e da descrição.
5. Persista IDs estáveis, nunca o rótulo traduzido.
6. Imports de diálogos e de serviços pesados ficam dentro dos handlers que os
   abrem; o detalhe técnico colapsado de `debugging` também não constrói
   `QTextEdit`/fonte fixa até expandir. O `application.main` segue a mesma
   regra para relatórios, onboarding, doação e provisionamento de dicionário.

## Domínios com armadilhas

- **Cache HTTP:** `performance/cache_size_max` em MiB; valores ausentes,
  inválidos, negativos ou acima de 2047 viram `0` (automático do Qt) e são
  reparados. A conversão para bytes fica no domínio, nunca acima de
  `INT32_MAX`.
- **Memória JS:** `performance/js_memory_limit_index` é a fonte; a legada
  `performance/js_memory_limit_mb` continua sincronizada. Cookies persistentes
  chegam a `setPersistentCookiesPolicy()`.
- **Perfis de renderização:** `Default` e `Compatibility` são combinações
  explícitas de booleanos; `Manual` é derivado quando nada coincide, sem
  marcador persistido. `SetupManager` só traduz preferências em flags.
- **Parâmetros passados ao Qt** são normalizados no domínio e aplicados por
  uma fronteira estreita: zoom inválido volta a `1.0`, corretor inválido é
  desligado, falha do controlador de tema usa `ForceDarkMode`, destino de
  download rejeitado tenta o padrão. Nada disso envolve o bootstrap num
  `try/except` amplo.
- **Sidebar:** `system/sidebar` é independente do painel flutuante e do
  seletor integrado. `system/unified_sidebar_enabled` (padrão `True`) e
  `system/unified_sidebar_pinned` (lista de IDs; vazia é gravada como `""`
  para não voltar ao padrão) ficam em `AppearanceSettings`.
- **Permissões:** `PermissionSettings` (`permissions/auto_grant/<id>`) é a
  fonte; `PermissionsManager` só liga os IDs às features do WebEngine. As duas
  de tela também decidem, no início, se a captura existe, por isso mudá-las
  mostra a barra de reinício completo em Permissões.

## Testes

`test_settings_lazy_loading.py`, `test_settings_card.py`,
`test_settings_radio_group.py`, `test_settings_row_accessibility.py`,
`test_http_cache_size.py`, `test_qt_parameter_fallbacks.py`,
`test_performance_experimental_settings_ui.py`, `test_initial_setup_ui.py` e
um `test_<página>_settings_ui.py` por página.
