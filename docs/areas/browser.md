# Navegador e contas

Onde: `features/browser/shell/` (`BrowserController`, sidebar, grade),
`features/browser/web/` (`WebView`, `PageController`, pop-ups, arraste),
`features/browser/whatsapp/` (`WhatsAppSession`, comandos, ponte, scripts),
`features/accounts/` (`User`, SQLite, `profile_sync.py`). O que toca o DOM do
WhatsApp está em [whatsapp-boundary.md](../whatsapp-boundary.md).

## Modelo

```text
User (SQLite) -> registro desativado (botão, page=None)
       habilitar -> registro ativo -> WebView -> PageController
       desativar <- destruição única <-+       -> perfil WebEngine isolado
       remover   -> limpeza + retirada definitiva do registro
```

- `BrowserController` indexa o registro por `User.id`: `User`, botão lateral,
  posição, estado e `WebView` opcional. Sidebar, grade, atalhos e notificações
  usam esse ID; índices de `QStackedWidget` e posições visuais nunca
  identificam conta.
- Conta desativada tem só modelo e botão, sem `QWebEngineView` nem perfil.
  Todas as habilitadas iniciam sozinhas; nenhuma é suspensa (decisão do
  mantenedor).
- `_StartupLoadPacer` (`web_view.py`) espaça a primeira carga: a selecionada
  carrega na hora, cada outra criada no mesmo instante espera 1 s a mais;
  mostrar uma conta pendente a carrega imediatamente.
- A grade (`BrowserGridView`) é nativa, alimentada pelos mesmos `User`,
  `BrowserPageButton` e contadores da sidebar; não captura nem guarda
  `WebView`.
- Nome e avatar ficam em `users.name` e `users.icon`. `UserIcon` preserva os
  SVGs antigos e guarda fotos como PNG embutido, recortado e limitado a 256 px,
  junto das cores do ícone padrão.

## Invariantes e armadilhas

- Um perfil WebEngine por conta; nunca compartilhe armazenamento, cache ou
  scripts entre perfis. Preserve o ID especial da conta padrão.
- No máximo uma `WebView` por entrada: ativar de novo reutiliza; desativar
  anula a referência antes de desmontar; repetir desativar/encerrar é neutro.
- Falha ao construir um perfil deixa só aquela entrada em `ERROR`, sem
  página; nova ativação tenta de novo sem recriar as outras.
- Ao remover ou desativar, capture os caminhos do perfil antes de destruí-lo.
  Limpar uma conta nunca ativada resolve caminhos sem criar `WebView`.
- Um único filtro de eventos de aplicação para todas as contas
  (`_WebInputFilter`), instalado só enquanto existe uma `WebView`; ele descarta
  cedo o que não é `KeyPress`/`NativeGesture`. Não instale outro filtro em
  `QApplication` por conta: cada um custa em todo evento do app.
- Falha de carga tenta de novo em 5 s, exceto `net::ERR_TOO_MANY_RETRIES`
  (-375), que chega em `loadingChanged` depois de `loadFinished(False)`: o
  timer para e, com proxy configurado, um toast aponta para as configurações.
  Repetir multiplicaria logins falhos no proxy (~30 envios por carga).
- Crash do renderer recarrega com espera crescente (1, 3, 9, 27, 81 s); a
  contagem só zera após cinco minutos de página estável.
- Valores persistidos passados ao perfil (cache, cookies, zoom, corretor,
  tema) são validados no domínio; uma falha não pode abortar todas as contas.
  Nunca converta MiB de cache para bytes na `WebView`.
- Edição de conta é transacional: nome, avatar e User-Agent ficam em rascunho
  até **Salvar**; Cancelar, `Esc` e fechar descartam (com confirmação se houve
  mudança). A sincronização da foto faz uma consulta pontual na página do mesmo
  `User.id`, sem polling e sem gravar antes de Salvar.
- Desativar pode desabilitar visualmente **Não perturbe**, mas não sobrescreve
  o valor persistido. A conta padrão mostra **Remover** desabilitado.
