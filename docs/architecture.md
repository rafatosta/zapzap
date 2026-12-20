# Arquitetura do ZapZap

Visão de conjunto: camadas, regras de dependência, ciclo de vida do processo e
inventário de pacotes. Detalhes, invariantes e armadilhas de cada área ficam em
[`areas/`](README.md#áreas); o que toca o WhatsApp Web está em
[whatsapp-boundary.md](whatsapp-boundary.md).

## Camadas

```text
run.py / zapzap.__main__
        |
        v
zapzap.app                  bootstrap, SingleApplication, janela principal
        |
        +--> features.browser       contas, WebView, PageController, scripts
        +--> features.settings      shell e páginas de configurações
        +--> features.notifications fachada e backends por plataforma
        +--> outras features        tray, downloads, dicionários, permissões etc.
        |
        v
zapzap.core                 configuração tipada, ambiente, tema, i18n, diagnóstico
zapzap.ui                   primitives (controles) e components (composições)
zapzap.assets               ícones e estilos
```

Regras de dependência:

- Uma feature pode usar `core`, `ui` e `assets`. `core` não depende de páginas
  de configurações nem de features de apresentação.
- Comportamento compartilhado por duas páginas vai para um domínio em `core`;
  composição visual compartilhada vai para `ui.components`. Widgets
  reutilizáveis não ficam dentro de uma feature (o teste estrutural recusa
  `features/*/components`).
- Modelos, controladores, persistência e efeitos ficam na feature ou no
  domínio; componentes visuais recebem dados e callbacks pela interface
  pública.
- Preferências novas entram numa classe de `core/config/settings/` com chave,
  tipo e padrão estáveis; a UI consome propriedades desse domínio.

## Ciclo de vida do processo

`zapzap/app/application.py`, em ordem:

1. opções de linha de comando;
2. identidade de `QStandardPaths`, ambiente e flags Chromium por
   `SetupManager` (inclui `TMPDIR` no Flatpak e o store de dicionários) e
   factory real de `WebView`, que o QtWebEngine exige antes de existir um
   `QCoreApplication`;
3. idioma e tratamento de falhas;
4. `SingleApplication` (impede duas instâncias, coordena mensagens e
   reinícios);
5. proxy global, antes de qualquer perfil WebEngine;
6. tema, pedido de senha do proxy quando ela não é lembrada e janela
   principal;
7. D-Bus `org.freedesktop.Application` no Flatpak;
8. visibilidade inicial e onboarding;
9. `aboutToQuit`: notificações, D-Bus, tema e páginas WebEngine liberados
   explicitamente, antes do `QApplication`.

Valores lidos antes do QtWebEngine (escala, plataforma gráfica, flags
Chromium) exigem reinício completo; o resto aceita reinício só da interface.
Detalhes e armadilhas: [inicialização e encerramento](areas/startup.md).

## Contas em uma frase

`BrowserController` mantém um registro indexado por `User.id`; cada conta
habilitada tem no máximo uma `WebView` com perfil QtWebEngine próprio, e índices
de pilha ou posições visuais nunca identificam contas. Ver
[navegador e contas](areas/browser.md).

## Persistência

- `SettingsManager` (`QSettings`) para preferências, sempre por um domínio de
  `core/config/settings/`;
- `Database` (SQLite) para a tabela de contas representada por `User`;
- dados e caches seguem `QStandardPaths`; testes trocam XDG por temporários.

Não renomeie chaves sem migração. Algumas propriedades positivas invertem
chaves legadas negativas (`keep_running_in_background` versus
`system/quit_in_close`, `donation_message_enabled` versus
`notification/donation_message`); a inversão pertence ao domínio, não à view.
Valores persistidos passados ao Qt são validados no domínio, e uma falha afeta
só aquele parâmetro opcional (ver [configurações](areas/settings.md)).

## Mapa do repositório

| Caminho | Conteúdo |
|---|---|
| `zapzap/` | código distribuído e catálogos `.mo` de runtime |
| `tests/` | testes `unittest`, fixture Qt e verificações estáticas |
| `docs/` | documentação técnica |
| `po/` | fontes gettext (`.po`, `.pot`, POTFILES, LINGUAS) |
| `share/` | desktop entry, ícone, AppStream e screenshots |
| `tools/` | manifesto/runner Flatpak, traduções, A/B do WebEngine, benchmark de memória, diagnóstico de clipboard |
| `.github/packaging/`, `.github/workflows/` | builds por formato, qualidade e release |
| `pyproject.toml` | metadados, dependências, entry point e pacotes |

`build/`, `.flatpak-builder/`, `__pycache__/` e metadados gerados não são
fonte.

## Inventário de pacotes distribuídos

Verificado contra `tool.setuptools.packages`. Mantenha ordenado.

<!-- structure-check:packages:start -->
- `zapzap`
- `zapzap.app`
- `zapzap.assets`
- `zapzap.assets.icons`
- `zapzap.assets.themes`
- `zapzap.core`
- `zapzap.core.config`
- `zapzap.core.config.settings`
- `zapzap.core.diagnostics`
- `zapzap.core.environment`
- `zapzap.core.i18n`
- `zapzap.core.platform`
- `zapzap.core.reporting`
- `zapzap.core.theme`
- `zapzap.features`
- `zapzap.features.accounts`
- `zapzap.features.accounts.domain`
- `zapzap.features.alerts`
- `zapzap.features.browser`
- `zapzap.features.browser.shell`
- `zapzap.features.browser.web`
- `zapzap.features.browser.whatsapp`
- `zapzap.features.customizations`
- `zapzap.features.dictionaries`
- `zapzap.features.donation`
- `zapzap.features.downloads`
- `zapzap.features.downloads.ui`
- `zapzap.features.initial_setup`
- `zapzap.features.notifications`
- `zapzap.features.permissions`
- `zapzap.features.reporting`
- `zapzap.features.settings`
- `zapzap.features.settings.pages`
- `zapzap.features.settings.pages.about`
- `zapzap.features.settings.pages.accounts`
- `zapzap.features.settings.pages.advanced_customizations`
- `zapzap.features.settings.pages.appearance`
- `zapzap.features.settings.pages.debugging`
- `zapzap.features.settings.pages.language_downloads`
- `zapzap.features.settings.pages.network_privacy`
- `zapzap.features.settings.pages.notifications`
- `zapzap.features.settings.pages.performance_experimental`
- `zapzap.features.settings.pages.permissions`
- `zapzap.features.settings.pages.system_startup`
- `zapzap.features.settings.shell`
- `zapzap.features.shortcuts`
- `zapzap.features.startup`
- `zapzap.features.tray`
- `zapzap.ui`
- `zapzap.ui.components`
- `zapzap.ui.primitives`
<!-- structure-check:packages:end -->
