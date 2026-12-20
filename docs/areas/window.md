# Janela principal e Acesso rápido

Onde: `app/main_window_controller.py`, `app/window_lifecycle.py`,
`ui/components/` (`MainWindowView`, `ClientSideWindow`,
`FloatingMonitoringPanel`, `IntegratedAccountSelector`), parte JS em
`theme_controller.js` (`QuickAccountsController`).

## Janela principal

- `MainWindowController` (em `app`) compõe navegador, configurações, atalhos e
  menus sobre `MainWindowView`. Estrutura visual fica em `ui.components`;
  não crie controladores na camada de UI.
- `WindowLifecycle` é único para janela nativa e moldura CSR
  (`ClientSideWindow`): geometria, fechamento, segundo plano, bandeja e estado
  normal/maximizado/fullscreen. Mudanças de mostrar, ocultar, fechar e
  restaurar vão nele para o comportamento ser idêntico nos dois modos.
- Chaves `main/geometry` e `main/windowState` (via `WindowSettings`). Tipo
  inválido vira `QByteArray` vazio; conteúdo rejeitado por
  `restoreGeometry()`/`restoreState()` é descartado e a janela usa o padrão.
- `request_close()` respeita o segundo plano; ações **Sair** usam
  `request_quit()`. Não conecte sinais direto a `closeEvent`: chame `close()`
  para o Qt gerar um evento real.
- Só a janela superior registra seu estado ao ser ocultada. No CSR, o
  conteúdo incorporado recebe eventos tardios durante a destruição, quando o
  host já pode ser inválido: identifique a origem em `hideEvent`.
- A barra de título nativa acompanha claro/escuro por `setColorScheme` quando
  o Qt oferece; em Qt antigo ou com decoração server-side o compositor decide.

## Painel flutuante

- Janela `Qt.Tool` sem parent, com título e fechamento do sistema; não conhece
  `User` nem WebEngine: recebe `FloatingAccountEntry` (ID original, inclusive
  numérico, nome, avatar, não lidas, seleção, habilitação) e é atualizado por
  `accounts_changed` e `pages.currentChanged` só enquanto está ligado ou
  visível; mostrar o painel reconstrói as linhas.
- Modos persistidos: `always` (padrão), `when_hidden`, `on_demand`. Fechar ou
  `Esc` dispensa até a próxima transição real de visibilidade da principal ou
  um pedido explícito (Exibir, bandeja, Aparência); atualizações de dados ou
  de opções nunca reabrem um painel dispensado. Fechar não desliga a
  preferência.
- Chaves `system/floating_monitoring_panel_{enabled,mode,on_top,remember_position,lock_position,position}`;
  a posição é um `QPoint` independente da geometria da principal (não salve
  tamanho). Subopções ficam ocultas com o painel desligado e mantêm o valor.
- No Wayland o compositor posiciona: lembrar, bloquear e reset ficam
  indisponíveis com explicação, sem apagar valores. Bloquear corrige movimentos
  por timer e mantém fechamento nativo e desbloqueio acessível.
- O controller observa Show/Hide e estado só do host superior (nativo ou CSR)
  com atualização coalescida; o shutdown para o timer, salva a posição quando
  permitido e oculta o painel.

## Seletor integrado de contas

- Um único botão `view_grid` na sidebar do WhatsApp, sem avatar da conta
  atual, com ponto de atividade quando **outras** contas habilitadas têm não
  lidas (calculado no `BrowserController`).
- O popover (`Qt.Popup`) omite a conta atual e as desativadas, prioriza as
  com não lidas e reutiliza `activate_account` com o ID original. Abre acima
  do botão, limitado ao monitor. Com a opção desligada ele não guarda linhas.
- O popover de atualização só é criado quando há versão nova
  (`BrowserController._ensure_update_popover`).
- O clique envia só a geometria CSS pela ponte WebChannel; a `WebView` aplica
  o zoom e converte para coordenadas globais. O estado é ressincronizado após
  cada recarga.
- Sem sidebar real ou sem espaço medido, não há botão: nunca sobreponha
  conversas nem controles nativos. Com a opção desligada o observer não varre
  o DOM.
- `system/integrated_account_selector_enabled` e o painel flutuante são
  independentes entre si e da sidebar do ZapZap (`system/sidebar`); ambos
  `False` por padrão.

## Testes

`test_window_state_restore.py`, `test_native_titlebar_theme.py`,
`test_main_window_shortcuts.py`, `test_quick_access_integration.py`,
`test_quick_access_panels_ui.py`, `test_appearance_settings_ui.py`. Manual:
[barra de título](../manual-checks.md#barra-de-título-nativa),
[painel flutuante](../manual-checks.md#painel-flutuante-de-acesso-rápido),
[seletor integrado](../manual-checks.md#seletor-integrado-de-contas).
