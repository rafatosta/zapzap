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

## Colagem

- **Imagem:** o ZapZap nunca escreve no clipboard global. A antiga
  normalização ao ativar a janela regravava seleções de outros apps (#498,
  #523, #969). Em Ctrl+V, Shift+Insert e **Colar** do menu, `clipboard_image.py`
  decide pela lista de formatos (`hasText()` também é verdadeiro para URLs de
  "Copiar imagem"): sem texto real e sem arquivos locais, os bytes originais
  viram `File` num paste sintético, com fallback por drop em `#main`; o resto
  segue a colagem nativa. Quando a imagem fica com o `KeyPress`, o
  `ShortcutOverride` da mesma tecla também não chega ao QtWebEngine: ele
  guardaria um comando "Paste" e o enviaria com a próxima tecla, colando a
  imagem de novo.
- **Sem formatação:** Ctrl+Shift+V (Cmd+Shift+V) insere só o texto no editor
  focado; Ctrl+V não muda.

## Testes

`test_resizable_chat_list.py`, `test_clipboard_image_paste.py`,
`test_plain_text_paste.py`, `test_quick_access_integration.py`
(`ThemeFallbackRecoveryWebTests`), `test_whatsapp_smoke.py` (sonda do smoke
test em página sintética). Manual:
[tema](../manual-checks.md#tema-do-whatsapp),
[lista](../manual-checks.md#lista-redimensionável-de-conversas),
[colagem](../manual-checks.md#colagem-de-imagens).