- O menu de contexto da sidebar fica limitado a identidade, edição, Não
  perturbe, desativação e remoção; User-Agent e avatar ficam no diálogo.
- O cadeado da sidebar envia `Ctrl+Alt+L` por eventos Qt à `WebView` ativa no
  momento do clique; não usa JS nem guarda estado. O bloqueio é do WhatsApp.

## Pop-ups e links

- `PopupRoutingPage` classifica a primeira URL significativa antes de
  carregar. `__allowed_hosts__` e `blob`/`data`/`about` ficam no WebEngine;
  destinos externos vão uma única vez ao navegador do sistema e a página
  transitória é parada e destruída. `about:blank` espera o destino seguinte
  com timeout.
- Pop-ups internos (`InternalWebPopup`) usam o mesmo perfil da conta. A
  `WebView` mantém o registro dessas janelas e as fecha antes de destruir a
  página ou o perfil.
- O fechamento manual de um pop-up de chamada é bloqueado: destruir a página
  enquanto o WhatsApp mantém a chamada no opener pode travar o processo
  WebEngine. `windowCloseRequested` da página fecha a janela normalmente.
- Conversa por número: o diálogo só coleta; `open_chat.py` normaliza, valida
  E.164 e monta a URL; `PageController` navega para `web.whatsapp.com/send`.
  Nunca persista número ou mensagem.

## Tela cheia

O perfil de cada conta liga `FullScreenSupportEnabled`, desligado por padrão no
Qt WebEngine. `FullScreenController`, criado por cada `PageController`, responde
a `fullScreenRequested`: na visão da conta, a página passa para uma
`FullScreenWindow` própria e volta ao `WebView` ao sair, porque a barra lateral
e a barra de título ficam em volta da visão; a janela separada de uma chamada
(`InternalWebPopup`) vai ela mesma para tela cheia.

- Esc e F11 pedem a saída pela ação `ExitFullScreen` da página; se a página não
  responder em um segundo, o ZapZap sai sozinho. Os atalhos só existem durante a
  tela cheia, para não tirar o Esc do WhatsApp.
- Enquanto a página está na `FullScreenWindow`, `WebView.page()` continua
  devolvendo `whatsapp_page`: depois que outra visão assume a página,
  `QWebEngineView.page()` cria uma página nova no perfil padrão.
- `load_page()` sai da tela cheia antes de recarregar.

## Arquivos arrastados (Flatpak)

O QtWebEngine lê os caminhos quando o arraste **entra** na view
(`WebContentsAdapter::enterDrag`), então a troca acontece em
`WebView.dragEnterEvent`. Se um caminho não é legível no sandbox,
`PortalFileDrop` lê a chave FileTransfer (`application/vnd.portal.filetransfer`
ou o nome GTK 3 `application/vnd.portal.files`) e pede `RetrieveFiles` ao
portal de documentos. Uma consulta por chave, espera máxima de 1 s; sem chave
ou com falha, o arraste é recusado com um toast. Fora do Flatpak, ou com tudo
legível, nada muda. O acesso concedido vale até o fim da sessão.

## Testes

`test_browser_account_lifecycle.py` (fábrica falsa de `WebView` conta
criação, desmontagem e callbacks sem Chromium), `test_account_data_removal.py`,
`test_web_load_and_input_routing.py`, `test_whatsapp_session.py`,
`test_renderer_crash_backoff.py`,
`test_proxy_auth_reload.py`, `test_external_link_lifecycle.py`,
`test_portal_file_drop.py`, `test_send_message_to_number.py`,
`test_deeplink.py`, `test_profile_sync.py`, `test_whatsapp_app_lock.py`,
`test_full_screen.py`, `test_browser_page_button_ui.py`,
`test_browser_grid_view_ui.py`,
`test_accounts_settings_ui.py`, `test_custom_js_injection.py`,
`test_qt_parameter_fallbacks.py`. Manual:
[arraste no Flatpak](../manual-checks.md#arquivos-arrastados-no-flatpak),
[tela cheia](../manual-checks.md#tela-cheia),
[bloqueio](../manual-checks.md#bloqueio-do-whatsapp-web).
