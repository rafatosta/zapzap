# Fronteira com o WhatsApp Web

Leia quando o WhatsApp Web mudar e algo quebrar, ou antes de tocar em
`features/browser/web/`, `features/browser/whatsapp/` ou nos scripts injetados.
Detalhes de cada recurso ficam na área correspondente; o plano completo está em
[architecture-review.md](architecture-review.md#7-fronteira-com-o-whatsapp-web-proposta).

## Pacote `features/browser/whatsapp/`

| Módulo | Papel |
|---|---|
| `session.py` | `WhatsAppSession`: por conta, registra os scripts no perfil, liga a ponte e executa comandos no documento carregado. Sem estado além da ponte; a `WebView` a recria (`WebView._whatsapp()`) quando o perfil ou a página mudam |
| `commands.py` | JavaScript executado no documento já carregado, como funções puras sem Qt (toast, tema, som, PDF, seletor, lista, colar texto, Esc, novo chat) e a leitura do contador no título |
| `bridge.py` | `ZapZapBridge`, o objeto `zapZapBridge` do `QWebChannel`. Os nomes dos slots são contrato com `theme_controller.js`; cada chamada vira um sinal Qt que a `WebView` trata |
| `page_scripts.py` | leitura de `scripts/*.js` com placeholders e registro de `QWebEngineScript` |
| `scripts/` | os scripts injetados |

A `WebView` continua dona do widget, do perfil (UA, cache, cookies, corretor,
downloads, notificações), da carga e do ciclo de vida, e mantém a API pública
que o `BrowserController` usa. Ainda fora do pacote: `clipboard_image.py`,
`deeplink.py`, `open_chat.py`, `native_shortcuts.py` e
`accounts/domain/profile_sync.py`, que também executam JavaScript.

## Canais

| Canal | Direção | Onde | Mecanismo |
|---|---|---|---|
| Carga, retry e backoff de crash | app → página | `web_view.py`, `renderer_crash_backoff.py` | `load()`, `loadingChanged` |
| Perfil, UA, cache, cookies, corretor | app → engine | `WebView._configure_profile` | `QWebEngineProfile` |
| Contador de não lidas | página → app | `commands.unread_count_from_title` | dígitos do `<title>` |
| Notificações | página → app | `NotificationService`, `account_activation.py` | `setNotificationPresenter` |
| Som de mensagem | app → página | `notification_sound_guard.js` | script + `runJavaScript` |
| Tema e seletor integrado de contas | ambos | `theme_controller.js`, `bridge.py`, `session.py`, `PageController` | `QWebChannel` + módulos internos do WhatsApp |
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

- Fora de `features/browser/whatsapp/`, não escreva JavaScript para o
  WhatsApp nem chame `runJavaScript` com código novo: acrescente uma função
  em `commands.py` e um método em `WhatsAppSession`.
- Registre scripts só por `page_scripts.install_script()` (e `read_script()`
  para placeholders); não monte `QWebEngineScript` à mão. `qwebchannel.js` usa
  `install_web_channel()` e precisa vir antes do script que o consome.
- Scripts em `features/browser/whatsapp/scripts/` são ativos em runtime: o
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
  compatibilidade com o WhatsApp remoto. Valide em sessão real com o smoke
  test abaixo e as [validações manuais](manual-checks.md).

## Smoke test com sessão real

`tools/whatsapp_smoke.py` abre o WhatsApp Web real numa janela, injeta o
`theme_controller.js` e confere se as dependências frágeis acima ainda
existem: `#side`, `#main`, `chatlist-header`, linhas e títulos da lista,
filtros, contador de não lidas, formato do título, compositor Lexical,
`msg-container`, módulos `WAWebUserPrefsGeneral`/`WAWebSettingsFBT` e a
prontidão do controlador de tema. A sonda só conta elementos e lê booleanos:
não devolve texto de mensagens, nomes nem números. Fica fora da suíte porque
exige tela, internet e login; rode antes de cada release ou quando um recurso
injetado parar de funcionar.

```bash
flatpak run --filesystem="$PWD" --command=python3 --env=PYTHONPATH="$PWD" \
  com.rtosta.zapzap tools/whatsapp_smoke.py --wait-for-chat
```

- Sem `--account`, usa um perfil próprio (`zapzap-smoke`): na primeira vez,
  escaneie o QR code como um novo aparelho conectado; depois a sessão fica.
- `--account <id>` usa o perfil da conta do ZapZap. Feche o ZapZap antes: o
  script se recusa a rodar se outra instância responder.
- `--wait-for-chat` espera você abrir uma conversa à mão para conferir o
  compositor e as mensagens; sem ele, essas checagens saem como `SKIP`. O
  contador de não lidas só é conferido se o título mostrar `(N)`.
- Saída: `OK`, `WARN` (gancho opcional ausente), `FAIL` (com o script que
  depende dele) e `SKIP`. Código 0 sem `FAIL`, 1 com `FAIL`, 2 se a lista
  de conversas não carregou no `--timeout`. `--json` imprime o resultado
  para comparar entre releases.
- Não cobre visor de mídia/PDF, painel de expressões, `message-yourself-row`
  nem o seletor integrado de contas; confira esses na
  [validação manual](manual-checks.md).
