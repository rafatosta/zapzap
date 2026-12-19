# Qt WebEngine QML (Qt 6.11) × WhatsApp Web — inventário de APIs

> Etapa 1 da reescrita do ZapZap (Rust + QML).
> Fonte: apenas a documentação oficial do Qt 6.11 e fontes externas citadas no fim.
> O código do ZapZap antigo **não** foi consultado, de propósito.
> Data do levantamento: dezembro de 2026.

## Como ler este documento

Cada API recebe uma nota de relevância para um cliente desktop do WhatsApp Web:

| Nota | Significado |
|---|---|
| **P0** | Indispensável. Sem isso o app não funciona como cliente de mensagens. |
| **P1** | Importante para a experiência esperada de um app desktop. |
| **P2** | Útil, opcional ou para depuração. |
| **—** | Irrelevante para o WhatsApp Web. |

A coluna **Onde** diz em que camada a API está:

* **QML**: disponível diretamente em `import QtWebEngine`.
* **C++**: só existe na API C++ (`QQuickWebEngineProfile`, `QWebEngine*`). Num projeto Rust + QML isso significa uma ponte (por exemplo cxx-qt) ou um pequeno shim C++.
* **Ambiente**: variável de ambiente, flag do Chromium ou opção de build do Qt.

Os rótulos **[VALIDAR]** marcam lacunas que só podem ser confirmadas com o WhatsApp real (seção 6).

---

## 1. Contexto do Qt WebEngine 6.11

