# Arquitetura do ZapZap

## Visão geral

ZapZap é um aplicativo desktop PyQt6 que hospeda o WhatsApp Web em perfis
isolados do QtWebEngine. A organização é orientada por camadas:

```text
run.py / zapzap.__main__
        |
        v
zapzap.app                  bootstrap e ciclo de vida
        |
        v
zapzap.app.main_window_controller composição da interface principal
        |
        +--> features.browser       contas e páginas WebEngine
        +--> features.settings      shell e páginas de configurações
        +--> features.notifications integração nativa por plataforma
        +--> outras features        tray, downloads, permissões etc.
        |
        v
zapzap.core                 configuração, ambiente, tema, i18n e diagnóstico
```

`zapzap.assets` contém ícones e estilos. A interface compartilhada fica toda em
`zapzap.ui`: `ui.primitives` reúne controles básicos e `ui.components` reúne
composições visuais. Uma feature pode usar `core`, `assets` e elementos de UI.
`core` não deve depender de páginas de configurações nem de uma feature de
apresentação. Quando duas páginas precisam do mesmo comportamento, ele deve ser
movido para um domínio em `core`; quando compartilham uma composição visual,
ela deve ficar em `ui.components`.

O AppImage usa `quick-sharun` para coletar Qt/Python. Seu script de geração
valida os dados WebEngine e configura recursos, locales e processo auxiliar
na `.env` do bundle, relativos a `SHARUN_DIR`, para acompanhar a montagem e
evitar dependência dos caminhos Qt do host.

## Ambiente de desenvolvimento

O ambiente oficial de execução e teste do ZapZap é o Flatpak instalado
`com.rtosta.zapzap`. O editor e as ferramentas de desenvolvimento podem rodar
no host, mas Python, PyQt6, Qt/QtWebEngine e as demais dependências do
aplicativo pertencem ao ambiente Flatpak:

```text
Fedora host
├── VS Code / editor
├── Git
├── GitHub Copilot / agentes
├── código-fonte
└── Flatpak com.rtosta.zapzap
        ├── Python
        ├── PyQt6
        ├── Qt / QtWebEngine
        └── demais dependências do ZapZap
```

- Não criar ambientes Python `.venv` ou `venv`.
- Não instalar PyQt6 no Fedora host apenas para satisfazer imports ou testes.
- Não procurar repetidamente por interpretadores Python alternativos no host.
- O Python do Fedora host não representa o ambiente de execução do aplicativo.
- `ModuleNotFoundError: No module named 'PyQt6'` no Python do host é esperado e
  não deve ser tratado automaticamente como dependência ausente do projeto.
