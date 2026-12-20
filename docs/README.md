# Documentação técnica do ZapZap

Para quem mantém o ZapZap ou atua nele por um agente de IA; o `README.md` da
raiz é para usuários. Comece pelo [`AGENTS.md`](../AGENTS.md) e abra só o
documento da área que a tarefa toca.

## Documentos gerais

| Documento | Quando ler |
|---|---|
| [Arquitetura](architecture.md) | camadas, regras de dependência, ordem do bootstrap, persistência, pacotes |
| [Fronteira com o WhatsApp Web](whatsapp-boundary.md) | algo quebrou após mudança do WhatsApp; scripts injetados e seletores frágeis |
| [Testes](testing.md) | comandos, isolamento Qt, CI, inventário de testes |
| [Validações manuais](manual-checks.md) | roteiros em sessão gráfica real, por recurso |
| [Manutenção](maintenance.md) | changelog, ciclo de versão, contrato de documentação, traduções, empacotamento e release |
| [Convenção de commits](COMMIT_CONVENTION.md) | ao sugerir a mensagem de commit |
| [Revisão da arquitetura](architecture-review.md) | medições de desempenho e plano de refatoração (dez/2026) |
| [Opções experimentais de desempenho](performance-experimental.md) | flags de renderização e impacto |
| [Relatórios de problemas](reporting.md) | sanitização, fila local, publicação e auditoria de diagnóstico |
| [Crashes do QtWebEngine](webengine-crash-investigation.md) | atribuição por sessão, probe opt-in, A/B e backtrace |
| [Benchmark de memória](memory-benchmark.md) | cenários, métricas e comparação |
| [Auditoria dos componentes de interface](ui-components-audit.md) | hierarquias, QSS por instância e criação de widgets (dez/2026) |

## Áreas

Cada arquivo junta o essencial da arquitetura e da receita de uma área:
onde fica, decisões, invariantes, armadilhas e testes.

| Área | Features e pacotes |
|---|---|
| [Inicialização e encerramento](areas/startup.md) | `app`, `core.environment`, sinais, Flatpak, backend gráfico, autostart (`startup`) |
| [Navegador e contas](areas/browser.md) | `browser`, `accounts`, `permissions`, `customizations`, pop-ups, arraste |
| [Recursos no WhatsApp Web](areas/web-features.md) | tema do WhatsApp, lista redimensionável, colagem |
| [Janela e Acesso rápido](areas/window.md) | janela principal, CSR, painel flutuante, seletor integrado, `shortcuts` |
| [Configurações](areas/settings.md) | `settings`, `initial_setup`, domínios de `core.config.settings` |
| [Proxy e rede](areas/network.md) | proxy global, senha, strict proxy, WebRTC Shield |
| [Downloads](areas/downloads.md) | `downloads` |
| [Dicionários](areas/dictionaries.md) | `dictionaries`, corretor ortográfico |
| [Notificações e bandeja](areas/notifications.md) | `notifications`, `tray`, som, Não Perturbe, badge |
| [Tema, componentes e traduções](areas/ui.md) | `core.theme`, `ui`, `core.i18n`, `po/` |
| [Relatórios e diagnóstico](areas/reporting.md) | `core.reporting`, `reporting`, `core.diagnostics`, benchmark |
| [Versão, doações e links](areas/updates-donations.md) | `core.update_checker`, `donation`, `alerts` |

Inventário de documentos técnicos:

<!-- structure-check:docs:start -->
- `COMMIT_CONVENTION.md`
- `README.md`
- `architecture-review.md`
- `architecture.md`
- `areas/browser.md`
- `areas/dictionaries.md`
- `areas/downloads.md`
- `areas/network.md`
- `areas/notifications.md`
- `areas/reporting.md`
- `areas/settings.md`
- `areas/startup.md`
- `areas/ui.md`
- `areas/updates-donations.md`
- `areas/web-features.md`
- `areas/window.md`
- `maintenance.md`
- `manual-checks.md`
- `memory-benchmark.md`
- `performance-experimental.md`
- `reporting.md`
- `testing.md`
- `ui-components-audit.md`
- `webengine-crash-investigation.md`
- `whatsapp-boundary.md`
<!-- structure-check:docs:end -->

## Fontes de verdade

| Assunto | Fonte |
|---|---|
| Histórico e regra de registro | `CHANGELOG.md`, seção `In development` ([manutenção](maintenance.md#registro-obrigatório-de-mudanças)) |
| Commits | [COMMIT_CONVENTION.md](COMMIT_CONVENTION.md) |
| Pacotes distribuídos | `pyproject.toml`, `tool.setuptools.packages` |
| Preferências persistidas | classes de `zapzap/core/config/settings/` |
| Contas | `zapzap/features/accounts/domain/user.py` e SQLite |
| Páginas de configurações | `SettingsController._pages()` |
| Traduções | `po/*.po`, `po/zapzap.pot`, `po/POTFILES`, `po/LINGUAS` |
| Builds e releases | `.github/workflows/`, `.github/packaging/` |
| O que atualizar em cada mudança | [contrato de documentação](maintenance.md#contrato-de-documentação) |
