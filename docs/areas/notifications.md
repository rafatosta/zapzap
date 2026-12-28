# Notificações, som e bandeja

Onde: `features/notifications/` (`NotificationService`, backends,
`account_activation.py`, monitor de Não Perturbe), `features/tray/`
(`SysTrayManager`), `notification_sound_guard.js`, ponte macOS `macos_notifications.m`
(compilada por `.github/packaging/macos/build-native.sh`).

## Modelo

| Ambiente | Backend |
|---|---|
| Flatpak/Linux | XDG Desktop Portal |
| Linux fora do Flatpak | `org.freedesktop.Notifications` |
| Windows | backend Windows |
| macOS | Qt (ponte nativa só com opt-in) |

- `NotificationService` é a fachada: regras comuns e preferências globais e
  por conta ficam nela, não nos backends.
- O clique em qualquer notificação passa por
  `account_activation.activate_account(User.id)`, único ponto que acha a
  janela, a apresenta (token de ativação no Linux) e seleciona a conta.
  Backends não chamam `getWindow()` nem o navegador.
- O som vem do áudio da página do WhatsApp, não do backend.
  `notification_sound_guard.js` silencia só o toque de mensagem (voz, vídeo e
  chamada passam) quando a opção de som está desligada, ou quando o Não
  Perturbe do desktop está ativo (`Inhibited` no KDE, `show-banners` do portal
  no GNOME) e a opção está ligada; o estado vai embutido no script para
  recargas já nascerem certas. O mute global é outro mecanismo e vale para
  todas as contas e pop-ups.
- `system/notificationCounter` controla contador da bandeja e badge nativo
  (`QApplication.setBadgeNumber()`); zero limpa. A visibilidade da bandeja não
  afeta o badge.
- `update_account_notifications` ignora uma contagem igual à do botão da conta:
  o WhatsApp reescreve o título muito mais vezes do que a contagem muda, e só
  uma mudança atualiza a dica do botão, o ícone da bandeja e `accounts_changed`.
  O botão novo ou zerado ao desativar a conta vale 0, então a primeira contagem
  diferente de 0 sempre passa.

## Invariantes e armadilhas

- D-Bus só com `PyQt6.QtDBus` (sem `dbus-python` nem outro adaptador de
  loop). Hints Freedesktop são `a{sv}` e `urgency` é `BYTE`.
- IDs e remoção idempotentes: fechar no WhatsApp fecha a nativa; o shutdown
  retira as restantes. Preserve tokens Portal/Wayland e o startup X11.
- Falha de backend nunca é silenciosa: o Freedesktop avisa em cada saída
  antecipada da inicialização e uma vez na transição para indisponível
  (reconexão preguiçosa em `notify()`); sem backend, `NotificationService`
  avisa antes de desligar as notificações da sessão.
- Bandeja: em GNOME/AppIndicator o shell decide o clique; `Trigger` ou
  `DoubleClick` alterna a janela sem abrir um segundo `QMenu`.
- **macOS:** a ponte (`libZapZapNotifications.dylib`, UserNotifications e
  Intents públicos) só carrega com `ZAPZAP_EXPERIMENTAL_NATIVE_NOTIFICATIONS=1`
  exatamente; não defina isso em builds normais. Sem biblioteca, bundle,
  autorização ou decoração, cai para Qt. Sem doação à Siri, busca de contatos
  ou scraping; metadados de grupo só explícitos, nunca inferidos do texto ou do
  badge Web. Watchdog de 5 s, PNGs temporários 0700/0600 e limpeza síncrona no
  thread principal no shutdown. Aceitação do pedido não prova entrega visível.

## Testes

`test_portal_notification_backend.py`,
`test_freedesktop_notification_backend.py`,
`test_notification_window_activation.py`, `test_notification_sound_setting.py`,
`test_notification_sound_guard.py`, `test_do_not_disturb_monitor.py`,
`test_global_mute.py`, `test_taskbar_badge.py`,
`test_macos_notification_backend.py`, `test_macos_notification_packaging.py`,
`test_notifications_settings_ui.py`; `.github/packaging/macos/test-native.sh` testa a ponte
contra um centro em memória. Manual: [Não Perturbe](../manual-checks.md#não-perturbe),
[mute](../manual-checks.md#mute-global),
[bandeja](../manual-checks.md#bandeja-do-sistema),
[Freedesktop](../manual-checks.md#backend-freedesktop-indisponível).