* Baseado no **Chromium 140** ([What's New in Qt 6.11][whatsnew]).
* Novidades da 6.11 que nos interessam:
  * `PersistentCookiesPolicy.OnlyPersistentCookies`: não grava cookies de sessão em disco.
  * `WebEngineSettings.trimAccessibilityIdentifiers`: usa o `id` do HTML como identificador de acessibilidade.
  * Suporte ao atributo HTML `inputmode`.
  * Código da Pepper Plugin API removido (o `pluginsEnabled` perde sentido).
* Novidades recentes (6.7 a 6.10) que também importam: `desktopMediaRequested` (6.7), `forceDarkMode` (6.7), `webEnginePermission` e `permissionRequested` (6.8, substituem a antiga API de "features"), `webEngineFrame` (6.8), `WebEngineProfilePrototype` (6.9), `backForwardCacheEnabled` (6.10), `QWebEngineExtensionManager` (6.10).

### Tipos do módulo `QtWebEngine` ([lista oficial][qmlmodule])

Tipos objeto (24): `AuthenticationDialogRequest`, `ColorDialogRequest`, `ContextMenuRequest`, `FileDialogRequest`, `JavaScriptDialogRequest`, `TooltipRequest`, `TouchSelectionMenuRequest`, `WebEngine`, `WebEngineAction`, `WebEngineClientCertificateOption`, `WebEngineClientCertificateSelection`, `WebEngineDownloadRequest`, `WebEngineHistory`, `WebEngineHistoryModel`, `WebEngineNavigationRequest`, `WebEngineNewWindowRequest`, `WebEngineNotification`, `WebEngineProfile`, `WebEngineProfilePrototype`, `WebEngineScriptCollection`, `WebEngineSettings`, `WebEngineView`, `WebEngineWebAuthUxRequest`.

Tipos valor (10): `findTextResult`, `fullScreenRequest`, `registerProtocolHandlerRequest`, `webEngineCertificateError`, `webEngineDesktopMediaRequest`, `webEngineFrame`, `webEngineLoadingInfo`, `webEnginePermission`, `webEngineScript`, `webEngineWebAuthPinRequest`.

Fora do módulo, mas usado junto: `WebChannel` (`import QtWebChannel`).

---

## 2. Mapa por necessidade do WhatsApp Web

Resumo rápido. O detalhe de cada API está na seção 3.

| Necessidade | APIs | Onde | Nota |
|---|---|---|---|
| Carregar e manter a sessão (QR code uma vez só) | `WebEngineProfilePrototype` com `storageName`, `persistentCookiesPolicy`, `persistentStoragePath`, `localStorageEnabled` | QML | P0 |
| Várias contas | Um `WebEngineProfile` por conta (cada um com `storageName` único) | QML | P0 |
| Notificações | `WebEngineView.permissionRequested` (tipo `Notifications`), `WebEngineProfile.presentNotification`, `WebEngineNotification.click/show/close` | QML (ícone só em C++) | P0 |
| Contador de não lidas | Não há API. `title` da página, ou userScript + `WebChannel` | QML | P0 |
| Downloads de mídia e documentos | `WebEngineProfile.downloadRequested/downloadFinished`, `WebEngineDownloadRequest` | QML | P0 |
| Enviar arquivos | `fileDialogRequested` / `FileDialogRequest`, arrastar e soltar | QML | P0 |
| Links externos no navegador do sistema | `newWindowRequested`, `navigationRequested`, `Qt.openUrlExternally` | QML | P0 |
| Microfone (áudio), câmera, chamadas | `permissionRequested` (`MediaAudioCapture`, `MediaVideoCapture`, `MediaAudioVideoCapture`) | QML | P0 / P1 |
| Compartilhar tela em chamadas | `desktopMediaRequested`, `DesktopVideoCapture`, `screenCaptureEnabled`, PipeWire no Wayland | QML + Ambiente | P1 |
| Colar imagens / copiar | `javascriptCanAccessClipboard`, `javascriptCanPaste`, permissão `ClipboardReadWrite` | QML | P1 |
| Menu de contexto próprio e ortografia | `contextMenuRequested`, `ContextMenuRequest`, `replaceMisspelledWord`, `spellCheckEnabled`, `spellCheckLanguages`, dicionários `.bdic` | QML + Ambiente | P1 |
| Zoom | `zoomFactor`, `zoomFactorChanged` | QML | P1 |
| Silenciar áudio | `audioMuted`, `recentlyAudible` | QML | P1 |
| Tema escuro | Tema do próprio WhatsApp; `forceDarkMode` como último recurso; `backgroundColor` | QML | P1 |
| Recuperar de crash do renderer | `renderProcessTerminated`, `renderProcessPid`, `reload()` | QML | P0 |
| Economia de memória em contas em segundo plano | `lifecycleState`, `recommendedState` | QML | P1 |
| Injetar CSS/JS próprios | `userScripts` (view e profile), `webEngineScript`, `runJavaScript` | QML | P1 |
| Ponte JS ↔ app | `WebEngineView.webChannel`, `webChannelWorld`, `WebChannel` | QML | P1 |
| Limpar cache / dados | `clearHttpCache()`, `clearHttpCacheCompleted` | QML | P2 |
| Cookies (ler/apagar) | `QWebEngineCookieStore` via `cookieStore()` | C++ | P2 |
| Bloquear/alterar requisições | `QWebEngineUrlRequestInterceptor` via `setUrlRequestInterceptor()` | C++ | P2 |
| User-Agent | `httpUserAgent`, `httpAcceptLanguage` | QML | P0 (se o WhatsApp barrar o UA padrão) |
| Tela cheia em vídeos | `fullscreenSupportEnabled`, `fullScreenRequested`, `fullScreenCancelled` | QML | P2 |
| Busca na página | `findText`, `findTextFinished` | QML | P2 |
| Depuração | `devToolsView`, `QTWEBENGINE_REMOTE_DEBUGGING`, `javaScriptConsoleMessage` | QML + Ambiente | P2 |

---

## 3. Inventário detalhado

### 3.1 `WebEngine` (singleton)

| Membro | Para que serve | Relevância |
|---|---|---|
| `defaultProfile` (RO) | Perfil padrão. **É off-the-record** (só memória), segundo a doc de `QQuickWebEngineProfile::defaultProfile()`. | **Não usar** para contas: perde a sessão ao fechar. |
| `settings` (RO) | Configurações padrão de todas as views. | P1: lugar único para os ajustes globais. |
| `script()` (6.2) | Cria um `webEngineScript` para pôr numa coleção de userScripts. | P1 |

### 3.2 Perfis: `WebEngineProfile` e `WebEngineProfilePrototype`

A partir da 6.9 a doc recomenda criar perfis com **`WebEngineProfilePrototype`** e chamar `instance()`. Os campos que definem o armazenamento são lidos uma vez, na criação, e não devem mudar depois.

**`WebEngineProfilePrototype` (6.9)**

| Propriedade | Para que serve | Uso no ZapZap |
|---|---|---|
| `storageName` | Nome do perfil. Sem ele o perfil é off-the-record. Deve ser único. | **P0.** Um por conta (ex.: `conta-<uuid>`). |
| `persistentStoragePath` | Onde ficam cookies, localStorage, IndexedDB e links visitados. `instance()` devolve **null** se outro perfil já usa o caminho. | **P0.** Duas contas nunca podem compartilhar. |
| `cachePath` | Cache HTTP e outros caches. | P1 |
| `httpCacheType` | `MemoryHttpCache`, `DiskHttpCache`, `NoCache`. | P1. Disco para abrir rápido. |
| `httpCacheMaximumSize` | Tamanho máximo; 0 = automático. | P2. Limite por conta. |
| `persistentCookiesPolicy` | `NoPersistentCookies`, `AllowPersistentCookies`, `OnlyPersistentCookies` (6.11), `ForcePersistentCookies`. | **P0.** [VALIDAR] qual mantém a sessão: provavelmente `AllowPersistentCookies` basta, já que o WhatsApp guarda as chaves em IndexedDB. |
| `persistentPermissionsPolicy` | `AskEveryTime`, `StoreInMemory`, `StoreOnDisk` (padrão). | P1. `StoreOnDisk` evita pedir notificação a cada início. |
| `additionalTrustedCertificateFiles` | CAs extras em PEM. | — (útil só em redes corporativas). |

**`WebEngineProfile` (propriedades em tempo de execução)**

| Membro | Para que serve | Relevância |
|---|---|---|
| `offTheRecord` | Perfil só em memória. | P2. Possível "modo convidado". |
| `httpUserAgent` | User-Agent enviado. | **P0** se o WhatsApp recusar o UA padrão (que contém `QtWebEngine/…`). [VALIDAR] |
| `httpAcceptLanguage` | Cabeçalho Accept-Language. | P1. Idioma do WhatsApp segue o do app. |
| `downloadPath` (1.9) | Pasta padrão dos downloads. | P0 |
| `spellCheckEnabled`, `spellCheckLanguages` (1.4) | Corretor ortográfico por perfil. | P1 |
| `isPushServiceEnabled` (6.5) | Push via Firebase Cloud Messaging; desligado por padrão. | P2. [VALIDAR] se o WhatsApp Web usa Web Push com a aba aberta. Provavelmente desnecessário. |
| `userScripts` (RO) | Scripts injetados em todas as views do perfil. | P1 |
| `clearHttpCache()` (1.3), `clearHttpCacheCompleted()` (6.7) | Limpa o cache HTTP. | P2. Botão "limpar cache". Não apaga a sessão. |
| `downloadRequested(download)` | Novo download. **Precisa de `accept()`**, senão é cancelado e o objeto é destruído logo após o sinal. | P0 |
| `downloadFinished(download)` | Download terminou (sucesso, cancelamento ou erro). | P0 |
| `presentNotification(notification)` (1.9) | Página pediu para mostrar uma notificação. | **P0** |
| `queryPermission(origin, type)`, `listAllPermissions()`, `listPermissionsForOrigin()`, `listPermissionsForPermissionType()` (6.8) | Consultar e mudar permissões já gravadas. | P1. Tela de configurações ("notificações: permitido"). |

**Só em C++ (`QQuickWebEngineProfile`)** ([doc][qquickprofile])

| Função | Para que serve | Relevância |
|---|---|---|
| `cookieStore()` → `QWebEngineCookieStore` | Ler, apagar e observar cookies. | P2. "Sair da conta" pode apagar a pasta do perfil em vez disso. |
| `setUrlRequestInterceptor()` | Interceptar/bloquear requisições, mudar cabeçalhos. | P2 |
| `installUrlSchemeHandler()` e afins | Esquemas próprios (ex.: `zapzap://`) para servir páginas internas. Exige `QWebEngineUrlScheme::registerScheme()` **antes** de inicializar. | P2 |
| `clientCertificateStore()` | Certificados de cliente em memória. | — |
| `clientHints()` (6.8) | Controla os Client Hints (`Sec-CH-UA…`). | P1 se o WhatsApp olhar Client Hints além do UA. [VALIDAR] |
| `extensionManager()` (6.10) | Extensões Chrome **Manifest V3** (não em perfis off-the-record). Os métodos são `Q_INVOKABLE`. | P2. Porta para plugins de usuário no futuro. |

### 3.3 `WebEngineView`

**Propriedades**

| Propriedade | Para que serve | Relevância |
|---|---|---|
| `url` | Página atual; atribuir carrega. | P0 (`https://web.whatsapp.com/`). |
| `profile` | Perfil da view. | **P0.** Define a conta. |
| `settings` (RO) | Configurações da view. | P0 |
| `title` (RO) | Título da página. | **P0.** O WhatsApp põe o número de não lidas no título, no formato `(3) WhatsApp`. [VALIDAR] formato atual. |
| `icon` (RO) | URL do favicon (`image://favicon/…`). O banco de ícones não existe em perfis off-the-record. | P1. O favicon do WhatsApp muda com mensagens novas. [VALIDAR] |
| `loading`, `loadProgress` (RO) | Estado do carregamento. | P1. Tela de carregamento. |
| `zoomFactor` (0,25 a 5,0) | Zoom da página. `zoomFactorChanged` (6.8). | P1. [VALIDAR] se o Chromium guarda zoom por host e sobrepõe o valor. |
| `audioMuted` (1.3) | Silencia a página. | P1. "Silenciar conta". |
| `recentlyAudible` (RO, 1.3) | A página tocou áudio há pouco. | P2. Ícone de som na aba da conta. |
| `backgroundColor` (1.2) | Cor atrás do documento (branco por padrão). | P1. Evita o clarão branco no tema escuro. |
| `lifecycleState`, `recommendedState` (1.10) | `Active`, `Frozen`, `Discarded`. Só views invisíveis e ociosas mudam de estado. | P1. Congelar contas em segundo plano economiza memória, **mas pode atrasar notificações**. [VALIDAR] |
| `renderProcessPid` (1.11) | PID do renderer. | P2. Diagnóstico. |
| `isFullScreen` (RO) | Estado de tela cheia. | P2 |
| `userScripts` (RO) | Scripts só desta view. | P1 |
| `webChannel`, `webChannelWorld` (1.3) | Ponte JS ↔ QML, exposta como `qt.webChannelTransport`; world 0 a 256. | P1. Usar um world isolado para não expor nada ao script do WhatsApp. |
| `devToolsView`, `inspectedView` (1.7), `devToolsId` (6.6) | DevTools embutido. | P2 |
| `history` (RO) | Histórico. | — (app de página única). |
| `mainFrame` (6.8) | Frame principal (`webEngineFrame`). | P2 |
| `canGoBack`, `canGoForward`, `contentsSize`, `scrollPosition` | Navegação e geometria. | — |
| `activeFocusOnPress` | Foco ao clicar. | P2 |
| `touchHandleDelegate` (6.4) | Alças de seleção por toque. | — |

**Sinais**

| Sinal | Para que serve | Relevância |
|---|---|---|
| `permissionRequested(permission)` (6.8) | Site pede notificação, mic, câmera, tela, clipboard, fontes, localização. | **P0** |
| `newWindowRequested(request)` (2.0) | `target=_blank` ou `window.open`. | **P0.** Links externos vão para o navegador do sistema. |
| `navigationRequested(request)` | Antes de cada navegação; permite aceitar ou rejeitar. | **P0.** Manter a view presa a `web.whatsapp.com`. |
| `fileDialogRequested(request)` (1.4) | `<input type=file>`. | **P0** (padrão do Qt já funciona; customizar para usar o portal do sistema). |
| `renderProcessTerminated(status, exitCode)` (1.2) | Renderer morreu: `NormalTerminationStatus`, `AbnormalTerminationStatus`, `CrashedTerminationStatus`, `KilledTerminationStatus`. | **P0.** Recarregar com intervalo crescente entre tentativas. |
| `loadingChanged(loadingInfo)` | Início, fim, falha (com `errorDomain`, `errorCode`, `errorString`). | **P0.** Tela de "sem conexão". |
| `contextMenuRequested(request)` (1.4) | Clique direito. | P1 |
| `desktopMediaRequested(request)` (6.7) | Escolha de tela/janela para captura. | P1 (chamadas). |
| `windowCloseRequested()` (1.2) | Página chamou `window.close()`. | P2 |
| `javaScriptDialogRequested(request)` (1.4) | `alert`, `confirm`, `prompt`, `beforeunload`. | P2. Padrão do Qt resolve. |
| `javaScriptConsoleMessage(level, message, line, source)` | Console da página. | P2. Log de depuração. |
| `linkHovered(url)` | Mouse sobre link. | P2. Barra de status com o destino. |
| `fullScreenRequested(request)` (1.1) | Vídeo pede tela cheia. | P2 |
| `certificateError(error)` (1.1) | Erro de TLS. | P2. Sempre rejeitar. |
| `authenticationDialogRequested(request)` (1.4) | Autenticação HTTP/proxy. | P2. Usuários atrás de proxy. |
| `registerProtocolHandlerRequested(request)` (1.7) | `navigator.registerProtocolHandler`. | P2. [VALIDAR] se o WhatsApp registra o esquema `whatsapp:`. |
| `webAuthUxRequested(request)` (6.7) | Fluxo WebAuthn (chave de segurança, PIN). | P2. [VALIDAR] se o WhatsApp Web usa passkey no login. |
| `printRequested()` (1.8), `printRequestedByFrame(frame)` (6.8), `pdfPrintingFinished` (1.5) | Impressão. | — |
| `findTextFinished(result)` (1.10) | Resultado da busca. | P2 |
| `tooltipRequested(request)` (1.10) | Tooltip. | — (padrão serve). |
| `colorDialogRequested`, `selectClientCertificate`, `touchSelectionMenuRequested`, `geometryChangeRequested` | Diversos. | — |
| `audioMutedChanged`, `recentlyAudibleChanged`, `renderProcessPidChanged`, `zoomFactorChanged`, `backgroundColorChanged`, `activeFocusOnPressChanged` | Notificação de mudança. | Conforme a propriedade. |

**Métodos**

| Método | Para que serve | Relevância |
|---|---|---|
| `reload()`, `reloadAndBypassCache()` (1.1), `stop()` | Recarregar. | P0 |
| `runJavaScript(script, [worldId], [callback])` | Executa JS (world 0 a 256). | P1 |
| `triggerWebAction(action)` (1.2), `action(action)` | Executa ações (`Copy`, `Paste`, `Undo`, `SelectAll`, `CopyImageToClipboard`, `DownloadImageToDisk`, `InspectElement`…). | P1. Base do menu de contexto próprio. |
| `replaceMisspelledWord(text)` (1.3) | Troca a palavra errada sob o menu de contexto. | P1 |
| `findText(text, [flags], [callback])` | Busca na página. | P2 |
| `fullScreenCancelled()` | Avisa que o sistema saiu da tela cheia. | P2 |
| `acceptAsNewWindow(request)` (2.0) | Abre o pedido nesta view. | P2 (para pop-ups internos, se houver). |
| `loadHtml(html, baseUrl)` | Carrega HTML direto. | P2. Telas internas de erro. |
| `save(path, format)` (6.6), `printToPdf(...)` (1.3) | Salvar/imprimir a página. | — |
| `findFrameByName(name)` (6.8) | Frame por nome. | — |
| `goBack()`, `goForward()`, `goBackOrForward()` | Histórico. | — |

### 3.4 `WebEngineSettings`

Valores e versões conforme a [doc oficial][settings]. Proposta de valor para o ZapZap na última coluna.

| Propriedade | Padrão | Para que serve | ZapZap |
|---|---|---|---|
| `javascriptEnabled` | on | JavaScript. | on (P0) |
| `localStorageEnabled` | on | localStorage. | on (P0) |
| `javascriptCanAccessClipboard` | off | Escrita no clipboard via JS. | **on** (copiar mensagens/imagens). [VALIDAR] |
| `javascriptCanPaste` (1.7) | off | Leitura do clipboard via JS. Exige o anterior. | **on** se colar imagens precisar. [VALIDAR] |
| `javascriptCanOpenWindows` | on | Pop-ups sem gesto do usuário. | on (tratados em `newWindowRequested`). |
| `allowWindowActivationFromJavaScript` (1.6) | off | `window.focus()`. | on, para o clique na notificação trazer a janela. [VALIDAR] |
| `playbackRequiresUserGesture` (1.7) | política do Chromium | Autoplay. | **off**, senão o som de mensagem/toque pode não tocar. [VALIDAR] |
| `screenCaptureEnabled` (1.3) | off | Informa ao engine que captura de tela é suportada. | **on** (chamadas). |
| `fullscreenSupportEnabled` (1.2) | off | Tela cheia. | on |
| `webRTCPublicInterfacesOnly` (1.7) | off | Restringe WebRTC a IPs públicos. | off (pode quebrar chamadas na rede local). |
| `forceDarkMode` (6.7) | off | Escurece tudo à força. | off por padrão; o WhatsApp tem tema escuro próprio. |
| `pdfViewerEnabled` (1.9) | on | Abre PDF no visualizador interno. | [VALIDAR] PDF enviado no chat deve baixar ou abrir? Provavelmente off. |
| `errorPageEnabled` | on | Página de erro do Chromium. | off, para mostrar uma tela própria. |
| `focusOnNavigationEnabled` (1.4) | off | Foco ao navegar. | on (campo de mensagem com foco ao abrir). |
| `navigateOnDropEnabled` (6.4) | on | Soltar URL navega. | **off**, senão soltar um link tira o usuário do WhatsApp. |
| `autoLoadImages`, `autoLoadIconsForPage` (1.3) | on | Imagens e favicons. | on |
| `webGLEnabled`, `accelerated2dCanvasEnabled` (1.3) | se disponível | GPU. | on |
| `dnsPrefetchEnabled` (1.8) | off | Pré-busca DNS. | P2 |
| `backForwardCacheEnabled` (6.10) | off | Cache de voltar/avançar. | off |
| `spatialNavigationEnabled`, `linksIncludedInFocusChain` | off / on | Navegação por teclado. | Acessibilidade. |
| `showScrollBars` (1.6), `scrollAnimatorEnabled` (6.8) | on / off | Rolagem. | P2 |
| `imageAnimationPolicy` (6.8) | `Allow` | `Allow`, `AnimateOnce`, `Disallow`. | P2. Opção de acessibilidade. |
| `unknownUrlSchemePolicy` (1.7) | `AllowUnknownUrlSchemesFromUserInteraction` | Esquemas desconhecidos (`mailto:`, `tel:`). | Manter; tratar em `navigationRequested`. |
| `readingFromCanvasEnabled` (6.6) | on | Leitura de canvas. | **on** (o QR code usa canvas). [VALIDAR] |
| `touchEventsApiEnabled` (6.9) | se houver touch | API de toque. | P2 |
| `trimAccessibilityIdentifiers` (6.11) | off | `id` HTML como ID de acessibilidade. | P2 |
| `localContentCanAccessFileUrls` / `RemoteUrls` | on / off | Conteúdo local. | — |
| `allowRunningInsecureContent` (1.4), `allowGeolocationOnInsecureOrigins` (1.5) | off | Segurança. | off |
| `hyperlinkAuditingEnabled`, `pluginsEnabled`, `touchIconsEnabled`, `defaultTextEncoding`, `printElementBackgrounds`, `printHeaderAndFooter`, `preferCSSMarginsForPrinting` | — | Diversos. | — |

### 3.5 Permissões: `webEnginePermission` (6.8)

Fluxo: `WebEngineView.permissionRequested(permission)` → app mostra um aviso (ou decide sozinho) → `permission.grant()` ou `permission.deny()`. `reset()` apaga a decisão gravada. ([doc][permission])

| `permissionType` | Persistente? | Uso no WhatsApp Web | Proposta |
|---|---|---|---|
| `Notifications` | Sim | Notificações de mensagens e chamadas. | **P0.** Conceder para `https://web.whatsapp.com`. |
| `MediaAudioCapture` | Não | Mensagens de voz, chamadas de voz. | **P0.** Pedir ao usuário (ou conceder sempre, opção nas configurações). |
| `MediaVideoCapture` | Não | Chamadas de vídeo, foto pela câmera. | P1 |
| `MediaAudioVideoCapture` | Não | Chamadas de vídeo. | P1 |
| `DesktopVideoCapture` | Não | Compartilhar tela. | P1 |
| `DesktopAudioVideoCapture` | Não | Compartilhar tela com áudio. | P1 |
| `ClipboardReadWrite` | Sim | Colar imagens via API assíncrona do clipboard. | P1. [VALIDAR] |
| `Geolocation` | Sim | Enviar localização (no Web é raro). | P2. Negar por padrão. |
| `LocalFontsAccess` | Sim | — | Negar. |

Pontos importantes da doc:
* Permissões persistentes ficam no perfil; com `StoreOnDisk` não voltam a ser pedidas.
* Permissões **não persistentes** (mídia e tela) valem até a view navegar para outra URL ou ser destruída. Como o WhatsApp Web é uma página única, na prática duram a sessão, mas voltam a ser pedidas a cada recarga (incluindo a recarga após crash).
* `isValid` fica falso se a view navegou ou o perfil foi destruído: não guardar o objeto por muito tempo.
* A origem é só esquema + host + porta. Conceder por origem, nunca de forma genérica.

### 3.6 Notificações: `WebEngineNotification`

| Membro | Para que serve |
|---|---|
| `title`, `message`, `origin`, `tag`, `language`, `direction` (RO) | Conteúdo. Notificação nova com mesmo `tag` + `origin` substitui a anterior. |
| `click()` | Dispara o evento `click` em JS. Chamar quando o usuário clica na notificação do sistema: o WhatsApp abre a conversa. |
| `show()` | Dispara `show` em JS. Chamar quando a notificação aparece. |
| `close()` | Dispara `close` em JS. Chamar quando o sistema/usuário fecha. |
| `closed()` (sinal) | A página não precisa mais da notificação: remover do sistema. |

**Limitação:** o tipo QML não expõe o ícone (foto do contato). Ele existe só em C++, em `QWebEngineNotification::icon()` → `QImage` ([doc][notification]). Para mostrar a foto do remetente é preciso pegar o objeto C++ entregue em `presentNotification` na camada Rust/C++.

A entrega ao sistema (D-Bus `org.freedesktop.Notifications` ou portal no Linux, centro de notificações no macOS/Windows) fica **fora** do WebEngine.

### 3.7 Downloads: `WebEngineDownloadRequest`

| Membro | Para que serve |
|---|---|
| `downloadDirectory`, `downloadFileName` | Destino. Só podem ser alterados **antes** de `accept()`. |
| `suggestedFileName`, `mimeType`, `url`, `totalBytes` (-1 = desconhecido), `receivedBytes` | Informação para a UI. |
| `state` | `DownloadRequested`, `DownloadInProgress`, `DownloadCompleted`, `DownloadCancelled`, `DownloadInterrupted`. |
| `interruptReason`, `interruptReasonString` | Motivo da falha (`FileNoSpace`, `NetworkFailed`, `UserCanceled`…). |
| `isFinished`, `isPaused`, `isSavePageDownload`, `id`, `view` | Estado e origem. |
| `accept()`, `cancel()`, `pause()`, `resume()` | Controle. |

Uso: no `downloadRequested` do perfil, definir pasta (ou perguntar), `accept()`, mostrar progresso, e ao terminar oferecer "abrir arquivo / abrir pasta". [VALIDAR] o WhatsApp baixa mídia por `blob:` URLs; confirmar que `suggestedFileName` vem com nome e extensão corretos.

### 3.8 Seletor de arquivos: `FileDialogRequest`

* `mode`: `FileModeOpen`, `FileModeOpenMultiple`, `FileModeUploadFolder`, `FileModeSave`.
* `acceptedMimeTypes`, `defaultFileName` (RO).
* Para usar um diálogo próprio: `accepted = true`, depois `dialogAccept(files)` ou `dialogReject()`.
* Se não tratar, o Qt mostra o diálogo padrão. No Linux, um diálogo próprio via `FileDialog` do Qt Quick Dialogs pode usar o portal XDG (bom para Flatpak/Snap). [VALIDAR]
* Arrastar arquivos para a janela é suportado pelo engine ([features][features]).

### 3.9 Navegação e pop-ups

**`WebEngineNavigationRequest`**: `url`, `isMainFrame`, `navigationType` (`LinkClickedNavigation`, `TypedNavigation`, `FormSubmittedNavigation`, `BackForwardNavigation`, `ReloadNavigation`, `RedirectNavigation`, `OtherNavigation`), `hasFormData` (6.8), `accept()`, `reject()`.

**`WebEngineNewWindowRequest`**: `requestedUrl`, `destination` (`InNewWindow`, `InNewTab`, `InNewDialog`, `InNewBackgroundTab`), `userInitiated`, `requestedGeometry`, `openIn(view)`.

Regra proposta:
1. Em `navigationRequested`, aceitar só navegações do frame principal para `web.whatsapp.com` (e domínios do próprio WhatsApp necessários para login). Rejeitar o resto e abrir com `Qt.openUrlExternally`.
2. Em `newWindowRequested`, não chamar `openIn`: abrir `requestedUrl` no navegador do sistema.
3. Esquemas `mailto:`, `tel:` etc. também vão para o sistema.

[VALIDAR] a lista exata de domínios que o WhatsApp Web navega no frame principal (login, `whatsapp.com`, `wa.me`, `faq.whatsapp.com`) e se algum fluxo precisa de pop-up interno.

### 3.10 Menu de contexto e ortografia

**`ContextMenuRequest`**: `accepted` (true = menu próprio), `position`, `selectedText`, `linkUrl`, `linkText`, `mediaUrl`, `mediaType` (`MediaTypeNone`, `Image`, `Video`, `Audio`, `Canvas`, `File`, `Plugin`), `mediaFlags`, `editFlags` (`CanUndo`, `CanRedo`, `CanCut`, `CanCopy`, `CanPaste`, `CanDelete`, `CanSelectAll`, `CanTranslate`, `CanEditRichly`), `isContentEditable`, `misspelledWord`, `spellCheckerSuggestions`.

Menu proposto: sugestões de ortografia (→ `replaceMisspelledWord`), escolha de idioma, Recortar/Copiar/Colar (→ `triggerWebAction`), copiar link/imagem, abrir link no navegador. "Inspecionar" só em modo de desenvolvimento.

**Corretor ortográfico** ([features][features]):
* `WebEngineProfile.spellCheckEnabled` e `spellCheckLanguages` (ex.: `["pt_BR", "en_US"]`).
* Dicionários precisam estar em `.bdic`. Converter Hunspell (`.dic` + `.aff`) com `qwebengine_convert_dict`, ou `qt_add_webengine_dictionary` no CMake.
* Busca: `QTWEBENGINE_DICTIONARIES_PATH` → `qtwebengine_dictionaries/` ao lado do executável → `QT_INSTALL_PREFIX`.
* Pode não existir se o Qt foi compilado com `-no-webengine-spellchecker`. [VALIDAR] nos Qt das distros e do Flatpak.

### 3.11 Scripts do usuário e ponte com o app

**`webEngineScript`**: `name`, `sourceCode`, `sourceUrl` (só arquivos locais), `injectionPoint` (`DocumentCreation`, `DocumentReady`, `Deferred` — padrão), `worldId` (`MainWorld`, `ApplicationWorld`, `UserWorld`), `runsOnSubFrames`. Aceita metadados Greasemonkey `@include`, `@exclude`, `@match`, `@name`, `@run-at`.

**`WebEngineScriptCollection`** (6.2): `collection`, `insert()`, `remove()`, `find()`, `contains()`, `clear()`. Existe na view e no perfil.

**`WebChannel`** (`QtWebChannel`): `registerObject(id, obj)`, `registeredObjects`, `WebChannel.id`, `blockUpdates`, `propertyUpdateInterval`. Ligado à view por `WebEngineView.webChannel`; o lado JS usa `qwebchannel.js` e `qt.webChannelTransport`. Objetos devem ser registrados **antes** do cliente JS inicializar.

Usos no ZapZap:
* CSS próprio (ajustes de layout, temas extras) em `DocumentReady`, em world isolado.
* Contador de não lidas mais confiável que o título: script observa o DOM e avisa o app pelo WebChannel. [VALIDAR] seletores; mudam com frequência, então manter o título como plano A.
* `webChannelWorld` isolado (ex.: `ApplicationWorld`) para o script do WhatsApp não ver o objeto `qt`.

### 3.12 Chamadas e compartilhamento de tela

O WhatsApp Web passou a ter chamadas de voz e vídeo no navegador, com compartilhamento de tela, em lançamento gradual em 2026 ([gHacks][ghacks-calls], [blog do WhatsApp][wa-calls]).

Peças do WebEngine:
* Permissões `MediaAudioCapture`, `MediaVideoCapture`, `MediaAudioVideoCapture`, `DesktopVideoCapture`, `DesktopAudioVideoCapture`.
* `screenCaptureEnabled = true`.
* `desktopMediaRequested(request)` (6.7): `screensModel`, `windowsModel` (nome no `DisplayRole`), `selectScreen(index)`, `selectWindow(index)`, `cancel()`. O app precisa montar o seletor.
* No **Wayland**, a captura depende do PipeWire. Historicamente era preciso `QTWEBENGINE_CHROMIUM_FLAGS="--enable-features=WebRTCPipeWireCapturer"` ([KDE bug 450840][kde-pipewire]). A doc do Qt 6.11 não fala disso. [VALIDAR] no Chromium 140.

### 3.13 Ciclo de vida, crash e memória

* `renderProcessTerminated`: recarregar automaticamente com intervalo crescente (evita laço de crash) e mostrar aviso se repetir.
* `lifecycleState` / `recommendedState`: `Frozen` para JavaScript e eventos; `Discarded` derruba o renderer e recarrega ao voltar. A doc recomenda seguir `recommendedState` para não interromper áudio. Para um mensageiro, congelar uma conta = deixar de receber notificações dela. Proposta: nunca congelar a conta ativa; congelar outras só se o usuário escolher "economizar memória". [VALIDAR]
* `renderProcessPid`: mostrar uso de memória por conta (P2).

### 3.14 Aparência

* **Tema escuro:** o WhatsApp tem tema próprio, com opção de seguir o sistema. Isso depende de `prefers-color-scheme` chegar ao Chromium. [VALIDAR] se o WebEngine 6.11 repassa o esquema de cores do Qt (`QStyleHints::colorScheme`) para `prefers-color-scheme`. Plano B: userScript que força o tema do WhatsApp. `forceDarkMode` é o último recurso (escurece imagens e pode ficar feio).
* `backgroundColor`: igual ao fundo do tema para não piscar branco ao carregar.
* `zoomFactor`: por conta, salvo nas configurações do app.

### 3.15 Outras APIs (baixa relevância)

| API | Comentário |
|---|---|
| `fullScreenRequest` (`accept()`, `reject()`, `toggleOn`, `origin`) | Vídeos em tela cheia. |
| `findTextResult` (`numberOfMatches`, `activeMatch`) | Busca na página; o WhatsApp tem busca própria. |
| `webEngineCertificateError` | Rejeitar sempre. |
| `AuthenticationDialogRequest` | Proxy com senha. Padrão do Qt serve. |
| `JavaScriptDialogRequest` (`DialogTypeAlert`, `Confirm`, `Prompt`, `BeforeUnload`) | Padrão do Qt serve; o estilo pode ser forçado com `QTWEBENGINE_DIALOG_SET`. |
| `WebEngineWebAuthUxRequest`, `webEngineWebAuthPinRequest` (6.7) | Passkeys. [VALIDAR] |
| `registerProtocolHandlerRequest` | Ver 3.3. |
| `WebEngineHistory`, `WebEngineHistoryModel` | Sem uso. |
| `ColorDialogRequest`, `TooltipRequest`, `TouchSelectionMenuRequest` | Padrão serve. |
| `WebEngineClientCertificateOption` / `Selection` | Sem uso. |
| `webEngineFrame` (6.8; `children` 6.10) | `runJavaScript`/`printToPdf` por frame. Sem uso previsto. |
| `WebEngineAction` | Ação ligável a botões (`text`, `iconName`, `enabled`, `trigger()`). Útil no menu de contexto. |

---

## 4. Ambiente, inicialização e empacotamento

| Item | Detalhe | Relevância |
|---|---|---|
| `QtWebEngineQuick::initialize()` | Precisa ser chamado antes de criar o `QGuiApplication`. Na reescrita em Rust, entra no `main` pela ponte C++. | **P0** |
| `QWebEngineUrlScheme::registerScheme()` | Esquemas próprios precisam ser registrados antes da inicialização. | P2 |
| `QTWEBENGINE_CHROMIUM_FLAGS` | Flags do Chromium (definir antes de inicializar). | P1 |
| `QTWEBENGINE_REMOTE_DEBUGGING`, `--remote-debugging-port`, `--webEngineArgs` | DevTools remoto. | P2 |
| `QTWEBENGINE_DISABLE_SANDBOX` / `--no-sandbox` | Desliga o sandbox (risco de segurança). Às vezes necessário em Snap/Flatpak/AppImage. | P1 (empacotamento) |
| `QTWEBENGINE_DICTIONARIES_PATH` | Pasta dos `.bdic`. | P1 |
| `QT_LOGGING_RULES=qt.webenginecontext.debug=true` | Diagnóstico de GPU. | P2 |
| `--disable-gpu` / `QT_QUICK_BACKEND=software` | Contorna problemas de GPU. Com NVIDIA no Linux, o Chromium é forçado a Vulkan. | P2 |
| `QTWEBENGINE_ENABLE_LINUX_ACCESSIBILITY=0` | Desliga acessibilidade se pesar. | P2 |
| Sandbox no Linux | Exige namespaces de usuário (kernel ≥ 3.8) e seccomp-bpf. No Debian/Ubuntu pode precisar de `unprivileged_userns_clone=1`. | P1 |
| **Codecs proprietários** | MP4/H.264/MP3 só com Qt compilado com `-webengine-proprietary-codecs`. | **P0.** [VALIDAR] ver 6. |
| Widevine | Não vem com o Qt. | — |

---

## 5. Limitações conhecidas

1. **Ícone da notificação só em C++.** O QML não expõe `icon()`.
2. **Sem API de "badge"/não lidas.** Depende do título, favicon ou scraping do DOM.
3. **Cookies, interceptação de requisições e esquemas próprios só em C++.** Exigem ponte no Rust.
4. **`defaultProfile` é off-the-record.** Contas precisam de perfis nomeados.
5. **`persistentStoragePath` não pode ser compartilhado** entre perfis vivos (`instance()` devolve null). Duas janelas da mesma conta exigem a mesma instância de perfil.
6. **Permissões de mídia não persistem.** São pedidas de novo a cada recarga.
7. **Codecs dependem do build do Qt.** Qt das distros e do Flatpak variam.
8. **Corretor depende de `.bdic`** e pode estar desligado no build.
9. **Compartilhar tela no Wayland** depende de PipeWire e talvez de flag.
10. **Congelar views** derruba a entrega de notificações daquela conta.
11. **`sourceUrl` de userScripts** só aceita arquivos locais.
12. **Extensões** só Manifest V3 e não em perfis off-the-record.
13. **Diálogos padrão** do Qt Quick seguem o estilo do Quick Controls, não o nativo.

---

## 6. Lacunas a validar com o WhatsApp real

Proposta: um protótipo QML mínimo (uma `WebEngineView` com perfil nomeado) para responder a esta lista antes de desenhar a arquitetura.

| # | Pergunta | Como testar |
|---|---|---|
| 1 | O WhatsApp aceita o User-Agent padrão do QtWebEngine 6.11 (Chrome 140 + token `QtWebEngine`)? Olha Client Hints? | Abrir sem mudar UA; depois com UA do Chrome puro. Ver se aparece "navegador não suportado". |
| 2 | A sessão sobrevive a reiniciar o app com `AllowPersistentCookies`? E com `OnlyPersistentCookies`? | Logar, fechar, abrir. |
| 3 | Formato do título com não lidas (`(N) WhatsApp`?) e mudança do favicon. | Receber mensagens com a janela em segundo plano. |
| 4 | Notificações: chegam com a janela minimizada? `tag` agrupa por conversa? Ícone vem preenchido? `click()` abre a conversa certa? | Mensagens de dois contatos. |
| 5 | Notificações com a view `Frozen`/`Discarded`. | Forçar `lifecycleState` numa conta oculta. |
| 6 | Vídeos, GIFs (servidos como MP4) e áudios tocam com o Qt da distro e com o Qt oficial? | Enviar MP4 H.264, GIF, nota de voz. |
| 7 | Downloads via `blob:`: nome e extensão corretos? PDF abre ou baixa? | Baixar foto, vídeo, PDF, documento. |
| 8 | Colar imagem do clipboard precisa de `javascriptCanPaste` ou da permissão `ClipboardReadWrite`? | Ctrl+V de uma captura de tela. |
| 9 | Copiar imagem pelo menu do WhatsApp precisa de `javascriptCanAccessClipboard`? | Copiar imagem de uma conversa. |
| 10 | Mensagem de voz: o pedido é `MediaAudioCapture`? Funciona no Flatpak/Snap? | Gravar uma nota de voz. |
| 11 | Chamadas de voz/vídeo estão disponíveis para o UA do WebEngine? Qual permissão é pedida? | Ligar para outro número. |
| 12 | Compartilhar tela: `desktopMediaRequested` dispara? Funciona no Wayland sem flag? Com `WebRTCPipeWireCapturer`? | Compartilhar tela durante chamada no X11 e no Wayland. |
| 13 | Som de mensagem e toque de chamada tocam sem gesto do usuário com `playbackRequiresUserGesture = false`? | Receber mensagem logo após abrir o app. |
| 14 | `prefers-color-scheme` segue o tema do sistema? | Trocar tema do sistema com o WhatsApp em "padrão do sistema". |
| 15 | Domínios navegados no frame principal (login, links de ajuda, `wa.me`). Algum fluxo precisa de pop-up? | Registrar `navigationRequested` e `newWindowRequested` durante uso normal. |
| 16 | O WhatsApp chama `registerProtocolHandler` ou usa WebAuthn/passkey? | Registrar os sinais. |
| 17 | O zoom é sobrescrito pelo zoom por host do Chromium? | Mudar `zoomFactor`, recarregar. |
| 18 | O QR code exige `readingFromCanvasEnabled`? | Desligar e tentar logar. |
| 19 | Corretor com `pt_BR` + `en_US`: sugestões chegam no `ContextMenuRequest`? | Digitar palavra errada. |
| 20 | Consumo de memória por conta e efeito de `Discarded`. | Três contas abertas, medir por `renderProcessPid`. |
| 21 | Push (`isPushServiceEnabled`) é usado ou necessário? | Ver se o service worker do WhatsApp pede push. |
| 22 | Arrastar e soltar arquivo do gerenciador de arquivos envia para a conversa? | Arrastar foto para o chat. |

---

## 7. Fontes

* [Qt WebEngine QML Types (6.11)][qmlmodule]
* [WebEngineView][view] · [WebEngineProfile][profile] · [WebEngineProfilePrototype][prototype] · [WebEngineSettings][settings] · [WebEngine][webengine]
* [webEnginePermission][permission] · [WebEngineNotification][qmlnotification] · [QWebEngineNotification][notification]
* [WebEngineDownloadRequest][download] · [FileDialogRequest][filedialog] · [ContextMenuRequest][contextmenu]
* [WebEngineNavigationRequest][navreq] · [WebEngineNewWindowRequest][newwin] · [webEngineScript][script] · [WebEngineScriptCollection][scriptcol]
* [webEngineDesktopMediaRequest][desktopmedia] · [webEngineFrame][frame] · [webEngineLoadingInfo][loadinginfo] · [JavaScriptDialogRequest][jsdialog]
* [QQuickWebEngineProfile (C++)][qquickprofile] · [QWebEngineExtensionManager][extensions] · [WebChannel QML][webchannel]
* [Qt WebEngine Features][features] · [Platform Notes][platform] · [Debugging][debugging] · [What's New in Qt 6.11][whatsnew]
* WhatsApp Web com chamadas: [gHacks (fev/2026)][ghacks-calls], [blog do WhatsApp][wa-calls]
* PipeWire no Wayland: [KDE bug 450840][kde-pipewire]

[qmlmodule]: https://doc.qt.io/qt-6.11/qtwebengine-qmlmodule.html
[whatsnew]: https://doc.qt.io/qt-6.11/whatsnew611.html
[view]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webengineview.html
[profile]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webengineprofile.html
[prototype]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webengineprofileprototype.html
[settings]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webenginesettings.html
[webengine]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webengine.html
[permission]: https://doc.qt.io/qt-6.11/qml-webenginepermission.html
[qmlnotification]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webenginenotification.html
[notification]: https://doc.qt.io/qt-6.11/qwebenginenotification.html
[download]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webenginedownloadrequest.html
[filedialog]: https://doc.qt.io/qt-6.11/qml-qtwebengine-filedialogrequest.html
[contextmenu]: https://doc.qt.io/qt-6.11/qml-qtwebengine-contextmenurequest.html
[navreq]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webenginenavigationrequest.html
[newwin]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webenginenewwindowrequest.html
[script]: https://doc.qt.io/qt-6.11/qml-webenginescript.html
[scriptcol]: https://doc.qt.io/qt-6.11/qml-qtwebengine-webenginescriptcollection.html
[desktopmedia]: https://doc.qt.io/qt-6.11/qml-webenginedesktopmediarequest.html
[frame]: https://doc.qt.io/qt-6.11/qml-webengineframe.html
[loadinginfo]: https://doc.qt.io/qt-6.11/qml-webengineloadinginfo.html
[jsdialog]: https://doc.qt.io/qt-6.11/qml-qtwebengine-javascriptdialogrequest.html
[qquickprofile]: https://doc.qt.io/qt-6.11/qquickwebengineprofile.html
[extensions]: https://doc.qt.io/qt-6.11/qwebengineextensionmanager.html
[webchannel]: https://doc.qt.io/qt-6.11/qml-qtwebchannel-webchannel.html
[features]: https://doc.qt.io/qt-6.11/qtwebengine-features.html
[platform]: https://doc.qt.io/qt-6.11/qtwebengine-platform-notes.html
[debugging]: https://doc.qt.io/qt-6.11/qtwebengine-debugging.html
[ghacks-calls]: https://www.ghacks.net/2026/02/11/whatsapp-web-finally-gets-built-in-voice-and-video-calling/
[wa-calls]: https://blog.whatsapp.com/introducing-web-calling-on-whatsapp-plus-more-new-updates
[kde-pipewire]: https://bugs.kde.org/show_bug.cgi?id=450840
