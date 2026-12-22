# Recursos injetados no WhatsApp Web

Tema nativo do WhatsApp, lista de conversas redimensionável e colagem. Regras
gerais de scripts e seletores frágeis:
[whatsapp-boundary.md](../whatsapp-boundary.md).

## Tema do WhatsApp

- `theme_controller.js` aplica o tema pelos módulos internos do WhatsApp e só
  sinaliza prontidão depois de achar o contexto React e aplicar o tema,
  independentemente da ordem de conexão do WebChannel.
- Enquanto isso, o perfil usa `ForceDarkMode` como fallback. `PageController`
  continua consultando e só libera o fallback depois de uma aplicação nativa
  confirmada, sem nova recarga e sem afetar outras contas. Falha preserva o
  fallback.

## Lista de conversas redimensionável

- `system/resizable_chat_list_enabled` (Aparência, `False`). Ligado, a
  `WebView` registra `resizable_chat_list.js` em `DocumentReady` e o executa na
  página aberta; desligado, remove o script e chama
  `window._zapZapResizableChatList.destroy()`, que devolve o layout original.
  `BrowserController.set_resizable_chat_list_enabled` leva a mudança a todas
  as contas.
- Ancorado em `#side`; camadas sobrepostas são reconhecidas pela base flexível
  em porcentagem. A alça é um separador focável (`aria-value*`, setas,
  Home/End, Enter e duplo clique restauram o padrão).
- Largura por conta no `localStorage` (`zapzap.chatListWidth`). Mínimo 85 CSS
  px; a conversa mantém pelo menos 380 px.
- Abaixo de 200 px, `data-zapzap-chat-list-compact` no `<html>` oculta
  cabeçalho, busca e filtros, sobrepõe o contador à foto, zera as margens de
  `cell-frame-container` e põe o nome do contato em `title`. Acima disso, tudo
  volta ao CSS nativo.
- **Nova conversa** abaixo de 200 px: um botão espelho no início da barra
  encaminha o clique ao original, oculto sem sair da árvore React. Sem ação ou
  rail reconhecíveis, o cabeçalho fica como está.
- A ação **Compact chat list** liga o redimensionamento e alterna entre 85 px
  e a largura anterior (guardada só na página; recarga a esquece).
- Preserve posicionamento absoluto e transforms das linhas virtualizadas. A
  chave legada `system/compact_chat_list_enabled` é ignorada, sem apagar nem
  converter.

## Ocultar Meta AI

`system/hide_meta_ai_enabled` (Aparência, `False` por padrão) controla o
`hide_meta_ai.js`. Ligado, `WhatsAppSession` registra o script no perfil da conta em
`DocumentCreation`, antes de o WhatsApp desenhar qualquer coisa, e o executa na
página já aberta; ao desligar, remove o script e chama
`window.__zapzapHideMetaAi.setEnabled(false)`. A alteração chega a todas as
contas ativas por `BrowserController.set_hide_meta_ai_enabled`. As regras ficam
numa folha de estilo construída (`adoptedStyleSheets`), fora da árvore React,
que é esvaziada ao desligar. A entrada de Meta AI na barra é o único botão de
`navbar-primary-section` com uma imagem em vez de ícone, então o CSS a oculta
desde o primeiro quadro, junto com o `<hr>` logo antes dela. O bloco de
Meta AI da tela inicial só se reconhece pelo `<title>` do ícone
(`logo-meta-ai`), que o CSS não lê: um `MutationObserver` marca o bloco quando
ele é inserido, e o callback roda antes do quadro seguinte ser pintado. Não há
temporizadores; o observador também acompanha mudanças de texto, para um
`<title>` preenchido depois, e é desconectado ao desligar, para não
acompanhar a página enquanto nada fica oculto. Se o WhatsApp mudar essa
estrutura, Meta AI volta a aparecer; se acrescentar outra entrada com imagem
na seção principal da barra, ela também fica oculta. A regra da barra supõe
que a imagem chega junto com a entrada; isso não foi verificado na página real.

## Colagem

- **Imagem:** o ZapZap nunca escreve no clipboard global. A antiga
  normalização ao ativar a janela regravava seleções de outros apps (#498,
  #523, #969). Em Ctrl+V, Shift+Insert e **Colar** do menu, `clipboard_image.py`
  decide pela lista de formatos (`hasText()` também é verdadeiro para URLs de
  "Copiar imagem"): sem texto real e sem arquivos locais, os bytes originais
  viram `File` num paste sintético, com fallback por drop em `#main`; o resto
  segue a colagem nativa.
- **Sem formatação:** Ctrl+Shift+V (Cmd+Shift+V) insere só o texto no editor
  focado; Ctrl+V não muda.

## Testes

`test_resizable_chat_list.py`, `test_hide_meta_ai.py`,
`test_clipboard_image_paste.py`,
`test_plain_text_paste.py`, `test_quick_access_integration.py`
(`ThemeFallbackRecoveryWebTests`), `test_whatsapp_smoke.py` (sonda do smoke
test em página sintética). Manual:
[tema](../manual-checks.md#tema-do-whatsapp),
[lista](../manual-checks.md#lista-redimensionável-de-conversas),
[Ocultar Meta AI](../manual-checks.md#ocultar-meta-ai),
[colagem](../manual-checks.md#colagem-de-imagens).
