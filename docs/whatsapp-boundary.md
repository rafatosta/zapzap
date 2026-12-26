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
| `bridge.py` | `ZapZapBridge`, o objeto `zapZapBridge` do `QWebChannel`. Os nomes dos slots são contrato com `theme_controller.js` e `native_navigation.js`; cada chamada vira um sinal Qt que a `WebView` trata |
| `video_transfer.py` | junta e valida, em memória, os pedaços de um vídeo enviados pela página |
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
| Navegação nativa (sidebar de coluna única) | ambos | `native_navigation.js`, `commands.native_navigation_state`, `WebView`, `UnifiedSidebarController` | script + `QWebChannel` + `runJavaScript` |
| Clique em PDF | app → página | `pdf_click_controller.js` | script |
| Vídeo que o motor não decodifica | página → app | `video_fallback.js`, `bridge.py`, `video_transfer.py`, `video_player.py` | script + `QWebChannel` |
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
- `/stream/video?key=<id da mensagem>` com respostas `Range`, `[data-id]`,
  `[data-testid="video-content"]` e a propriedade `msg` (`id`, `type`, `ack`,
  `isGif`, `isViewOnce`, `mediaData.mediaStage`) dos componentes React de um
  vídeo (`video_fallback.js`);
- URLs de `static.whatsapp.net` (avatar) e o formato do título (contador);
- coluna de navegação à esquerda: `[data-navbar-item]` (ou geometria da
  coluna) e nomes de `data-icon` dos destinos em `native_navigation.js`
  (`chats`, `calls`/`phone`, `status`, `newsletter`, `communit`, `meta-ai`,
  `media`, `settings`; perfil por `img`).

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
- Só existe um `QWebChannel` por transporte: `theme_controller.js` publica a
  ponte em `window._zapZapBridge` (evento `zapzap-bridge-ready`) e os outros
  scripts a reutilizam; nunca crie um segundo `new QWebChannel`.
- `native_navigation.js` só esconde a coluna nativa com todos os destinos
  obrigatórios achados (`REQUIRED_NATIVE_DESTINATIONS`), nenhum botão
  desconhecido na coluna e a ponte conectada; qualquer falha a mostra de
  novo. Ele mede com a coluna visível dentro de um bloco síncrono (sem
  pintura) e observa só a coluna. O estado enviado tem IDs, booleanos e
  números, nunca texto da página.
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
`msg-container`, módulos `WAWebUserPrefsGeneral`/`WAWebSettingsFBT`, a
prontidão do controlador de tema e, pelo próprio `native_navigation.js`
(registrado desligado, sem esconder nada), a coluna de navegação, cada botão
nativo usado pela sidebar de coluna única (`native_nav_*`; Meta AI e Mídia
só avisam) e a ausência de botões desconhecidos. A sonda só conta elementos e lê booleanos:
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
  de conversas não carregou no `--timeout`; com `--actions`, um `FAIL` de
  ação também dá 1. `--json` imprime o resultado
  para comparar entre releases.
- `--actions` roda, depois das checagens, ações reversíveis na página:
  `theme` alterna claro/escuro pelo próprio `theme_controller.js` e volta ao
  tema do ZapZap; `navigation` abre Chamadas, Status, Comunidades, Canais e
  Configurações pelo `open()` do `native_navigation.js` (o mesmo clique da
  sidebar), confere que o destino ficou ativo e volta para Conversas;
  `search` foca a busca da lista de conversas e a fecha com Escape, sem
  digitar nada. `--actions=theme,search` escolhe grupos; sem a flag o smoke
  continua só leitura. Cada ação devolve `OK`, `WARN`, `FAIL` ou `SKIP` com
  um código de motivo e booleanos (por exemplo `active_not_detected` quando o
  clique funcionou mas o item ativo não foi reconhecido, `not_restored`
  quando a página não voltou ao estado inicial); nunca lê texto, não envia
  nada e não mexe em dados da conta. Com uma conversa aberta, a busca fecha
  tirando o foco, porque Escape também fecharia a conversa. Não mexa na
  janela enquanto as ações rodam.
- Não cobre visor de mídia/PDF, painel de expressões, `message-yourself-row`
  nem o seletor integrado de contas; confira esses na
  [validação manual](manual-checks.md).
