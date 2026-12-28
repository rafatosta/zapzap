# Relatórios, diagnóstico e memória

Onde: `core/reporting/` (documento, sanitização, builder, fingerprint, fila,
Markdown, `capture`), `features/reporting/` (formulário, revisão, histórico),
`core/diagnostics/webengine_probe.py`, `tools/webengine_ab.py`,
`tools/memory/`. Documentos detalhados: [reporting.md](../reporting.md),
[webengine-crash-investigation.md](../webengine-crash-investigation.md),
[memory-benchmark.md](../memory-benchmark.md).

## Relatórios de problemas

- Fluxo fixo: preencher → revisar → copiar e abrir o GitHub → o usuário
  publica. Revisar não persiste, não copia nem abre o navegador.
- Não há serviço intermediário nem credencial GitHub no cliente. Só o título
  vai na URL da página oficial de issues; corpo, logs e diagnóstico vão para a
  área de transferência. `opened_on_github` só diz que a página foi aberta.
- A captura de crashes (`core.reporting.capture`) só grava no
  `LocalReportStore` (`AppLocalDataLocation/ZapZap/reports`, até 20 JSON, 30
  dias); sem rede, clipboard ou navegador. `reporting/crash_prompts` autoriza
  só preparar e avisar na próxima inicialização.
- Ao acrescentar dados, atualize junto builder, formatador, prévia canônica,
  sanitizador e testes. Nunca colete storage do WebEngine, mensagens,
  contatos, cookies ou o ambiente completo; diagnósticos de runtime usam
  allowlists e blocos estruturados, com campos indisponíveis vazios em vez de
  depender de `lspci`, `vainfo` ou `vulkaninfo`.

## Encerramentos nativos

- `CrashSessionMonitor` mantém um marcador JSON por sessão (ambiente
  sanitizado, fase, offset do faulthandler) e `.session-active` entre o
  início e `aboutToQuit`. Na execução seguinte, o relatório usa o ambiente
  anterior e só o último registro fatal daquela sessão; nunca o histórico nem
  o ambiente novo. A fronteira Python não prova causa nativa.
- `webengine_probe` é opt-in por variável de processo, falha aberto, tem
  retenção limitada e não consulta `page()` nem conteúdo. Eventos novos
  reutilizam `WebEngineProbe.technical` com vocabulário fechado e sem
  identidade de conta. Variantes A/B não viram preferência nem workaround de
  produção.

## Benchmark de memória

O coordenador usa só a biblioteca padrão e cada repetição roda num processo
novo; `--without-webengine` usa `StubWebView` e não pode carregar
`PyQt6.QtWebEngine*`. Por isso imports de WebEngine fora do caminho de
navegação (downloads, permissões, páginas de Configurações) são tardios.
`tools/memory/benchmark_webengine.py` cobre o outro lado: mede o processo
principal e os processos filhos reais do QtWebEngine com páginas sintéticas e
perfis isolados por conta, sem rede. Compare medianas de PSS/USS na mesma
máquina; valores absolutos não são contrato de CI.

## Testes

`test_reporting.py`, `test_reporting_ui.py`, `test_debugging_settings_ui.py`,
`test_webengine_diagnostics.py`, `test_memory_benchmark.py`.
