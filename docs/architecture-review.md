# Revisão da arquitetura do ZapZap (main, PyQt6)

Data: 19/12/2026 · Base: `main` em `b25f67b` · Só análise, nenhum código alterado.

> **Estado em 20/12/2026:** etapas 1 a 5 do [plano](#9-plano-incremental)
> concluídas na `main` (`cbbdf0e`..`33ba527`). O texto abaixo descreve a base
> analisada; nomes como `AddonsManager` e `ExtensionRuntimeManager` já não
> existem. Diferença do plano: a etapa 5 virou o módulo
> `features/notifications/account_activation.py` (ponto único do clique), sem
> `NotificationEvent`. O `print()` de `app/startup_options.py` ficou de
> propósito (saída de linha de comando). Ainda sem uso:
> `CustomizationsManager.get_extensions_dir()`. Próxima: etapa 6.
> Também em 20/12: A2 e A4 da [seção 6](#6-contexto-para-ia) feitos, com a
> documentação dividida em `docs/areas/` e `docs/whatsapp-boundary.md`.

Objetivos: (1) desempenho, (2) menos código, (3) menos contexto para IA,
(4) fronteira clara com o WhatsApp Web, testável com um WhatsApp fake.

---

## 1. Resumo executivo

O ZapZap já tem boa disciplina (registro de contas por `user.id`, fábrica de
`WebView` injetável, `StubWebView` no benchmark de memória, testes de JS com
`setHtml`). O problema principal não é desempenho bruto, e sim **onde mora o
conhecimento sobre o WhatsApp Web**: ele está espalhado por `web_view.py`
(1.316 linhas), `page_controller.py`, 6 arquivos `.js`, ~300 linhas de JS
dentro de strings Python e 4 backends de notificação que chamam a janela
global. Isso custa contexto para IA e impede um teste ponta a ponta sem o
WhatsApp real.

As 5 ações com melhor custo/benefício, em ordem:

1. **Remover código morto confirmado** (`AddonsManager`, `ExtensionRuntimeManager`
   e os 65 achados de `tests/check_unused_code.py`). Custo baixo, risco baixo.
2. **Um só filtro de eventos de aplicação para todas as contas**, em vez de um
   por `WebView`, e instalar o filtro do popover de atualização só enquanto
   ele está visível. Custo baixo, ganho pequeno mas constante.
3. **Carregar as contas em sequência na inicialização**: a conta selecionada
   primeiro, as demais escalonadas. Não é suspensão: todas continuam vivas e
   recebendo notificações, só não disputam CPU/rede no mesmo segundo.
4. **Extrair `WhatsAppSession`**: um objeto por conta que concentra scripts,
   ponte `QWebChannel`, chamadas `runJavaScript` e sinais vindos da página.
   `WebView` vira só a view. É a base para o WhatsApp fake.
5. **Enxugar o contexto obrigatório para agentes**: hoje o `AGENTS.md` manda
   ler ~210 KB (~50 mil tokens) antes de qualquer mudança.

---

## 2. Medições

### 2.1 Tamanho

| Área | Linhas Python | Arquivos |
|---|---:|---:|
| `zapzap/` total | ~38.000 (1,4 MB) | ~245 |
| `features/settings` | 7.501 | 50 |
| `ui/components` | 6.471 | 24 |
| `features/browser` | 3.577 + 1.611 de JS | 14 + 6 |
| `features/downloads` | 2.940 | 8 |
| `tests/` | 20.139 | 74 |

Maiores módulos: `web_view.py` 1.316 (54 KB), `download_manager.py` 1.245,
`downloads_menu.py` 1.182, `browser_controller.py` 1.044,
`advanced_customizations/controller.py` 1.031, `main_window_controller.py` 917.

### 2.2 Memória do processo principal (sem Chromium)

`tools/memory/benchmark_memory.py --without-webengine`, 2 repetições, no
container (PyQt6 6.12, offscreen). Valores absolutos não valem para o PC do
Rafael; servem para comparar.

| Cenário | Python | PSS |
|---|---:|---:|
| `QApplication` criada | 2,2 MiB | 56 MiB |
| janela com 1 conta | 10,4 MiB | 94 MiB |
| janela com 5 contas | 10,5 MiB | 98 MiB |
| após navegar por todas as Configurações | 16,2 MiB | 130 MiB |
| após fechar Configurações | 16,0 MiB | 130 MiB |

Leitura: cada conta custa quase nada no processo Python; o custo real de uma
conta está nos processos do Chromium (não medidos aqui). Abrir todas as
páginas de Configurações adiciona ~32 MiB e ~1 s, e esse valor não volta ao
fechar. O controlador é destruído (o benchmark verifica), então o resíduo é
sobretudo módulos importados e fragmentação do heap, não um vazamento.
Ganho possível existe, mas é pequeno para o usuário comum.

### 2.3 Filtros de eventos de aplicação

Microbenchmark: 200 mil eventos `MouseMove` enviados a um widget, com N filtros
Python instalados em `QApplication` fazendo o mesmo teste barato de tipo que o
`WebView.eventFilter`.

| Filtros de app | µs por evento |
|---:|---:|
| 0 | 0,31 |
| 1 | 0,91 |
| 3 | 1,98 |
| 5 | 3,03 |
| 10 | 5,67 |

Cada filtro custa ~0,55 µs por evento, porque cada evento atravessa a fronteira
C++ → Python. Hoje existem **N+1** filtros de app (um por conta ativa + o do
`BrowserController` para fechar o popover de atualização). Com 5 contas, o
custo é ~10× o de nenhum filtro em todo evento do app. Em números absolutos é
pouco (fração de 1 % de um núcleo), mas é custo fixo e fácil de eliminar.

### 2.4 Scripts injetados (MutationObservers)

DOM sintético imitando o layout do WhatsApp (`#side` com 300 linhas, `#main`
com 500 mensagens), 2.000 tarefas de mutação (mensagem nova, título de conversa
alterado, classe de linha trocada), com tempo dos callbacks de
`MutationObserver` instrumentado.

| Scripts carregados | Tempo total | Callbacks | Tempo nos callbacks |
|---|---:|---:|---:|
| nenhum | 43 ms | 0 | 0 |
| `theme_controller.js` (tema + seletor de contas) | 94 ms | 4.000 | 12 ms |
| `resizable_chat_list.js` | 50 ms | 2.000 | 3 ms |
| ambos | 92 ms | 6.000 | 18 ms |

Leitura: o `theme_controller.js` dobra o custo de cada mutação no DOM fake. A
maior parte não está no callback, e sim no próprio registro de observers sobre
`document.documentElement` com `subtree + attributes`, que obriga o Blink a
gerar registros para toda mudança de atributo da página. Por página existem
até 3 observers permanentes de subárvore inteira (seletor de contas, remoção
do item de tema nas configurações do WhatsApp, lista redimensionável), mais o
de busca do `ThemeContext` até achá-lo (ele varre `querySelectorAll("*")`).
Multiplicado por todas as contas abertas, é o ponto de desempenho mais
relevante dentro do Chromium que o ZapZap controla.

---

## 3. Mapa atual da fronteira com o WhatsApp Web

Tudo o que o ZapZap sabe ou faz com o WhatsApp Web hoje, e onde está:

| Canal | Direção | Onde | Mecanismo |
|---|---|---|---|
| Carregar/recarregar, retry e backoff de crash | app → página | `web_view.py` | `load()`, 2 `QTimer`, `loadingChanged` |
| Perfil, UA, cache, cookies, corretor | app → engine | `web_view._configure_profile` | `QWebEngineProfile` |
| Contador de não lidas | página → app | `web_view._on_title_changed` | dígitos do `<title>` |
| Notificações | página → app | `NotificationService` + 4 backends | `setNotificationPresenter`; backends chamam `getWindow().browser.activate_account` |
| Som de notificação | app → página | `notification_sound_guard.js` + `set_notification_sound_suppressed` | script `DocumentCreation` + `runJavaScript` |
| Tema | ambos | `theme_controller.js` (833 l.), `ZapZapBridge`, `PageController.apply_theme`, fallback `ForceDarkMode` | `QWebChannel` + `require("WAWebUserPrefsGeneral")` + fibers React |
| Seletor de contas integrado | ambos | `theme_controller.js` + `ZapZapBridge.open_recent_accounts` | `QWebChannel` |
| Lista de conversas redimensionável | app → página | `resizable_chat_list.js` (524 l.) | script + `runJavaScript` |
| Clique em PDF | app → página | `pdf_click_controller.js` | script `DocumentReady` |
| Downloads | página → app | `DownloadManager.on_downloadRequested(download, webview)` | `downloadRequested` |
| Permissões | página → app | `PageController._on_feature_permission_requested` | `featurePermissionRequested` + `AlertManager` |
| Pop-ups e links externos | página → app | `PageController.createWindow`, `PopupRoutingPage` | `acceptNavigationRequest` |
| Colar texto puro / imagem | app → página | JS em strings Python (`web_view.py`, `clipboard_image.py`) | `runJavaScript` |
| Novo chat, fechar conversa, abrir número, deep link, bloqueio | app → página | `page_controller.py`, `open_chat.py`, `deeplink.py`, `native_shortcuts.py` | `KeyboardEvent` sintético / URL |
| Avatar da conta | página → app | `profile_sync.py` | `runJavaScript` lendo `data-testid="chatlist-header"` |
| CSS/JS do usuário | app → página | `CustomizationsManager` via `PageController` | `runJavaScript` em `loadFinished` |
| Toast | app → página | `PageController.show_toast` | `runJavaScript` |
| WebRTC shield, Ctrl+setas | app → página | 2 scripts pequenos | `DocumentCreation` |

Dependências frágeis do DOM/código do WhatsApp (quebram quando o WhatsApp muda):
`require("WAWebUserPrefsGeneral")`, `require("WAWebSettingsFBT")`, chaves de
fiber do React, `#main`, `#side`, 9 seletores `data-testid`, `data-icon`,
`data-lexical-editor`, URLs de `static.whatsapp.net` e o formato do título.
Hoje elas estão em 8 arquivos diferentes, sem uma lista única.

Sinais de que falta uma interface: o `BrowserController` chama a `WebView` com
`getattr(page, "set_audio_muted", None)` e similares (duck typing defensivo),
e há 31 chamadas a `QApplication.instance().getWindow()` espalhadas, 4 delas
nos backends de notificação.

---

## 4. Desempenho

| # | Achado | Recomendação | Ganho | Custo | Risco |
|---|---|---|---|---|---|
| D1 | N+1 filtros de evento de aplicação (§2.3) | Um `WebInputFilter` único instalado uma vez, que resolve a `WebView` dona do widget alvo (subindo ancestrais) e despacha; filtro do popover só enquanto ele está aberto | pequeno, constante | baixo | baixo |
| D2 | Observers de subárvore inteira com `attributes` em toda página (§2.4) | Seletor de contas: observar só o contêiner da barra lateral do WhatsApp depois de achá-lo, sem `attributes` globais. Item de tema: desligar o observer quando as configurações do WhatsApp fecham. Lista redimensionável: tirar `characterData`. Medir de novo com o mesmo DOM fake | médio, por conta | médio | médio (seletores do WhatsApp) |
| D3 | Todas as contas criam perfil e carregam a página no mesmo instante | Escalonar: conta selecionada imediatamente, demais com 1–2 s de intervalo depois do primeiro `loadFinished` | percepção de inicialização, pico de CPU/rede | baixo | baixo; notificação das outras contas atrasa poucos segundos |
| D4 | `qwebchannel.js` (~15 KB) embutido no script de tema e reinjetado por documento | Script separado, registrado uma vez por perfil, com nome fixo | pequeno | baixo | baixo |
| D5 | Script de tema varre `querySelectorAll("*")` a cada 100 ms com mutações até achar o `ThemeContext` (até 60 s) | Tentar primeiro `require("WAWebUserPrefsGeneral")` puro; a varredura de fibers só como plano B, com limite de tentativas | pequeno no início da sessão | baixo | baixo |
| D6 | Configurações deixam ~32 MiB e ~1 s ao abrir tudo (§2.2) | Baixa prioridade; se quiser, adiar imports pesados de páginas raras | pequeno | médio | baixo |
| D7 | `with probe.scope(...)` em 72 pontos, ativo só por variável de ambiente | Manter enquanto a investigação de crash estiver aberta; depois reduzir a um decorator ou remover | desprezível em CPU, bom para leitura | baixo | baixo |

Fora de escopo por decisão do Rafael: suspender contas inativas.

---

## 5. Redução de código

| # | Achado | Ação | Linhas |
|---|---|---|---:|
| C1 | `AddonsManager` procura `features/js/`, que não existe; injeta lista vazia em todo `loadFinished` e ainda faz `print` | Remover e tirar a chamada de `PageController` | −45 |
| C2 | `ExtensionRuntimeManager` sem nenhum uso | Remover | −60 |
| C3 | `check_unused_code.py` lista 65 achados (métodos de models de Configurações, `DownloadManager.active_downloads`, etc.) | Revisar um a um; alguns são overrides Qt (falso positivo) | −200 a −400 |
| C4 | 6 cópias do mesmo bloco `QWebEngineScript()` + leitura de arquivo + placeholders, com 3 estilos (`open`, `QFile`, regex) | Uma função `install_script(profile, name, file, point, world, subframes, placeholders)` | −80 |
| C5 | ~300 linhas de JS dentro de strings Python (colar texto, toast, aplicar tema, novo chat, colar imagem, avatar) | Mover para `scripts/*.js` com uma API única `window.__zapzap.<ação>()` instalada uma vez; Python só chama `runJavaScript("__zapzap.toast(...)")` | −100 no Python, JS testável isolado |
| C6 | 4 backends de notificação reimplementam "ativar conta ao clicar" via `getWindow()` | O serviço recebe um callback `on_activate(account_id)` na construção; backends só chamam o callback | −40, remove acoplamento global |
| C7 | `print()` em 57 pontos ao lado de `logging` | Trocar por `logger` | neutro, menos ruído |
| C8 | `downloads_menu.py` (1.182 l.) tem 3 classes com 3 timers de refresh próprios | Separar em arquivos e um único tick compartilhado quando há download ativo | −50, arquivos menores |
| C9 | Dicionários em 5 módulos (`dictionaries_manager`, `dictionary_manager`, `dictionary_service`, `dictionary_catalog`, `system_dictionary_provisioner`) + 2 diálogos | Avaliar fusão de `dictionaries_manager` e `dictionary_manager` (nomes quase iguais confundem humanos e IA) | a medir |

Estimativa realista: −600 a −900 linhas sem mudar comportamento, e
`web_view.py` caindo de 1.316 para ~400 com a extração da seção 7.

---

## 6. Contexto para IA

| # | Problema | Proposta |
|---|---|---|
| A1 | `AGENTS.md` manda ler CHANGELOG + README + architecture + maintenance + COMMIT_CONVENTION + testing: ~210 KB, ~50 mil tokens, antes de qualquer mudança | `AGENTS.md` curto (regras + mapa de pastas + comandos) e leitura sob demanda: "mexeu em X, leia docs/Y". Criar `CLAUDE.md` que só importa o `AGENTS.md` |
| A2 | `docs/architecture.md` tem 960 linhas e mistura visão geral com detalhes de cada tela | Dividir: `architecture.md` com ≤150 linhas (camadas, fluxos, fronteiras) e um arquivo por área (`docs/areas/browser.md`, `downloads.md`, `settings.md`...) |
| A3 | `CHANGELOG.md` com 850 linhas na leitura obrigatória | Ler só a seção "In development" |
| A4 | Conhecimento do WhatsApp espalhado (§3) | Um `docs/whatsapp-boundary.md` com o contrato da seção 7 e a lista única de seletores/módulos frágeis; é o que um agente precisa quando o WhatsApp muda |
| A5 | Arquivos grandes que misturam responsabilidades: `web_view.py` (perfil + scripts + ponte + menu de contexto + colar + gestos + devtools + teardown) | Extração da seção 7; cada arquivo resultante cabe numa leitura |
| A6 | `docs/WEBENGINE_API.md` (estudo da v8) vive só na branch `v8.0` | Trazer para a main como referência, marcando o que vale para PyQt6 Widgets e o que era só QML |

---

## 7. Fronteira com o WhatsApp Web: proposta

### 7.1 Forma

```text
BrowserController ──usa──> AccountView (QWidget: só exibe, foco, zoom, menu)
        │                         │
        └──usa──> WhatsAppSession (por conta, sem widgets)
                     │  porta de saída (app → página): comandos tipados
                     │  porta de entrada (página → app): sinais Qt
                     ▼
              WebAdapter (implementação real)
                QWebEngineProfile + PageController + QWebChannel + scripts/*.js
```

`WhatsAppSession` é a única classe que conhece o WhatsApp Web. Interface
sugerida (Protocol Python):

```python
class WhatsAppSession(Protocol):
    # app → página
    def load(self) -> None: ...
    def set_theme(self, scheme: ColorScheme) -> None: ...
    def set_sound_suppressed(self, on: bool) -> None: ...
    def set_audio_muted(self, on: bool) -> None: ...
    def set_quick_accounts(self, visible: bool, other_unread: bool) -> None: ...
    def set_chat_list_resizable(self, on: bool) -> None: ...
    def compact_chat_list(self) -> None: ...
    def new_chat(self) -> None: ...
    def close_conversation(self) -> None: ...
    def open_chat(self, target: ChatTarget) -> None: ...
    def paste_text(self, text: str) -> None: ...
    def paste_image(self, image: ClipboardImage) -> None: ...
    def toast(self, message: str, ms: int) -> None: ...
    def fetch_avatar(self, cb) -> None: ...
    def apply_user_assets(self) -> None: ...
    def shutdown(self, clear_cache: bool) -> None: ...

    # página → app (pyqtSignal)
    unread_changed: int
    notification: NotificationEvent        # título, corpo, tag, ícone
    download_requested: DownloadRequest    # wrapper do QWebEngineDownloadRequest
    permission_requested: PermissionRequest
    external_link: QUrl
    popup_requested: object
    theme_failed: str
    quick_accounts_clicked: QRect
    load_state: LoadState                  # loading, ok, offline, proxy_auth, crashed
```

Regras:

- Nada fora de `WhatsAppSession`/`WebAdapter` chama `runJavaScript`, cria
  `QWebEngineScript` ou usa seletores do WhatsApp.
- Do lado JS, um único objeto `window.__zapzap` instalado uma vez por documento
  com as ações (`toast`, `pasteText`, `newChat`, `setSoundSuppressed`...). A
  ponte `QWebChannel` vira um único `ZapZapBridge` de nível de módulo, não uma
  classe criada dentro de método.
- Notificações, downloads e permissões chegam como objetos de valor do domínio;
  o serviço de notificação recebe `account_id` e um callback de ativação, nunca
  a `WebView` nem a janela global.
- Conhecimento frágil (seletores, módulos `require`) fica em um só arquivo JS
  `whatsapp_selectors.js` + lista documentada em `docs/whatsapp-boundary.md`.

### 7.2 WhatsApp fake

Dois níveis, do mais barato ao mais fiel:

1. **`FakeWhatsAppSession`** (Python puro, sem WebEngine): implementa o Protocol,
   registra os comandos recebidos e permite emitir os sinais de entrada
   (`fake.emit_notification(...)`, `fake.emit_unread(3)`). Testa
   `BrowserController`, notificações, downloads, permissões, grade, seletor e
   ciclo de vida de contas em milissegundos. Generaliza o `StubWebView` que o
   benchmark já usa.
2. **Página fake real** (`tests/fixtures/whatsapp_fake/index.html` servida por
   `setHtml` com URL `https://web.whatsapp.com/`): HTML com `#side`, `#main`,
   linhas, composer Lexical simulado, um `require()` falso que devolve
   `WAWebUserPrefsGeneral` com `getTheme/setTheme`, título com contador, e
   botões que disparam `new Notification(...)` e downloads de blob. Roda o
   `WebAdapter` de verdade, com todos os scripts. Os testes atuais de JS
   (`test_resizable_chat_list`, `test_notification_sound_guard`) já fazem
   isso com HTML embutido; a proposta é um fixture único e compartilhado.
   O mesmo fixture serve de benchmark (§2.4) para validar D2.

Com isso, mudanças no WhatsApp real quebram em um só lugar (o adaptador e o
fixture, que deve ser atualizado junto), e o resto do app é testado sem rede.

---

## 8. Prioridade (custo/benefício e risco)

| Ordem | Item | Benefício | Custo | Risco |
|---:|---|---|---|---|
| 1 | C1, C2, C7: código morto e `print` | médio (clareza) | baixo | baixo |
| 2 | A1, A3: `AGENTS.md` enxuto + `CLAUDE.md` | alto para IA | baixo | nenhum |
| 3 | D1: filtro de eventos único | baixo-médio | baixo | baixo |
| 4 | D3: carga escalonada das contas | médio (inicialização) | baixo | baixo |
| 5 | C4: `install_script()` única + D4 | médio | baixo | baixo |
| 6 | C6: notificações sem `getWindow()` | médio | baixo | baixo |
| 7 | 7.1 parte 1: extrair `WhatsAppSession` de `web_view.py` mantendo a API atual da `WebView` como fachada | alto | médio | médio |
| 8 | C5: JS das strings Python para `window.__zapzap` | médio | médio | médio |
| 9 | 7.2: `FakeWhatsAppSession` + fixture HTML | alto (testes) | médio | baixo |
| 10 | D2, D5: observers mais estreitos, medidos com o fixture | médio por conta | médio | médio |
| 11 | A2, A4, A6: documentação por área e da fronteira | médio | médio | nenhum |
| 12 | C3, C8, C9, D6, D7 | baixo-médio | variável | baixo |

---

## 9. Plano incremental

Estado em 20/12/2026: etapas 1 a 6 concluídas na `main`. A etapa 6 criou
`features/browser/whatsapp/` com sessão, comandos, ponte e scripts; o perfil
continua na `WebView`, e `clipboard_image.py`, `deeplink.py`, `open_chat.py`,
`native_shortcuts.py` e `profile_sync.py` ainda ficam fora do pacote.

Cada etapa é um commit pequeno, com a suíte passando, sem mudar chaves
persistidas nem comportamento visível. Direto na branch que o Rafael indicar.

1. **Limpeza** (C1, C2, C7, parte de C3). Atualiza CHANGELOG e inventários de docs.
2. **Contexto para IA** (A1, A3): `AGENTS.md` curto, `CLAUDE.md` com `@AGENTS.md`,
   docs sob demanda.
3. **Infra de scripts** (C4, D4): `install_script()`; `qwebchannel.js` separado.
4. **Filtro único e carga escalonada** (D1, D3), com teste de que todas as
   contas terminam carregadas e de que o filtro existe uma vez só.
5. **Notificações desacopladas** (C6): `NotificationEvent` + callback de ativação.
6. **Extrair `WhatsAppSession`** (7.1): mover perfil, scripts, ponte e
   `runJavaScript` de `web_view.py` para `features/browser/whatsapp/`
   (`session.py`, `bridge.py`, `scripts/`). `WebView` passa a delegar; a API
   pública que o `BrowserController` usa não muda nesta etapa.
7. **`FakeWhatsAppSession` e fixture HTML** (7.2); migrar os testes de
   `BrowserController` e notificações para o fake.
8. **`window.__zapzap`** (C5): mover o JS das strings Python, com testes no fixture.
9. **Observers** (D2, D5): otimizar medindo antes/depois com o fixture.
10. **Trocar o duck typing** (`getattr(page, ...)`) do `BrowserController` pelo
    Protocol; remover a fachada antiga da `WebView`.
11. **Documentação final** (A2, A4, A6).

Etapas 1 a 5 são independentes e podem ir em qualquer ordem. A 6 é o ponto de
virada; 7 a 10 dependem dela.

---

## 10. O que não recomendo

- Suspender ou descarregar contas inativas (não funciona para o uso do Rafael).
- Reescrever em outra pilha (a v8 foi descartada; o ganho está na fronteira, não
  na linguagem).
- Usar a biblioteca WA-JS ou módulos internos do WhatsApp além dos que já são
  usados: aumenta a superfície que quebra a cada atualização do WhatsApp.

## Como as medições foram feitas

- Memória: `tools/memory/benchmark_memory.py --without-webengine --accounts 1,3,5
  --repeat 2 --lifecycle-cycles 3`.
- Filtros: script descartável com `QApplication.sendEvent` em laço e N filtros
  Python instalados na aplicação.
- Observers: script descartável que carrega o DOM sintético em `QWebEnginePage`
  (offscreen, sem GPU), injeta os scripts reais com os mesmos placeholders da
  `WebView`, embrulha `MutationObserver` para cronometrar os callbacks e
  executa 2.000 tarefas de mutação cedendo via `MessageChannel` (timers são
  estrangulados em página oculta).
- Código morto: `tests/check_unused_code.py` (65 achados) e busca manual de
  referências.