- Para testes que dependam de PyQt6, Qt ou dependências do aplicativo,
  utilizar o ambiente Flatpak existente, conforme os comandos em
  [testes](testing.md#como-executar).
- Se não for possível executar um teste dentro do Flatpak, informar a
  limitação em vez de alterar o ambiente Python do host.

## Relatórios de problemas

`core.reporting` contém o documento canônico imutável, sanitização, builder,
fingerprint, política, fila local limitada e formatação Markdown. A captura de
falhas pode importar builder e fila, mas não abre o navegador nem toca na área
de transferência. `features.reporting` apresenta o formulário, a revisão e o
histórico; somente a ação final copia o Markdown revisado e abre a página
oficial de criação de issues.

Os relatórios preparados ficam em `AppLocalDataLocation/ZapZap/reports`, no
máximo 20 arquivos JSON sanitizados por 30 dias. A preferência
`reporting/crash_prompts` autoriza apenas preparar localmente e avisar na
próxima inicialização. O startup nunca abre serviços externos. A prévia é
renderizada a partir do mesmo `ReportDocument` que será convertido no Markdown
copiado. Somente o título segue na URL; descrição, diagnóstico e logs ficam na
área de transferência para o usuário colar e editar no GitHub.
Um marcador `.session-active`, criado depois da aplicação e removido em
`aboutToQuit`, complementa os hooks Python para reconhecer processos nativos
que não conseguiram executar um handler de exceção.

Não existe serviço intermediário nem credencial GitHub no cliente. A publicação
é feita pelo próprio usuário, em sua sessão autenticada no navegador, e o
estado local `opened_on_github` significa apenas que a página foi aberta — não
que a issue foi efetivamente publicada.

## Inicialização e encerramento

`run.py` encaminha os argumentos diretamente para `FlatpakRunner`, que prepara
o SDK, compila o checkout e inicia o aplicativo no Flatpak. Não há despacho
alternativo de modos nesse lançador.

O caminho principal está em `zapzap/app/application.py`:

1. interpreta opções de linha de comando;
2. define a identidade estável usada por `QStandardPaths` e aplica ambiente e
   flags do Qt/Chromium por `SetupManager` antes de criar `QApplication` ou
   carregar a factory real de WebEngine;
3. instala idioma e tratamento de falhas;
4. cria `SingleApplication`, impedindo duas instâncias concorrentes;
5. aplica o proxy global antes de qualquer perfil WebEngine funcional;
6. inicia o tema, pede a senha do proxy quando ela não é lembrada e constrói a
   janela principal;
7. no Flatpak, exporta `org.freedesktop.Application` por D-Bus;
8. decide visibilidade inicial e mostra o onboarding se preciso;
9. no encerramento, remove notificações, para D-Bus e tema e libera páginas
   WebEngine explicitamente.

No Flatpak, logo depois de `SetupManager.apply()` e antes de criar
`SingleApplication`, `SetupManager.apply_flatpak_temp_dir()` define `TMPDIR`
como `$XDG_RUNTIME_DIR/app/$FLATPAK_ID`. O `/tmp` do sandbox é privado, e o Qt
WebEngine grava em um `QTemporaryDir` a imagem arrastada para fora da página;
com o `/tmp` privado, o destino do arraste recebia um caminho que não existe no
host. Essa pasta já é compartilhada pelo Flatpak com o host no mesmo caminho,
sem permissão adicional de filesystem. Um `TMPDIR` explícito é respeitado. O
`QLocalServer` de instância única também fica no diretório temporário: enquanto
existir no `/tmp` privado o socket de uma instância iniciada antes dessa
mudança, o `/tmp` continua em uso, para que o novo lançamento encontre essa
instância em vez de abrir uma segunda sobre o mesmo perfil.

Em sistemas POSIX, `app.unix_signal_bridge` converte `SIGTERM` em uma
solicitação normal de saída. O handler Python não chama Qt: o wakeup fd escreve
em um `socketpair` não bloqueante, um `QSocketNotifier` recebe o evento dentro
do loop Qt e chama `QApplication.quit()`. Assim, `aboutToQuit` permanece como a
autoridade do cleanup e continua chegando a `shutdownInterface()` e
`BrowserController.shutdown()`. A ponte restaura o handler e o wakeup fd
anteriores ao encerrar. Windows não instala essa integração; macOS usa o mesmo
mecanismo POSIX. `SIGINT` e `SIGHUP` preservam sua semântica anterior.

Depois que o event loop começa, `MainWindowController` inicia no máximo uma
consulta assíncrona de release por execução. `core.update_checker`
faz a política conservadora por `BuildInfo`, consulta somente a release estável
mais recente e publica um `UpdateState` efêmero. A abertura da janela não aguarda
a rede e falhas não entram no fluxo de alertas. O estado e o checker pertencem
ao `QApplication`, portanto sobrevivem a uma reconstrução apenas da interface
sem repetir a consulta.

`SingleApplication` também coordena mensagens entre instâncias, reinício apenas
da interface e reinício completo do processo. Configurações lidas antes da
criação do QtWebEngine, como escala, plataforma gráfica e flags Chromium,
normalmente exigem reinício completo.

## Janela e navegador

`MainWindowController`, em `zapzap.app`, compõe o navegador, configurações,
atalhos e menus sobre o `MainWindowView` de `ui.components`. A moldura opcional
fica em `ClientSideWindow`; `ClientSideWindowHost` expõe explicitamente o
contrato da janela principal, sem delegação dinâmica de atributos.

`WindowLifecycle` é único para janelas nativas e com decoração do lado cliente.
Ele restaura e persiste geometria, coordena fechamento, segundo plano, bandeja e
o estado normal, maximizado ou fullscreen observado diretamente no Qt. As chaves
legadas `main/geometry` e `main/windowState` são preservadas por
`WindowSettings`; preferências de fechamento e aparência usam seus domínios
tipados existentes. Valores com tipo inválido viram um `QByteArray` vazio; se
`restoreGeometry()` ou `restoreState()` rejeitar o conteúdo, somente o estado
inválido é descartado e a janela continua com os padrões. `request_close()`
respeita a permanência em segundo plano;
ações explicitamente chamadas “Sair” usam `request_quit()` e encerram o app.
Somente a janela superior registra seu estado ao ser ocultada: no modo CSR, o
host assume essa responsabilidade e eventos tardios do conteúdo incorporado são
ignorados durante a destruição da árvore Qt.

`BrowserController` mantém um registro central indexado por `User.id`. Cada
entrada possui o `User`, o botão lateral, a posição de apresentação, um estado
de ciclo de vida e uma referência opcional para a `WebView`. Uma conta
desativada é registrada sem construir `QWebEngineView` ou perfil; todas as
contas habilitadas, inclusive as que não estão selecionadas, são iniciadas
automaticamente. A primeira carga é espaçada por `_StartupLoadPacer`, em
`web_view.py`: a conta selecionada carrega na hora e cada outra criada no mesmo
instante espera 1 s a mais; mostrar uma conta ainda pendente a carrega
imediatamente. Nenhuma conta é suspensa. A grade de contas é uma composição nativa de cartões PyQt6,
alimentada pelos mesmos `User`, `BrowserPageButton` e contadores de notificações
da sidebar; ela não captura nem renderiza `WebView`s. Cada conta usa um perfil
WebEngine próprio. O fluxo básico é:

```text
User (SQLite) -> registro desativado (botão, page=None)
       habilitar -> registro ativo -> WebView -> PageController
       desativar <- destruição única <-+       -> perfil WebEngine isolado
       remover   -> limpeza + retirada definitiva do registro
```

O `user.id` é a identidade usada por sidebar, grade, atalhos e notificações.
Índices da `QStackedWidget` e posições visuais nunca identificam contas. Em
particular, cliques usam `_handle_account_button_click` e notificações usam o
runtime registrado ou `update_account_notifications`; os adaptadores antigos
de clique por página e contador por posição foram retirados por não terem
consumidores.
Em cada entrada há no máximo uma `WebView`; desativar ou remover anula a referência
antes da desmontagem, e encerrar/desativar novamente é uma operação neutra.
Uma falha ao construir um perfil altera somente aquela entrada para `ERROR`,
sem abortar a criação das demais contas. Como a referência da página permanece
nula, uma nova ativação tenta construí-la novamente; desativar a conta converte
o estado para `DISABLED` normalmente.

Na barra lateral, o contorno do card identifica a conta selecionada e o avatar
não contém texto quantitativo. Um ponto verde-azulado indica não lidos e um
avatar em escala de cinza identifica uma conta explicitamente desativada.
Contas desativadas ou silenciadas não exibem ponto; sem atividade especial,
também não há indicador. Carregamento, falha de conexão e validade da sessão
não são inferidos, pois o `WebView` ainda não os propaga ao botão da conta.
Nos builds oficiais de download manual, uma release estável mais recente torna
visível um botão de atualização 40 × 40, somente com ícone, na parte inferior
da sidebar. Hover ou foco mostram
um popover com versões instalada/recente, data da publicação e ações para notas
da versão e downloads. O clique fixa o foco nas ações; `Esc`, clique externo ou
saída do conjunto botão/popover fecham o painel. A transição do ponteiro possui
um pequeno atraso para não fechar o painel entre os dois elementos. O mesmo
`UpdateState` alimenta a página Sobre, inclusive quando a sidebar está oculta,
sem duplicar consulta ou comparação.

`BrowserSidebar` apresenta as ações do navegador e os botões de conta.
`BrowserGridView` é uma página separada de visão geral: usa os mesmos
`AccountRuntime`, `User` e contadores da sidebar, não captura nem mantém
referências visuais a `WebView`, e ativa contas pelo ID estável. A barra lateral
é controlada apenas pela preferência `system/sidebar`, sem relação com os dois
componentes a seguir.

`ui.components.FloatingMonitoringPanel` é uma janela flutuante nativa
`Qt.WindowType.Tool`, sem parent visual, com título e fechamento do sistema.
`MainWindowController` mantém sua instância e a libera ao destruir a interface;
o shutdown oculta a janela. Fechar ou usar Esc dispensa o painel temporariamente,
sem alterar a preferência
nem encerrar o aplicativo. `MainWindowController` observa Show/Hide e alterações
de estado do host superior (nativo ou CSR), usando um timer de atualização
coalescida. Os IDs de modo persistidos são `always` (padrão compatível),
`when_hidden` (principal oculta ou minimizada) e `on_demand`. Uma dispensa impede
reabertura em atualizações de dados/opções; a próxima transição real de
visibilidade da principal ou uma solicitação explícita remove a dispensa.
No modo sob demanda, transições não abrem o painel. Uma abertura explícita
permanece até o fechamento ou a próxima transição da principal.

Aparência contém as opções subordinadas de modo, manter acima (False por padrão),
lembrar posição (True) e bloquear posição (False), ocultas quando o painel
é desabilitado e com seus valores preservados. `AppearanceSettings` mantém as novas chaves
`system/floating_monitoring_panel_{mode,on_top,remember_position,lock_position,position}`;
a posição é um QPoint independente da geometria da principal. Tipos inválidos
são ignorados e modos desconhecidos usam `always`. Nenhuma chave legada muda.
A posição e a altura são limitadas à área disponível de um monitor ao abrir;
a lista rolável mantém o rodapé acessível em telas menores. Reset recupera
posições inacessíveis. Manter acima solicita `WindowStaysOnTopHint` sem reabrir
um painel dispensado. `WA_MacAlwaysShowToolWindow` mantém a janela Tool disponível
quando outra aplicação recebe foco no macOS. Bloquear conserva a decoração nativa e
corrige movimentos posteriores via timer, mantendo o fechamento do sistema e
uma ação acessível no cabeçalho para desbloquear. A superfície interna ocupa
toda a área cliente, sem borda ou cantos arredondados e sem botão de fechar
duplicado. No Wayland, o compositor controla posicionamento:
lembrar/bloquear/reset ficam indisponíveis com explicação; valores persistidos
são conservados para sessões em outros backends. A efetividade de manter acima
continua sujeita às políticas do gerenciador de janelas.

Exibir, bandeja e Aparência expõem uma ação para mostrar novamente o painel
habilitado, independentemente do modo. A ação não liga implicitamente um recurso
desabilitado. O shutdown para o timer, registra posição quando permitido e
oculta o painel; a fachada CSR encaminha as mesmas operações.

O controller adapta `BrowserController.account_runtimes()` em descritores
`FloatingAccountEntry`: ID original (inclusive numérico), nome, avatar persistido,
contagem de não lidas, seleção e habilitação. O componente não conhece `User`
nem WebEngine. `accounts_changed` e `pages.currentChanged` atualizam a lista
em adições, edição, desativação, remoção, notificações e navegação. Contas
desativadas continuam visíveis sem ativação e sem contagem. A lista usa rolagem vertical para manter o rodapé acessível.

Os sinais do painel reutilizam ativação por ID, criação de conta, mute global,
histórico de downloads e configurações. Selecionar conta ou abrir configurações
restaura a janela principal; áudio e downloads mantêm seus fluxos existentes.
Ícones e ação de áudio acompanham o tema e estado global.

`IntegratedAccountSelector` é um popover nativo `Qt.WindowType.Popup` compacto,
sem cabeçalho da conta atual ou ações de gerenciamento. A sidebar do WhatsApp
recebe apenas um botão `view_grid`, sem avatar, com ponto de atividade quando
outras contas habilitadas possuem não lidas. `BrowserController` calcula esse
estado por página a partir do registro existente, excluindo a própria conta.
O popover recebe descritores `FloatingAccountEntry`, omite a conta selecionada
e as desativadas e prioriza as que têm não lidas, mostrando suas contagens.
A seleção reutiliza `activate_account` com ID original e oculta o popover.
O popover abre acima do botão, alinhado à sua borda esquerda, com posição
limitada à área disponível do monitor. O alinhamento é recalculado em cada
redimensionamento, inclusive após atualizações da lista de contas.
Atualizações preservam os controles existentes; Qt fecha o popup em Esc ou
clique externo, e a navegação também o oculta.

`WebView.set_integrated_selector_state` sincroniza preferência e atividade com
`QuickAccountsController` no script `theme_controller.js`, inclusive após cada
reinjeção/recarga via handshake WebChannel. A inicialização do botão independe
da disponibilidade dos módulos de tema do WhatsApp. A integração procura uma
sidebar vertical real, reutiliza cores/dimensões de ícones nativos e reinsere o
botão após mutações do DOM. Com a opção desligada o observer não varre o DOM;
mutações dentro de `#main` (composer e mensagens) e `#side` (lista de chats)
são ignoradas, e a sidebar encontrada é revalidada antes de nova varredura,
evitando layout forçado a cada tecla digitada. Em containers que cortam conteúdo, pode ocupar
somente um espaço livre medido dentro da sidebar; sem sidebar/espaço não exibe
um botão sobre conversas. O clique envia só a geometria CSS do botão pela ponte;
WebView aplica o zoom e converte para coordenadas globais Qt. O controller
recusa pedidos de páginas em segundo plano, desativadas, removidas ou durante
shutdown. O popover permanece oculto até o clique, mesmo com a opção habilitada.
`show_selector`/`hide_selector` e `is_selector_visible` controlam a disponibilidade
do botão integrado; `isVisible` representa a abertura efetiva do popover.
A seção "Quick Access" de Aparência mantém os dois interruptores independentes
`system/floating_monitoring_panel_enabled` e
`system/integrated_account_selector_enabled`, ambos `False` por padrão.
As preferências são aplicadas na inicialização e ao vivo, sem exclusividade ou
dependência da sidebar. Nenhuma chave antiga é reintroduzida.

O botão de atualização não possui tooltip nativo, pois ele competiria
visualmente com o popover; nome e descrição acessíveis continuam informando a
atualização.
O clique de contexto abre um popover compacto com identidade, estado, edição,
Não perturbe, desativação e remoção. As opções avançadas de User-Agent e
personalização do avatar permanecem exclusivamente no diálogo de edição.
No gerenciamento em `Contas`, o card expõe `Editar` e `Remover` diretamente no
cabeçalho; não há menu de três pontos duplicando essas ações. O avatar não
recebe sobreposições e, quando a conta é desativada, usa o mesmo processamento
grayscale compartilhado em memória da barra lateral. O controle `Não perturbe`
fica temporariamente desabilitado, preservando seu valor persistido para a
próxima reativação.

O botão de cadeado da sidebar resolve a `WebView` ativa somente no momento do
clique e encaminha a sequência nativa `Ctrl+Alt+L` por eventos Qt de teclado.
Ele não usa JavaScript, não retém a página e não registra estado, senha ou
resultado de bloqueio: configuração, bloqueio e autenticação continuam sob
responsabilidade exclusiva do WhatsApp Web. Páginas ausentes, em carregamento
ou já destruídas recusam a solicitação de forma segura.

A edição de conta usa `User` como fonte persistida no SQLite: o nome local fica
em `users.name` e o avatar fica em `users.icon`. `UserIcon` mantém fotos como
PNG embutido em uma representação versionada, recortada e limitada a 256 px;
não há caminho de arquivo adicional nem BLOB de imagem. A sincronização manual
opcional da foto usa `ProfileSyncService` para executar uma única consulta
JavaScript na `QWebEnginePage` pertencente ao mesmo `User.id`, valida o retorno
e baixa os bytes da URL autenticada do avatar antes de convertê-los em
`UserIcon` e preencher o rascunho do diálogo. O banco só é alterado pelo fluxo
existente de `Salvar`, e falhas ou cancelamento deixam o nome e o avatar
persistidos intactos.

`PageController` aplica permissões, scripts, navegação segura e ações do
WhatsApp. Scripts mantidos em `features/browser/web/scripts/` são ativos em
tempo de execução e devem ser considerados pelo teste de código estático mesmo
quando chamam identificadores Python indiretamente.

Toda leitura e registro desses scripts passa por
`features/browser/web/page_scripts.py`: `read_script()` substitui os
placeholders numa única passada e `install_script()` registra o
`QWebEngineScript` no perfil substituindo outro de mesmo nome. O
`qwebchannel.js` do Qt é registrado à parte (`install_web_channel()`, em
`DocumentCreation`), antes do controlador de tema que o usa.

Quando um carregamento falha, `WebView._on_load_finished` tenta de novo em 5 s.
A exceção é `net::ERR_TOO_MANY_RETRIES` (-375), que o Chromium devolve quando
desiste de reiniciar a requisição, por exemplo porque o proxy recusa as
credenciais a cada tentativa. O QtWebEngine informa o código em
`loadingChanged`, depois de `loadFinished(False)`; `_on_loading_changed` então
para o temporizador e, se há um servidor de proxy configurado, mostra um toast
que aponta para as configurações do proxy. Cada carregamento já reenvia as mesmas credenciais cerca de 30 vezes, e
um proxy pode contar cada envio como login falho; repetir a cada 5 s
multiplicaria as tentativas sem resolver nada. Pelo código do Chromium, o mesmo
erro também encerra reinícios repetidos por erros de certificado, em que
recarregar também não ajuda.

`system/resizable_chat_list_enabled` (Aparência, `False` por padrão) controla o
`resizable_chat_list.js`. Quando ligado, `WebView` registra o script no perfil
da conta em `DocumentReady`, para que ele volte após recargas, e o executa na
página já aberta; ao desligar, remove o script do perfil e chama
`window._zapZapResizableChatList.destroy()`, que devolve o layout original. A
alteração chega a todas as contas ativas por
`BrowserController.set_resizable_chat_list_enabled`. O script se ancora em
`#side`, porque as classes do WhatsApp Web mudam a cada build, e reconhece as
camadas sobrepostas pela base flexível em porcentagem. A alça é um separador
focável com `aria-valuenow`, `aria-valuemin` e `aria-valuemax`; setas, Home e
End redimensionam e Enter restaura a largura padrão. A largura escolhida fica
no `localStorage` da conta em `zapzap.chatListWidth`.

O limite mínimo é 85 CSS px e a conversa mantém pelo menos 380 px.
Abaixo de 200 px, `data-zapzap-chat-list-compact` no `<html>` ativa CSS
que oculta cabeçalho, busca e filtros e sobrepõe o contador nativo à foto.
Nesse modo, as margens laterais de `#side [data-testid="cell-frame-container"]`
são zeradas para o destaque envolver o avatar; ao sair, volta o CSS nativo.
As linhas recebem o nome do contato como `title`, atualizado nas mutações da
lista e restaurado ao expandir/desativar; alturas e ações nativas são preservadas.
A chave legada `system/compact_chat_list_enabled` continua ignorada.
A ação **Compact chat list** habilita o redimensionamento e alterna entre 85 px
e a largura preferida anterior (ou o padrão nativo), guardada no controlador
da página. A largura aplicada continua persistida em `zapzap.chatListWidth`;
Enter/duplo clique continuam restaurando o padrão. Uma recarga preserva a largura
aplicada, mas reinicia a memória da largura anterior.

O botão **Nova conversa** aparece no início da barra do WhatsApp somente com
a lista redimensionável abaixo de 200 CSS px. Um botão espelho encaminha o clique ao
original, oculto sem sair da árvore React; ao ampliar, restaurar ou desativar,
o original reaparece. Sem ação/rail reconhecíveis, o cabeçalho é preservado.
Valide clique, teclado, recarga, montagem tardia, temas e zoom em sessão real.

Arquivos arrastados de um gerenciador de arquivos passam por
`WebView.dragEnterEvent`. O QtWebEngine lê os caminhos quando o arraste entra
na view (`WebContentsAdapter::enterDrag`) e reaproveita esses caminhos no drop,
então qualquer troca precisa acontecer na entrada. No Flatpak, um arquivo fora
das pastas compartilhadas chegaria à página vazio, porque o sandbox não lê o
caminho do host, e o WhatsApp o recusaria. Se algum caminho local não é legível,
`PortalFileDrop` lê a chave de FileTransfer que o gerenciador de arquivos põe no
arraste (`application/vnd.portal.filetransfer`, ou `application/vnd.portal.files`,
nome usado antes pelo GTK 3) e pede ao portal de documentos, com
`RetrieveFiles`, caminhos em `/run/user/<uid>/doc`; o QtWebEngine recebe esses
caminhos, e o drop, a sobreposição do WhatsApp e a prévia continuam nativos. O
portal é consultado uma vez por chave, porque o Qt repete saída e entrada
enquanto o arraste atravessa a view. Sem chave, ou se o portal falhar, o arraste
é recusado e um toast indica o botão de anexo do WhatsApp ou as permissões do
Flatpak. Como a troca acontece na entrada, basta um arraste passar sobre a
janela para o portal dar ao ZapZap acesso a esses arquivos até o fim da sessão:
a exportação é transitória e não fica no permission store. O portal espera no
máximo 1 s, porque a janela fica parada enquanto isso; uma falha também vale
para o arraste inteiro.
Fora do Flatpak, ou com todos os caminhos legíveis, nada muda.

Novas janelas solicitadas pelo WhatsApp passam primeiro por
`PopupRoutingPage`, que classifica a primeira URL significativa antes do
carregamento. Hosts de `__allowed_hosts__` e os esquemas internos `blob`,
`data` e `about` permanecem no WebEngine; destinos externos são recusados e
entregues uma única vez ao navegador do sistema. `about:blank` é tratado como
transitório e aguarda o destino seguinte com um timeout que descarta páginas
sem navegação definitiva. Pop-ups internos usam
`InternalWebPopup` com a própria página roteada e o mesmo `QWebEngineProfile`
da conta, preservando sessão, User-Agent e permissões sem criar outro profile.
Cada `WebView` mantém o registry dessas janelas e as encerra antes de destruir
a página principal ou o profile; fechar uma janela interrompe, desacopla e
agenda a destruição de sua página exatamente uma vez. Solicitações
`windowCloseRequested` da página fecham a janela nativa. O fechamento manual é
bloqueado porque destruir a página enquanto o WhatsApp mantém a chamada no
opener pode deixar o processo WebEngine sem resposta. Um aviso somente com
confirmação orienta o usuário a usar o botão de encerrar do WhatsApp; redirects,
desativação de conta e shutdown ainda usam o cleanup controlado pelo host.

O proxy é único e global ao processo. Somente as chaves `proxy/*` alimentam
`ProxyManager`; trocar, ativar ou exibir uma conta não consulta nem reaplica
proxy. As chaves históricas `<user_id>/proxy/*` não são migradas nem lidas, para
evitar escolher silenciosamente uma configuração de conta como padrão global.

`proxy/rememberPassword` (`True` por padrão) decide onde fica a senha. Ligado,
`proxy/password` continua nas configurações, como antes. Desligado, aplicar a
página remove `proxy/password` e guarda a senha só em memória, em
`ProxyManager`, até o processo terminar; reinícios só da interface a conservam.
No bootstrap, depois do tema e antes de qualquer perfil WebEngine,
`ask_for_proxy_password` pede a senha com um `QInputDialog` quando um proxy com
servidor (HTTP, SOCKS5 ou de cache) está ativo, há usuário e nenhuma senha em
memória, e então reaplica o proxy. Uma senha basta para todas as contas: o
QtWebEngine responde aos desafios do proxy com o usuário e a senha do proxy da
aplicação quando host e porta coincidem
(`WebEngineContext::qProxyNetworkAuthentication`). Com **Skip**, o ZapZap
inicia sem senha. O QtWebEngine responde então aos desafios do proxy com
credenciais vazias: `QWebEnginePagePrivate::authenticationRequired` define o
realm antes de emitir `proxyAuthenticationRequired`, e o `QAuthenticator` deixa
de ser nulo, mesmo sem resposta. O Chromium repete o pedido até
`ERR_TOO_MANY_RETRIES`, que a página mostra, e o `WebView` recarrega a página
5 s depois de cada falha: num teste com um proxy local foram 32 `CONNECT` por
carregamento, cerca de 6 por segundo, até a senha ser informada. O mesmo já
acontece com qualquer proxy que exige credenciais quando nenhuma está
disponível, ou quando a senha salva está errada; nesse caso as tentativas
levariam o usuário real (não testado). Enquanto o diálogo está aberto, o loop principal ainda não roda: um `SIGTERM` fecha o
diálogo pelo `UnixSignalBridge`, e `main()` encerra pelo caminho normal assim
que o loop começa. Um link recebido de outra instância nesse intervalo é
descartado, porque a janela ainda não existe.
No bootstrap, `privacy/strict_proxy` acrescenta a política nativa Chromium
`disable_non_proxied_udp` apenas quando um proxy HTTP ou SOCKS5 explícito está
habilitado. Proxy do sistema, `NoProxy` e proxies de cache não recebem essa
garantia. O `webrtc_shield.js` continua como ofuscação legada de candidatos
visíveis à página e não constitui a fronteira de isolamento de rede.
O shim intercepta `addIceCandidate` e reescreve endereços em candidatos
recebidos dos tipos `host`/`srflx`; não bloqueia `RTCPeerConnection`, não filtra
eventos `icecandidate` de saída e não modifica o SDP de ofertas/respostas.
A descrição atual da UI de que bloqueia APIs WebRTC não corresponde a esse
escopo. Nesta avaliação, a opção e `privacy/webrtc_shield` são preservadas;
uma revisão funcional deve tratar separadamente script, descrição e chamadas.

A ação de conversa por número é coordenada por `MainWindowController`, que
mantém no máximo um `SendMessageToNumberDialog` modal por vez. O diálogo
reutilizável em `ui.components` coleta país, número nacional e mensagem sem
persistir destinatários. Normalização, validação E.164 e construção segura da
URL ficam em `features/browser/web/open_chat.py`; após a aceitação,
`PageController` navega diretamente para `web.whatsapp.com/send`, sem injetar
`window.prompt` nem interceptar outros prompts do WhatsApp Web.

A central nativa de doações pertence a `features.donation` e é uma página única
da pilha do `BrowserController`, ao lado da grade e das páginas de conta. O
coração da sidebar, Configurações, Sobre, bandeja e lembrete de apoio convergem
para `MainWindowController.open_donations()`; selecionar essa rota não navega
nem recria qualquer `WebView`. `DonationMethod` centraliza os cinco destinos
oficiais (GitHub Sponsors, Pix, PayPal, Wise e Ko-fi), sempre HTTPS. Pix segue o
mesmo fluxo externo dos demais, sem chave, QR code ou dados financeiros na UI.
O botão de fechar e `Esc` retornam à conta ou grade exibida antes da abertura,
sem recarregar a conversa. A página e seus cartões expõem `retranslate_ui()`
para acompanhar imediatamente a troca do catálogo sem recriar a rota.
`features.alerts.external_url` valida o esquema e o host antes de usar
`QDesktopServices` e oferece copiar o endereço quando o navegador não puder ser
aberto.

Páginas transitórias criadas para classificar novas janelas devem bloquear o
carregamento externo e ser interrompidas e destruídas assim que a URL for
entregue ao navegador padrão.

Ao remover ou desativar uma conta, preserve a captura e a limpeza dos diretórios
do perfil. A limpeza de uma conta que nunca foi ativada pode resolver os caminhos
do perfil, mas não deve criar uma `WebView`. Ao encerrar, destrua páginas antes
do `QApplication` para evitar falhas nativas.

## Persistência e dados

Existem dois mecanismos:

- `SettingsManager` usa `QSettings` para preferências simples;
- `Database` usa SQLite para a tabela de contas representada por `User`.

O campo `User.icon` preserva os SVGs existentes e também pode conter uma foto
normalizada em PNG incorporada. A representação mantém a foto e as cores do
ícone padrão ao alternar entre as duas opções, sem depender do arquivo original
escolhido pelo usuário.

O diálogo de edição mantém nome, ícone/foto e User-Agent em estado temporário.
O `SegmentedControl` alterna apenas a pré-visualização; o controlador recebe os
valores definitivos somente após `Salvar`. Cancelar, fechar ou descartar
alterações restaura implicitamente os valores persistidos, sem tocar na sessão.

Novas preferências devem entrar primeiro em uma classe semântica de
`zapzap/core/config/settings/`, com chave, tipo e valor padrão estáveis. A UI
consome propriedades desse domínio. Use `SettingsManager` diretamente apenas
em código legado ou infraestrutura ainda não migrada; não crie uma segunda
abstração dentro de uma página.

`PerformanceSettings` também é a barreira para o limite do cache HTTP do
QtWebEngine. A chave legada `performance/cache_size_max` continua expressa em
MiB, mas valores ausentes, malformados, negativos ou maiores que 2047 são
normalizados e, quando persistidos, reparados para `0`. A aplicação ao perfil
converte o valor seguro para bytes e trata `0` como gerenciamento automático do
Qt, sem permitir que uma falha nessa otimização interrompa a inicialização.
O mesmo domínio valida `performance/cache_type`, aplica
`performance/persistent_cookies` ao perfil e mantém sincronizadas a seleção
`performance/js_memory_limit_index` e a chave legada
`performance/js_memory_limit_mb`. Assim, o valor apresentado pela página de
Desempenho é o mesmo transformado em flag Chromium antes do QtWebEngine.

O mesmo domínio centraliza os perfis de renderização `Default` e
`Compatibility` como combinações explícitas de preferências booleanas. O modo
`Manual` é derivado quando os valores efetivos não correspondem exatamente a
nenhum preset; não existe marcador persistido que possa divergir dos switches.
A página aplica presets somente às opções de GPU/renderização definidas pelo
domínio, enquanto `SetupManager` continua responsável apenas por transformar
as preferências persistidas em ambiente e flags antes do QtWebEngine.

`SystemSettings` centraliza também a seleção do backend Qt/QPA em
`system/display_backend`, com os IDs estáveis `auto`, `wayland` e `xcb`.
Quando a nova chave ainda não existe, o booleano legado `system/wayland` é
migrado: `true` força Wayland e `false` passa a `auto`. A chave antiga permanece
sincronizada para compatibilidade, mas não participa da seleção após a
migração. No modo automático, `SetupManager` escolhe Wayland para uma sessão
Wayland e XCB para uma sessão X11 ou desconhecida. Windows e macOS deixam a
escolha para o Qt; no Linux, uma variável `QT_QPA_PLATFORM` externa e o
argumento legado `--wayland` têm precedência sobre a preferência persistida.

O bootstrap Flatpak continua sem definir `QT_QPA_PLATFORM`: o manifesto oferece
os sockets Wayland e `fallback-x11`, e o runtime Qt escolhe o backend dentro do
sandbox. Por isso, a escolha persistida não é exposta nesse empacotamento. Essa
exceção preserva a fronteira existente do Flatpak e evita impor pelo aplicativo
uma política que pertence ao runtime/sandbox.

Parâmetros persistidos enviados a APIs Qt são normalizados no domínio que
possui a chave e aplicados por uma fronteira estreita que trata somente aquela
operação opcional. Falha de proxy retorna `ProxyApplyResult`, conserva o proxy
Qt anterior e mantém o rascunho visível para nova tentativa. Zoom inválido volta
a `1.0`; corretor ortográfico inválido é desativado; falha do controlador de
tema usa `ForceDarkMode`; e um destino de download rejeitado tenta o diretório
padrão antes de cancelar. Esses fallbacks não envolvem o bootstrap ou a criação
de todas as contas em um único `try/except`.

Cada `WebView` guarda `last_download_directory` apenas em memória, isolado por
conta. `DownloadManager._choose_download_target` compartilha o seletor entre
"Salvar como" e "perguntar sempre"; somente uma escolha válida atualiza a
sugestão. "Salvar" e o modo automático sempre usam `system/download_path`.
A preferência `downloads/remember_last_save_as_directory` (padrão `True`)
controla a sugestão, sem persistir o diretório. Desativá-la emite um sinal do
domínio para limpar imediatamente as WebViews vivas. O filtro de eventos de
aplicação, único para todas as contas (`_WebInputFilter`, instalado só enquanto
há uma `WebView` ativa), encaminha à view dona do widget as teclas e gestos
nativos que o QtWebEngine entrega ao widget interno; ele observa
`Esc` no conteúdo web sem consumir a tecla; `close_conversation`, fechamento
para segundo plano e teardown também descartam o estado. Alternar contas sem
destruí-las preserva suas sugestões independentes. Os seletores continuam usando
as opções Qt/portal existentes, sem caminhos específicos de distribuição.

A seleção global do corretor ortográfico é uma lista de até dez códigos
estáveis em `system/spellCheckLanguages`. `DictionariesManager` descobre os
dicionários instalados, normaliza a lista, remove duplicatas e itens ausentes e
migra transparentemente o valor escalar legado `system/spellCheckLanguage`.
A chave legada não é apagada e continua sincronizada com o primeiro idioma,
preservando downgrade e `get_current_dict()`. Idiomas recentes ficam, como lista
ordenada, em `system/recentSpellCheckLanguages`.

Nos formatos em que o ZapZap gerencia os arquivos, os `.bdic` usados pelo Qt
ficam em uma única pasta gravável,
`QStandardPaths.AppDataLocation/dictionaries`. `core.config.DictionaryStore`
resolve e prepara esse caminho sem UI, rede ou WebEngine. Durante o bootstrap,
`SetupManager` copia de forma versionada, atômica e não destrutiva arquivos
regulares de caminhos legados, rejeita links e conflitos e só então publica
`QTWEBENGINE_DICTIONARIES_PATH`. Se a pasta própria não puder ser criada, o
único fallback aceito é um caminho legado real; nenhum override vazio é
publicado.

Antes de preparar esse store, o bootstrap consulta o diretório padrão definido
em `PathManager` para o formato atual. Esse diretório só é tratado como catálogo
completo quando contém um `manifest.json` de schema 1 cuja lista de nomes e
tamanhos corresponde exatamente aos `.bdic` regulares presentes. Nesse caso,
torna-se a fonte efetiva sem cópia ou download automático; o seletor escolhe
inicialmente o idioma do sistema e preserva escolhas posteriores do usuário.
Como esse catálogo pertence ao pacote, importação, remoção e o diálogo de
download não são oferecidos.

Quando o diretório padrão está ausente, vazio, sem manifesto ou diverge dele, é
considerado parcial e o bootstrap publica o store gerenciado. Arquivos válidos
de locais anteriores podem ser migrados sem alterar a origem. Depois que a
aplicação Qt existe, `SystemDictionaryProvisioner` consulta o catálogo remoto e
instala uma única vez somente a correspondência exata do locale do sistema ou
uma variante do mesmo idioma. A conclusão atualiza os perfis abertos e, se o
onboarding estiver aberto, sua lista de dicionários; até lá, um dicionário sem
relação com o idioma do sistema é usado sem ser gravado como seleção. Os demais
idiomas só são baixados por ação explícita do usuário. Falhas de rede ou
ausência de correspondência mantêm a aplicação funcional e permitem nova
tentativa em outra inicialização; não há rede antes do WebEngine.

Os pacotes oficiais não embarcam o catálogo remoto nem publicam
`QTWEBENGINE_DICTIONARIES_PATH` para uma pasta interna. AppImage e Snap deixaram
de clonar/copiar `.bdic`; o cleanup do Flatpak remove as cinco variantes de
inglês herdadas da base PyQt em `/app/qtwebengine_dictionaries`.
Todos iniciam no store gravável e provisionam apenas o idioma do sistema. A
detecção de catálogo completo permanece para compatibilidade com instalações
legadas ou pacotes de terceiros; uma origem parcial falha fechada para o modo
gerenciado.

Dentro de `features.dictionaries`, `dictionary_catalog` valida o
`manifest.json` de `rafatosta/qtwebengine_dictionaries` e mantém a enumeração da
árvore GitHub como compatibilidade enquanto o manifesto não estiver publicado.
URLs de `.bdic` são fixadas ao commit da entrada. `DictionaryService` concentra
rede Qt assíncrona, allowlist HTTPS, ETag, cache offline, limite de concorrência,
cancelamento, escrita incremental, tamanho, SHA-256/SHA Git e commit atômico.
`DictionariesManager` mantém descoberta, seleção compatível, importação,
remoção e metadados locais de proveniência. Nenhuma dessas camadas conhece
widgets. O diálogo compartilhado pertence a `ui.components` e o coordenador da
feature é responsável por mensagens, confirmações e pela atualização dos
perfis ativos. Ele não é construído quando o diretório padrão do pacote é a
fonte efetiva, evitando inclusive iniciar o serviço de catálogo e qualquer
acesso de rede nesse modo.

Não renomeie chaves persistidas sem migração. Algumas propriedades positivas
invertem chaves legadas negativas, por exemplo `keep_running_in_background`
versus `system/quit_in_close` e `donation_message_enabled` versus
`notification/donation_message`. Essa inversão pertence ao domínio, não à view.

Dados e caches seguem `QStandardPaths`. Testes substituem os diretórios XDG por
temporários; nunca devem usar o perfil real do mantenedor.

## Diagnóstico de encerramentos nativos

`core.reporting.capture.CrashSessionMonitor` mantém um marcador JSON por sessão
com ambiente sanitizado, fase e offset do faulthandler. Inicia depois da seleção
single-instance e preserva o marcador durante shutdown/fallback. Na execução
seguinte, `ReportBuilder` usa o ambiente anterior e somente o último registro
fatal dessa sessão; atribuição ausente não incorpora o histórico nem o ambiente
novo. `core.reporting.fingerprint` separa família (sinal/componente/frames) de
variante de bibliotecas carregadas. A fronteira Python não prova causa nativa.

`core.diagnostics.webengine_probe` é opt-in por variável de processo. Observa
entrada/saída de eventos/callbacks, profundidade, timers, descarte e `destroyed`
sem consultar conteúdo ou recriar páginas. O padrão não grava trace nem muda
gestos/lifecycle. As variantes A/B são selecionadas no import da WebView;
`tools/webengine_ab.py` executa o checkout com bibliotecas do Flatpak instalado,
sem configuração persistida, build ou troca de runtime. Contratos, limites e
comparações estão em [webengine-crash-investigation.md](webengine-crash-investigation.md).

## Instrumentação de memória

O benchmark em `tools/memory/` mantém seu processo coordenador limitado à
biblioteca padrão e configura a plataforma Qt antes de importar PyQt6. Cada
repetição nasce em um subprocesso novo. `MainWindowController` encaminha uma
factory opcional ao registro de contas e o modo isolado fornece `StubWebView`.
No bootstrap de produção, a factory real é resolvida depois de configurar o
ambiente, mas obrigatoriamente antes de criar `QCoreApplication`, como exige o
QtWebEngine; reinícios da interface reutilizam essa factory já resolvida.

Imports de tipos WebEngine usados somente no caminho de navegação real, como
downloads e permissões, também são tardios. Assim, todas as páginas de
Configurações podem ser construídas no benchmark sem carregar
`QtWebEngineCore`, `QtWebEngineWidgets` ou `QtWebChannel`. Métricas e limites de
interpretação estão documentados em `docs/memory-benchmark.md`.

## Configurações

O shell é registrado em `SettingsController._pages()`. Cada página segue, tanto
quanto possível, a separação:

- `model.py`: valores, opções e interfaces de domínio;
- `view.py`: widgets, layout, texto visível e acessibilidade;
- `controller.py`: sinais, persistência e efeitos.

`SettingsController._pages()` registra descritores com ID estável, rótulo
traduzido e caminho do controller. Ao abrir Configurações, o shell, a navegação
e somente a página `accounts` são construídos. Cada outra página é importada e
instanciada apenas na primeira seleção, permanece singleton durante aquela
sessão do painel e é destruída com a árvore Qt quando o painel é fechado. APIs
externas selecionam páginas pelo ID ou tipo público, nunca pelo índice físico
do `QStackedWidget`. O loader distingue módulo alvo ausente, dependência interna
ausente, classe inválida e falha do construtor; o diagnóstico mantém ID, módulo
e classe sem deixar o shell em estado parcial.

As páginas consomem composições reutilizáveis de `zapzap.ui.components`.
`SettingsCard.add_row()` cria divisores automaticamente; linhas auxiliares
podem optar por `divider=False`. Mudanças que pedem reinício usam
`SettingsPage.set_restart_required()` e a barra contextual compartilhada. A
feature decide quando exibir ou acionar esses elementos, mas sua implementação
visual permanece localizável em `ui`.

As linhas de `ui.components.settings_rows` dão ao controle o título da linha como nome acessível e a descrição (ou, sem
ela, o título) como descrição acessível, salvo quando a página já definiu
outros. Um botão com texto mantém o texto como nome, que o controle por voz
reconhece, e recebe o título como descrição; numa `SettingsPathRow` o nome vai
para o campo, e o botão também recebe o título como descrição.

Ao criar uma página:

1. crie o pacote `pages/<nome>/` com `model`, `view`, `controller` e
   `__init__.py`;
2. registre o controlador em `SettingsController._pages()`;
3. inclua o pacote em `pyproject.toml`;
4. use componentes existentes, paleta Qt e `Typography`;
5. adicione nomes acessíveis e teste de UI;
6. atualize os inventários desta documentação.

## Notificações e ativação

`NotificationService` é a fachada. Ele aplica preferências globais e por conta e
seleciona um backend:

| Ambiente | Backend |
|---|---|
| Flatpak/Linux | XDG Desktop Portal |
| Linux fora do Flatpak | `org.freedesktop.Notifications` |
| Windows | backend Windows |
| macOS | backend macOS |

O clique em qualquer notificação passa por `account_activation.activate_account`:
é o único ponto que localiza a janela principal, a apresenta (no Linux com
`window_activation.activate_window` e o token de ativação recebido) e seleciona
a conta pelo `User.id`. Os backends não consultam a janela nem o navegador.

No macOS, o backend Qt é o padrão. A ponte nativa só é inicializada quando o
processo recebe `ZAPZAP_EXPERIMENTAL_NATIVE_NOTIFICATIONS=1`; variável ausente ou
outro valor mantém Qt, sem carregar a biblioteca nem instalar o delegate
nativo. Aceitação por UserNotifications ainda não comprova entrega visível em
todas as instalações e não deve alterar o caminho normal de notificações.

Com esse opt-in experimental em macOS 12 ou posterior, o backend usa
`macos_native_notifications.py` e a
biblioteca `libZapZapNotifications.dylib`, compilada de `macos_notifications.m`,
para chamar UserNotifications e Intents públicos dentro da identidade existente
do aplicativo. O conteúdo de comunicação recebe a imagem fornecida pelo
WebEngine. Não há doação de interação à Siri, busca de contatos, leitura de
perfis ou download de fotos pelo backend. Se a decoração falhar, uma única
tentativa usa anexo PNG; falha nativa ou biblioteca ausente usa o backend Qt,
incluindo o overload `QIcon` em vez do símbolo genérico Information.

Cada pedido mantém sua própria notificação WebEngine e conta. Um watchdog de
cinco segundos limita pedidos sem resposta; a aceitação troca esse prazo pelo
timeout de exibição existente de quatro segundos. Fechamento, clique e shutdown
retiram somente os IDs desse backend; limpeza nativa no thread principal é
imediata para não depender de outra iteração após `aboutToQuit`. PNGs temporários
usam diretório 0700/arquivo 0600 e são removidos ao concluir a submissão ou
cancelar. Esconder nomes também esconde fotos e metadados de grupo. Som continua
vindo da página, sem duplicação nativa ou mudança nas regras de mute.

`group_name`, `group_icon` e `sender_name` são entradas opcionais explícitas do
backend. O presenter atual fornece apenas `QWebEngineNotification.icon()`;
não existe descoberta ou pareamento automático de remetente/grupo neste fluxo.
O badge Web padrão representa aplicativo/categoria e não é tratado como foto
de grupo. Uma integração futura deve provar as duas identidades e imagens, sem
inferência pelo texto da mensagem. A aparência de comunicação é decidida pelo
macOS e exige validação gráfica real; aceitação do pedido não prova aparência.

As integrações D-Bus usam exclusivamente `PyQt6.QtDBus`: o backend Portal e o
backend Freedesktop compartilham o event loop do Qt e não dependem de
`dbus-python` nem de um adaptador GLib adicional. No backend Freedesktop, os
hints preservam o mapa `a{sv}` e seus tipos de protocolo, inclusive `urgency`
como `BYTE`.

Nenhuma falha de backend pode ser silenciosa. No backend Freedesktop, a
`DBusConnection` registra um aviso em cada saída antecipada da inicialização
(sem bus de sessão, `org.freedesktop.Notifications` não registrado, falha ao
assinar os sinais) e ao ficar indisponível em tempo de execução (`Notify` ou
`CloseNotification` lançando exceção, devolvendo erro ou resposta sem id). O
aviso de indisponibilidade é emitido apenas na transição disponível para
indisponível, para que falhas repetidas não inundem o log; a reconexão
preguiçosa em `notify()` continua tentando reinicializar. Quando nenhum backend
resta, `NotificationService` também avisa antes de desabilitar as notificações
da sessão. O som da notificação vem do áudio da página do WhatsApp Web, não do
backend, então sem esses avisos a ausência de balões parecia um problema do
desktop.

Fechamento de uma notificação WebEngine e encerramento do app devem retirar a
notificação nativa de forma idempotente. A ativação pode carregar tokens Portal
ou Wayland e dados de inicialização X11. Mudanças nessa área precisam ser
testadas no backend afetado e, para foco/cursor/compositor, em uma sessão gráfica
real; `offscreen` não comprova comportamento do compositor.

O `SysTrayManager` também encaminha o contador agregado para
`QApplication.setBadgeNumber()` quando a API está disponível. A mesma chave
`system/notificationCounter` controla os contadores da bandeja e da barra de
tarefas/dock; zero limpa o badge. A visibilidade da bandeja não condiciona o
badge nativo. Qt decide o suporte da plataforma, sem backend D-Bus adicional.

## Tema, componentes e internacionalização

`ThemeManager` mantém o tema efetivo, a `QPalette` e observadores. Controles
básicos devem partir de `zapzap/ui/primitives`; composições reutilizáveis ficam
em `zapzap/ui/components`. Ambos usam cores semânticas da paleta e `Typography`,
evitando uma segunda linguagem visual. QSS pode sobrescrever fontes: quando
necessário, aplique `setFont()` depois de `setStyleSheet()`.

O controlador de tema do WhatsApp só sinaliza prontidão depois de encontrar
o contexto React e aplicar o tema, independentemente da ordem de conexão do
WebChannel. `PageController` continua consultando o controlador durante o
fallback e desativa `ForceDarkMode` somente após uma aplicação nativa bem-sucedida.
Inicialização pendente não conta como sucesso; falhas preservam o fallback.
Essa transição afeta apenas o perfil da conta e não exige outra recarga.

Uma classe visual não deve ser escondida dentro de uma feature apenas porque
seu primeiro consumidor surgiu ali. Views completas podem continuar próximas
da feature, mas widgets e diálogos reutilizados por fluxos diferentes devem ser
promovidos para `ui.components`. Modelos, controladores, persistência e efeitos
continuam na feature ou no domínio responsável.

`SegmentedControl` é o seletor exclusivo reutilizável para duas ou mais opções.
Ele mantém valores estáveis separados dos rótulos traduzidos, usa um único foco
de teclado e expõe estados nativos de botão para acessibilidade. A página de
contas apenas mapeia `enabled` e `disabled` para `User.enable`; persistência e
efeitos de sessão permanecem no fluxo existente do `CardUserController`.

`CheckBox` continua herdando de `QCheckBox`, preservando sinais, tri-state,
atalhos, clique no texto e papel acessível nativos. Sua API visual usa os enums
`CheckBoxVariant` (`CLASSIC`, `SURFACE`, `SOFT`), `CheckBoxSize` e
`CheckBoxTone`; caixa, checkmark, estado parcial e foco são vetoriais e pintados
em pixels lógicos a partir da `QPalette`.

Ações marcáveis em `QMenu` continuam sendo `QAction`, preservando a semântica
nativa de menu. O tema representa ações não exclusivas com a mesma geometria
do `CheckBox` pequeno e ações exclusivas como radio buttons; os dois casos não
devem ser substituídos por `QWidgetAction`.

Texto visível usa `gettext`. IDs persistidos de seletores ficam em `itemData` e
`currentData`; somente o rótulo é traduzido. Ao alterar texto:

1. atualize extração/catálogos;
2. preserve placeholders, URLs e atalhos;
3. valide arquivos PO com `msgfmt --check --check-format`;
4. gere os `.mo` empacotados.

Seletores de dicionário seguem o mesmo contrato: `DictionaryOption.code`
preserva exatamente o basename técnico do `.bdic`, enquanto `label` apresenta
o nome legível e ordenável. Associações conhecidas corrigem nomes fora do
padrão de locale; dicionários personalizados desconhecidos permanecem visíveis
pelo basename original.

O menu de contexto do navegador expõe somente a ativação do corretor e a ação
`Idiomas…`; ele não cria uma ação por dicionário. A view reutilizável
`SpellcheckLanguagePickerDialog`, em `ui.components`, mantém pesquisa, chips,
recentes e checkboxes em estado temporário. A feature `dictionaries` coordena a
persistência somente após `Aplicar`, e tanto o navegador quanto a página
`Language and Download` abrem esse mesmo fluxo.

O gerenciamento de arquivos usa um segundo diálogo reutilizável,
`DictionaryManagerDialog`, aberto sob demanda tanto pela página quanto pela ação
do seletor. Construir a página de Configurações não cria o serviço de rede. O
diálogo apresenta instalados mesmo sem catálogo, pesquisa sem acentos, filtros,
progresso, importação e acesso ao seletor transacional existente; instalar ou
remover arquivo tem efeito imediato, enquanto a seleção só persiste em
`Aplicar`.

## Funcionalidades transversais

| Área | Responsabilidade principal |
|---|---|
| `accounts` | entidade e persistência de contas |
| `alerts` | diálogos, abertura HTTPS externa e feedback compartilhados |
| `browser` | perfis, páginas, sidebar, scripts e navegação |
| `customizations` | CSS, JavaScript e extensões por escopo |
| `dictionaries` | descoberta, seleção global/migração e instalação de dicionários WebEngine |
| `donation` | lembrete, métodos oficiais e página nativa de apoio |
| `downloads` | destino, nome seguro e diálogo de progresso |
| `initial_setup` | onboarding e persistência das escolhas iniciais |
| `notifications` | fachada, backends e ativação da janela |
| `permissions` | permissões WebEngine por conta |
| `settings` | navegação e edição das preferências |
| `shortcuts` | catálogo e diálogo de atalhos |
| `startup` | inicialização automática por plataforma |
| `tray` | ícone, menu, contador, acesso à grade de contas e vínculo com a janela |

## Verificação passiva de versão

`core.update_checker` mantém separadas três responsabilidades: comparação de
versões numéricas, política de ambiente e parsing da fonte remota. A fonte atual
é `https://api.github.com/repos/rafatosta/zapzap/releases/latest`; drafts,
prereleases e tags não numéricas são rejeitados mesmo que a resposta remota
mude. A chamada usa `QNetworkAccessManager`, timeout de cinco segundos, nenhum
retry e nenhum identificador de instalação.

`UpdateInfo` também transporta a data de publicação e a URL de notas. A URL é
aceita somente quando usa HTTPS no caminho de releases de
`github.com/rafatosta/zapzap`; metadados opcionais inválidos são omitidos sem
descartar uma versão estável válida. `ui.components.UpdateAvailablePopover`
apresenta esses dados sem conhecer rede ou política. “Notas da versão” abre a
release validada e “Baixar” abre `https://rtosta.com/zapzap/#download`.
No hover, o painel usa uma janela `Qt.Tool` mostrada sem ativação; não use
`Qt.Popup` nesse caminho, pois a captura do mouse alterna `enter/leave` no botão
e faz o painel piscar.

A política exige simultaneamente canal `Official`, provedor `GitHub Actions`,
repositório `rafatosta/zapzap` e um destes valores reais de `BUILD_PACKAGING`:
`DEB`, `macOS`, `Windows x86_64 (exe)` ou `Windows arm64 (exe)`. `AppImage`,
`Copr`, `Flatpak`, `Python Package (whl)`, `RPM`, `Snap`, builds comunitários,
customizados e checkouts sem `BuildInfo.py` não fazem request. Assim, formatos
com atualização própria ou gerenciada externamente não recebem um aviso
upstream conflitante.

## Empacotamento multiplataforma

O builder macOS compila a ponte Objective-C em `build/native/` com o SDK local
e deployment target 12.0. `macos/ZapZap.spec` deriva caminhos da raiz do checkout,
inclui a dylib como binário e mantém traduções, assets e scripts WebEngine. O
Info.plist conserva a identidade `ZapZap` e declara `NSUserActivityTypes` com
`INSendMessageIntent`. Wheels/checkouts sem a biblioteca usam o fallback Qt;
nenhum binário local é versionado. As arquiteturas ARM64/x86_64 são compiladas
nos respectivos runners nativos, sem bibliotecas privadas do Qt.

O workflow de Windows produz executáveis nativos em uma matriz com `x86_64` e
`arm64`. Cada arquitetura usa um runner e um Python da mesma arquitetura; o
script PowerShell verifica essa correspondência antes do PyInstaller e inclui a
arquitetura no nome final do artefato.

## Mapa do repositório

| Caminho | Conteúdo |
|---|---|
| `CHANGELOG.md` | fonte obrigatória de todas as mudanças e adições do projeto |
| `zapzap/` | código Python distribuído e catálogos `.mo` de runtime |
| `tests/` | testes `unittest`, fixture Qt e verificações estáticas |
| `docs/` | documentação técnica e contratos de manutenção |
| `po/` | fontes gettext (`.po`, `.pot`, POTFILES e LINGUAS) |
| `share/` | desktop entry, ícone, metadados AppStream e screenshots |
| `tools/` | manifesto/runner Flatpak e gerenciador de traduções |
| `.github/packaging/` | scripts e arquivos de build por formato |
| `.github/workflows/` | qualidade, builds, pré-release e publicação |
| `pyproject.toml` | metadados, dependências, entry point e pacotes |
| `run.py` | entrada conveniente para execução pelo checkout |
| `requirements.txt` | dependências usadas por fluxos legados/auxiliares |

Diretórios como `build/`, `.flatpak-builder/`, `__pycache__/` e metadados de
empacotamento gerados não são fontes. Não documente nem edite seus conteúdos
como se fizessem parte da arquitetura.

## Inventário de pacotes distribuídos

Este bloco é verificado automaticamente contra
`tool.setuptools.packages`. Mantenha-o ordenado.

<!-- structure-check:packages:start -->
- `zapzap`
- `zapzap.app`
- `zapzap.assets`
- `zapzap.assets.icons`
- `zapzap.assets.themes`
- `zapzap.core`
- `zapzap.core.config`
- `zapzap.core.config.settings`
- `zapzap.core.diagnostics`
- `zapzap.core.environment`
- `zapzap.core.i18n`
- `zapzap.core.platform`
- `zapzap.core.reporting`
- `zapzap.core.theme`
- `zapzap.features`
- `zapzap.features.accounts`
- `zapzap.features.accounts.domain`
- `zapzap.features.alerts`
- `zapzap.features.browser`
- `zapzap.features.browser.shell`
- `zapzap.features.browser.web`
- `zapzap.features.customizations`
- `zapzap.features.dictionaries`
- `zapzap.features.donation`
- `zapzap.features.downloads`
- `zapzap.features.downloads.ui`
- `zapzap.features.initial_setup`
- `zapzap.features.notifications`
- `zapzap.features.permissions`
- `zapzap.features.reporting`
- `zapzap.features.settings`
- `zapzap.features.settings.pages`
- `zapzap.features.settings.pages.about`
- `zapzap.features.settings.pages.accounts`
- `zapzap.features.settings.pages.advanced_customizations`
- `zapzap.features.settings.pages.appearance`
- `zapzap.features.settings.pages.debugging`
- `zapzap.features.settings.pages.language_downloads`
- `zapzap.features.settings.pages.network_privacy`
- `zapzap.features.settings.pages.notifications`
- `zapzap.features.settings.pages.performance_experimental`
- `zapzap.features.settings.pages.permissions`
- `zapzap.features.settings.pages.system_startup`
- `zapzap.features.settings.shell`
- `zapzap.features.shortcuts`
- `zapzap.features.startup`
- `zapzap.features.tray`
- `zapzap.ui`
- `zapzap.ui.components`
- `zapzap.ui.primitives`
<!-- structure-check:packages:end -->

O diagnóstico mantém a mesma divisão: `CrashDumpHandler` gera artefatos locais,
`CrashSessionMonitor` atribui evidência à sessão anterior, `ReportBuilder`
minimiza/sanitiza e `ReportMarkdownFormatter` apresenta o documento canônico.
`WebEngineProbe.technical` reutiliza o trace opt-in para operações de downloads,
configurações, contas, página, colagem sem formatação e notificações, com
vocabulário fechado sem identidade de conta. Consulte a matriz e os limites em
[reporting.md](reporting.md#auditoria-de-diagnóstico--ciclo-751).
