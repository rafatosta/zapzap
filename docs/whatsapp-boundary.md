# Fronteira com o WhatsApp Web

Leia quando o WhatsApp Web mudar e algo quebrar, ou antes de tocar em
`features/browser/web/` ou nos scripts injetados. Detalhes de cada recurso
ficam na área correspondente; o plano de extrair uma `WhatsAppSession` está em
[architecture-review.md](architecture-review.md#7-fronteira-com-o-whatsapp-web-proposta).

## Canais

| Canal | Direção | Onde | Mecanismo |
|---|---|---|---|
| Carga, retry e backoff de crash | app → página | `web_view.py`, `renderer_crash_backoff.py` | `load()`, `loadingChanged` |
| Perfil, UA, cache, cookies, corretor | app → engine | `WebView._configure_profile` | `QWebEngineProfile` |
| Contador de não lidas | página → app | `WebView._on_title_changed` | dígitos do `<title>` |
| Notificações | página → app | `NotificationService`, `account_activation.py` | `setNotificationPresenter` |
| Som de mensagem | app → página | `notification_sound_guard.js` | script + `runJavaScript` |
| Tema e seletor integrado de contas | ambos | `theme_controller.js`, `ZapZapBridge`, `PageController` | `QWebChannel` + módulos internos do WhatsApp |
| Lista de conversas redimensionável | app → página | `resizable_chat_list.js` | script + `runJavaScript` |
| Clique em PDF | app → página | `pdf_click_controller.js` | script |
| Downloads e permissões | página → app | `DownloadManager`, `PageController` | sinais do QtWebEngine |
| Pop-ups e links externos | página → app | `PageController.createWindow`, `popup_window.py` | `acceptNavigationRequest` |
| Colar texto puro / imagem | app → página | `web_view.py`, `clipboard_image.py`, `clipboard_table.py` | `runJavaScript` |
| Novo chat, abrir número, deep link, bloqueio | app → página | `page_controller.py`, `open_chat.py`, `deeplink.py`, `native_shortcuts.py` | teclado sintético ou URL |
| Avatar da conta | página → app | `accounts/domain/profile_sync.py` | `runJavaScript` |
| CSS/JS do usuário, toast | app → página | `CustomizationsManager`, `PageController` | `runJavaScript` |
| WebRTC shield, Ctrl+setas | app → página | `webrtc_shield.js`, `ctrl_arrow_visual_navigation_fix.js` | script |

## Dependências frágeis

Quebram quando o WhatsApp muda o build. Procure por elas antes de concluir que
o problema é do ZapZap:

- módulos internos `require("WAWebUserPrefsGeneral")` e
  `require("WAWebSettingsFBT")`, e chaves de fiber do React
  (`theme_controller.js`);
- `#main` e `#side` (lista redimensionável, colagem de imagem, seletor);
- seletores `data-testid` (`cell-frame-container`, `cell-frame-title`,
  `chatlist-header`, `chat-list-filters`, `icon-unread-count`,
  `msg-container`, `expressions-panel`, `message-yourself-row`, e prefixos de
  documento/mídia/download em `pdf_click_controller.js`), `data-icon` e
  `data-lexical-editor`;
- URLs de `static.whatsapp.net` (avatar) e o formato do título (contador).

## Regras

- Registre scripts só por `page_scripts.install_script()` (e `read_script()`
  para placeholders); não monte `QWebEngineScript` à mão. `qwebchannel.js` usa
  `install_web_channel()` e precisa vir antes do script que o consome.
- Scripts em `features/browser/web/scripts/` são ativos em runtime: o
  analisador de código morto pode não ver os identificadores Python que eles
  chamam.
- Ancore em IDs estáveis (`#side`, `#main`) e em atributos de acessibilidade,
  não em classes CSS, que mudam a cada build.
- Observers: nada de `MutationObserver` de documento inteiro com `attributes`
  sem necessidade; ignore mutações em `#main` e `#side` quando o recurso não
  depende delas e revalide o alvo antes de varrer de novo. Cada observer é
  multiplicado pelo número de contas.
- Prontidão do tema só conta depois de achar o contexto React e aplicar o
  tema, em qualquer ordem com o WebChannel. Injeção pendente não é sucesso.
- Pedidos vindos da página (ponte WebChannel) são validados contra a página
  atual e o registro vivo de contas; recuse pedidos de página em segundo
  plano, desativada, removida ou durante o shutdown.
- Não intercepte `window.prompt` nem outros diálogos do WhatsApp; ações como
  abrir conversa por número navegam por URL.
- Testes de JS usam DOM sintético com `setHtml`; eles provam contrato, não a
  compatibilidade com o WhatsApp remoto. Valide em sessão real com
  [validações manuais](manual-checks.md).
