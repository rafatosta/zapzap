# Validações manuais

Roteiros que os testes automáticos não cobrem: foco, compositor, portal,
aparência real e o WhatsApp Web remoto. Leia só a seção da área alterada,
quando a mudança exigir validação gráfica. Use sempre perfil XDG descartável,
contas de teste e nenhuma credencial real; `offscreen` não substitui nada
daqui.

## Downloads

Use arquivos de teste sem dados sensíveis e valide cada modo em uma sessão
gráfica real.

1. Em **Comportamento de download**, mantenha o modo de janela e confirme que o diálogo
   Salvar/Abrir/Mais continua sendo exibido.
2. Selecione o modo automático, baixe um arquivo e confirme que ele vai para a
   pasta configurada sem diálogo; ao iniciar, o menu de downloads deve abrir e
   fechar sozinho após cinco segundos.
3. Durante um download, confirme que os dois botões de downloads reduzem o
   ícone e exibem a porcentagem no canto inferior direito. Com dois downloads
   de tamanhos diferentes, confirme que a porcentagem é ponderada pelo total de
   bytes e não pela quantidade de arquivos. Ao terminar a fila ativa, confirme
   o breve efeito de conclusão e o retorno do ícone ao tamanho normal.
4. Abra o menu manualmente pelos botões da barra lateral e da barra de menus e
   confirme que ele não fecha por temporizador, mas fecha ao clicar fora.
5. Selecione **perguntar sempre**, faça um download e confirme que o seletor de
   arquivo aparece para cada download e que cancelar não inicia a transferência.
6. Teste separadamente **abrir PDFs automaticamente** e **abrir imagens
   automaticamente**. Com apenas uma opção ativa, o outro tipo deve permanecer
   fechado. Renomeie um PDF válido para extensão executável, use conteúdo de
   texto com extensão de imagem e teste SVG: nenhum deles deve abrir
   automaticamente. ZIP, texto e outros tipos também devem permanecer fechados.
7. Em cada item do histórico, clique no nome para abrir o arquivo e use o ícone
   de pasta exibido no hover para abrir a pasta. Valide também limpar histórico
   e abrir a pasta de downloads.
8. Troque o idioma da interface e confirme a tradução do menu e dos novos
   controles de download.
9. Inicie sete downloads do WhatsApp após permitir downloads múltiplos.
   Confirme que no máximo seis ficam ativos no ZapZap inteiro, o excedente
   aparece como **Na fila** e inicia automaticamente quando uma vaga é liberada.
   Com várias contas do WhatsApp abertas, confirme que todas compartilham o
   mesmo limite de seis.
10. Sem decisão salva, faça um primeiro download do WhatsApp e confirme que ele
    segue normalmente. Depois faça novos pedidos, inclusive esperando mais de
    dez segundos entre eles: cada pedido posterior deve pedir permissão enquanto
    a decisão permanecer em **perguntar**. Teste **permitir uma vez**, confirme
    que o pedido seguinte volta a perguntar, depois teste **permitir sempre** e
    **bloquear**; por fim use Configurações para limpar a decisão lembrada.
11. Durante um download, confira o ícone de tipo de arquivo fornecido pelo
    sistema, a barra de progresso, o percentual, a velocidade instantânea e a
    estimativa de tempo restante. A velocidade deve permanecer estável o bastante
    para leitura, sem saltos extremos a cada atualização. Pause e retome. Force uma
    interrupção de rede e confirme **Interrompido**; quando Qt indicar que o item é
    retomável, **Retomar** deve continuar a mesma solicitação. Cancele outro
    item e confirme o estado visual **Cancelado** sem animação de sucesso.
12. Teste nomes recebidos como `../../arquivo.pdf`, separadores Windows,
    caracteres de controle e nomes reservados; o destino final deve permanecer
    dentro da pasta escolhida. Crie também um link simbólico no destino apontando
    para fora e confirme que o alvo é rejeitado.
13. Feche o diálogo padrão sem salvar e cancele o seletor de destino antes de a
    transferência começar; nenhum desses pedidos deve aparecer como
    **Cancelado**. Cancele depois uma transferência realmente iniciada e
    confirme que ela permanece na posição original da lista.
14. Baixe um arquivo com nome longo e confirme a elisão no meio, mantendo a
    extensão visível. No botão de downloads não deve aparecer percentual:
    quando a estimativa restante for superior a cinco segundos, confirme um
    anel circular proporcional ao progresso ao redor do ícone. Quando restarem
    cinco segundos ou menos, o anel deve desaparecer sem redimensionar o botão.
15. Abra o menu de downloads pelos botões da barra lateral e da barra de menu.
    Confirme que ele funciona como um menu suspenso compacto e mostra somente
    os cinco itens mais recentes. Passe o ponteiro sobre uma linha e confirme
    que aparecem à direita os ícones de mostrar na pasta e, para itens
    concluídos, excluir o arquivo do disco. Durante um download ativo, confirme
    que aparece um botão **X** à direita e que ele cancela a transferência,
    movendo o item para o estado **Cancelado**. Clique com o botão direito em
    itens ativos/concluídos e confirme as ações contextuais apropriadas:
    pausar/retomar/cancelar, mostrar na pasta, excluir o arquivo e remover
    somente do histórico. O botão inferior deve abrir **Todo o
    histórico de downloads** em uma janela maior, mas ainda compacta, com
    rolagem vertical e histórico ampliado. No rodapé dessa janela confirme três
    controles apenas por ícone: limpar histórico, abrir a pasta de downloads e
    abrir diretamente as configurações de download. O último deve usar um ícone
    de engrenagem, não um símbolo semelhante a sol. Teste tema
    claro, escuro e automático; ambos devem seguir a paleta Qt sem áreas
    ilegíveis. Em Linux, valide pelo menos uma sessão X11 e uma Wayland quando
    disponíveis.
16. Em Linux, Windows e macOS, baixe pelo menos PDF, imagem, arquivo compactado
    e um tipo genérico. Compare com o gerenciador de arquivos do sistema:
    ZapZap deve usar primeiro o ícone MIME do tema de ícones do sistema,
    inclusive para PDF e imagens, sem gerar miniatura do conteúdo. Para um item
    ainda em fila, aceite fallback genérico apenas
    quando a plataforma não fornecer um ícone específico para a extensão.

### Memória de Salvar como

Em execução nativa/RPM, AppImage e Flatpak com portal, habilite a opção de
lembrar pasta e escolha uma pasta diferente da configurada. Repita Salvar como
e confirme a sugestão; use Salvar e modo automático e confirme a pasta padrão.
Repita em duas contas, cancele o seletor e desabilite/reabilite a opção: a memória
deve permanecer isolada, cancelamento não deve alterá-la e desativação deve
apagá-la imediatamente. Teste também perguntar sempre, Esc no conteúdo web,
fechar a janela para a bandeja e desativar/reativar uma conta. Reabrir um contexto
encerrado não deve restaurar a sugestão. O portal pode controlar a pasta
efetivamente apresentada; mocks não comprovam esse comportamento.

## Tema do WhatsApp

Em sessão gráfica, valide a recuperação de um fallback já ativo para o tema
nativo. Compare caudas das mensagens, fundo da conversa e imagens antes/depois;
cores calculadas pelo DOM não comprovam o resultado da inversão do Chromium.
Confirme que não ocorre outra recarga ao liberar o fallback e que a outra
conta mantém sua aparência.

## Barra de título nativa

Use uma sessão gráfica real, pois o modo `offscreen` não desenha a decoração
fornecida pelo compositor/plataforma.

1. Com **Usar decoração personalizada** desativado, selecione o tema **Escuro**
   e confirme que a barra de título nativa acompanha o fundo escuro do ZapZap
   quando a versão instalada do Qt oferece suporte ao override de esquema de cor.
2. Selecione **Claro** e confirme o retorno da decoração nativa clara.
3. Selecione **Automático** e confirme que a decoração volta a seguir o esquema
   claro/escuro do desktop, sem ficar presa ao último override explícito.
4. Em uma distribuição com Qt antigo sem `setColorScheme`, confirme que a
   aplicação continua abrindo normalmente; nesse caso a decoração nativa pode
   continuar sendo controlada exclusivamente pelo compositor.
5. Em GNOME/Pardus com decoração server-side, aceite que o compositor pode
   ignorar o hint mesmo em Qt novo e manter a barra no tema do sistema. Isso não
   deve ativar decoração personalizada, janela frameless ou botões próprios.

## Atalho de downloads

1. Com a janela principal ativa, pressione **Ctrl+J** e confirme que a janela
   completa de histórico de downloads é aberta, não apenas o menu compacto.
2. Abra o menu **Exibir** e confirme que **Downloads** aparece com **Ctrl+J**.
3. Confirme que nenhum atalho existente mudou e que clicar nos botões de
   downloads continua usando o fluxo normal.

## Colagem sem formatação

Use uma conversa de teste e uma sessão gráfica real.

1. Copie várias células de uma planilha no Excel ou LibreOffice Calc e use
   **Ctrl+Shift+V** no campo de mensagem do WhatsApp Web. No macOS, use
   **Cmd+Shift+V**. Confirme que o conteúdo entra como texto, sem ser convertido
   em imagem ou preservar a formatação rica da planilha. O atalho usa apenas a
   representação textual do clipboard e insere esse texto no editor focado.
2. Repita a mesma cópia com **Ctrl+V** e confirme que o comportamento normal do
   WhatsApp Web permanece inalterado.
3. Repita com texto rico/HTML copiado de um navegador ou editor e confirme que o
   atalho sem formatação usa apenas a apresentação textual compatível com o
   campo de mensagem.

## Colagem de imagens

Use uma sessão gráfica real, de preferência Wayland, e imagens sem dados
sensíveis.

1. Use **Copiar imagem** em Chrome/Chromium, Brave ou Vivaldi e cole com
   **Ctrl+V** em uma conversa de teste; a prévia de anexo do WhatsApp deve
   abrir com a imagem uma única vez. Repita pelo item **Colar** do menu de
   contexto e com uma captura de tela copiada pela ferramenta do compositor.
2. Copie um arquivo de imagem no gerenciador de arquivos e cole; o
   comportamento nativo deve continuar anexando o arquivo.
3. Copie células do LibreOffice Calc e cole com **Ctrl+V**; o comportamento
   normal do WhatsApp Web deve permanecer inalterado.
4. Alterne o foco entre o ZapZap e outra janela várias vezes e confirme, por
   exemplo com `wl-paste --watch` ou um gerenciador de clipboard, que o ZapZap
   não escreve no clipboard em nenhum momento.

## Arquivos arrastados no Flatpak

Use o Flatpak numa sessão gráfica real e um arquivo de teste numa pasta que o
ZapZap não enxerga, como `/var/tmp`. Confira com
`flatpak info --file-access=/var/tmp/arquivo com.rtosta.zapzap`, que deve
responder `hidden`.

1. Arraste o arquivo do Dolphin para uma conversa aberta: a sobreposição e a
   prévia do WhatsApp devem abrir com o arquivo inteiro, sem o erro de arquivo
   vazio.
2. Repita com um arquivo de `~/Documents`, que o Flatpak compartilha: o
   comportamento deve ser o mesmo.
3. Arraste vários arquivos de uma vez da pasta não compartilhada: todos devem
   aparecer na prévia.
4. Se houver um gerenciador de arquivos sem suporte ao portal de documentos,
   arraste dele o mesmo arquivo: o arraste deve ser recusado e o aviso deve
   aparecer uma única vez.

## Mute global

1. Com o som aberto, confirme que tray, botão da barra superior e botão da
   sidebar exibem **Mute/Sessize al** e o mesmo ícone de som aberto.
2. Acione qualquer um deles e confirme que os três pontos passam para
   **Unmute/Sesliye al**, mensagens, chamadas/toques e mídia das contas abertas
   ficam sem áudio, mas as notificações continuam aparecendo.
3. Com duas contas e uma janela interna de chamada/popup, alterne entre contas e
   confirme que todas permanecem mudas; abra uma nova página/popup depois do
   mute e confirme que ela nasce muda.
4. Reinicie o ZapZap e confirme que o estado de mute persiste. Desative o mute e
   confirme que a preferência anterior de som de notificações volta a valer sem
   ter sido alterada.

## Não Perturbe

Exige sessão gráfica real (KDE Plasma ou GNOME); `offscreen` não prova nada
aqui.

1. Com **Respeitar Não perturbe** ligado e o Não Perturbe do desktop ativo,
   envie uma mensagem à conta com a janela sem foco: não deve haver toque.
2. No mesmo estado, reproduza um áudio de voz e um vídeo e receba uma chamada:
   voz, vídeo e toque de chamada devem tocar normalmente.
3. Desative o Não Perturbe sem reiniciar: o toque volta na mensagem seguinte.
4. Desligue a opção com o Não Perturbe ativo: o toque volta imediatamente.
5. No GNOME, confirme se o portal expõe `show-banners`; se não expuser, a
   detecção não funciona ali (não verificado).

## Proxy estrito

Use um perfil XDG descartável e nunca credenciais reais. Estes cenários
confirmam comportamento observável, não uma alegação de ausência absoluta de
vazamentos.

### Proxy indisponível no startup

1. Configure um proxy HTTP ou SOCKS5 em `127.0.0.1` e uma porta sem serviço.
2. Ative **Strict proxy isolation**, aplique e reinicie o ZapZap.
3. Confirme nos diagnósticos que
   `--force-webrtc-ip-handling-policy=disable_non_proxied_udp` está presente.
4. Confirme que o WhatsApp Web falha ao conectar e que as chaves `proxy/*` não
   mudam para `NoProxy`.

### Proxy interrompido durante a sessão

1. Inicie um proxy local de teste e abra o ZapZap por ele.
2. Interrompa o proxy e provoque uma nova conexão ou recarregamento.
3. Confirme a falha de conexão e a ausência de troca automática para uma
   conexão direta.

### WebRTC

Com proxy HTTP/SOCKS5 explícito e modo estrito ativos após reinício, confirme a
flag nativa nos diagnósticos. Se houver captura de tráfego disponível, verifique
que o Chromium não cria UDP WebRTC não proxyficado. Desative separadamente o
WebRTC Shield legado para confirmar que a política nativa não depende do script
`webrtc_shield.js`. Repita com proxy do sistema e confirme que a UI não promete
isolamento estrito e que a flag não é aplicada.

## Senha do proxy não lembrada

Use um proxy HTTP ou SOCKS5 de teste com usuário e senha. Para conferir o
arquivo de configurações sem expor a senha, procure só o nome da chave, por
exemplo com `grep -c '^password=' ~/.var/app/com.rtosta.zapzap/config/ZapZap/ZapZap.conf`
no Flatpak.

1. Configure o proxy com usuário e senha, desligue **Remember password** e
   aplique: a chave `password` some da seção `[proxy]`, e o WhatsApp Web
   continua carregando pelo proxy.
2. Reinicie o ZapZap: antes da janela, um diálogo pede a senha do usuário para
   o servidor. Informe-a: todas as contas carregam pelo proxy sem outro pedido.
3. Reinicie e escolha **Skip**: o ZapZap abre sem a senha, a página mostra
   `ERR_TOO_MANY_RETRIES` e o proxy recebe novas tentativas a cada 5 s. Informe
   a senha nas configurações, aplique e recarregue: o WhatsApp Web volta a
   carregar.
4. Com início em segundo plano, confirme que o diálogo aparece no startup.
5. Ligue **Remember password** de novo e aplique: a chave volta, e o próximo
   startup não pede a senha.

## Credenciais recusadas pelo proxy

Use um proxy HTTP de teste que exija usuário e senha e registre as tentativas.

1. Configure o proxy com o usuário e uma senha errada, aplique e recarregue: a página de erro do Chromium mostra `ERR_TOO_MANY_RETRIES` e o
   aviso de credenciais recusadas aparece.
2. Confirme no registro do proxy um único grupo de tentativas, sem novos grupos
   a cada 5 s.
3. Corrija a senha, aplique e recarregue: o WhatsApp Web carrega.
4. Desligue o proxy de teste sem mudar as configurações e recarregue: a página
   volta a tentar a cada 5 s, como em qualquer falha de rede.

## Bandeja do sistema

1. Em Windows/macOS ou em um backend Linux que entregue `Trigger`, clique uma
   vez com o botão principal e confirme que a janela alterna entre visível e
   oculta; clique com o botão direito/contexto e confirme o menu.
2. Em GNOME com AppIndicator/StatusNotifier, confirme primeiro o comportamento
   imposto pelo shell. O menu pode abrir tanto no clique principal quanto no
   contexto sem que o aplicativo receba esses eventos.
3. Nesse backend Linux, faça a ação de ativação fornecida pelo shell
   (normalmente duplo clique). Quando ela chegar como `Trigger` ou
   `DoubleClick`, ZapZap deve alternar a janela e não abrir um segundo `QMenu`.
4. Confirme que abrir o menu nativo não deixa o cursor do painel em estado de
   carregamento por causa de um segundo popup criado pelo aplicativo.
5. Escolha **Contas** no menu e confirme que a janela é restaurada, recebe foco
   e mostra a grade nativa com as contas disponíveis.

## Bloqueio do WhatsApp Web

Use contas de teste e uma sessão gráfica real; `offscreen` confirma a sequência
Qt, mas não o foco do compositor nem a reação de uma versão remota do WhatsApp
Web.

1. Com o bloqueio ainda não configurado, clique no cadeado da sidebar e confirme
   que o WhatsApp Web abre o próprio fluxo de configuração, sem tela do ZapZap.
2. Conclua a configuração dentro do WhatsApp Web e clique novamente; confirme
   que somente a conta selecionada é bloqueada.
3. Com duas contas, alterne entre elas e repita o clique, verificando que a conta
   em segundo plano não recebe a ação.
4. Repita durante carregamento, após desativar uma conta e depois de reconstruir
   a interface; confirme ausência de travamento, ação duplicada ou referência à
   página anterior.
5. Confirme também o atalho digitado diretamente dentro do WhatsApp Web e os
   modos de janela nativa e CSR em cada plataforma mantida.

## Dicionários

Use uma sessão gráfica real e diretórios XDG temporários; `offscreen` valida a
UI e as fronteiras, mas não comprova que o processo Chromium recarrega arquivos
durante a execução.

1. Inicie com um diretório padrão cujo `manifest.json` corresponda exatamente
   aos nomes e tamanhos dos `.bdic`. Confirme que
   `QTWEBENGINE_DICTIONARIES_PATH` permanece nesse diretório, sem cópia, rede ou
   ações de gerenciamento. Em um perfil limpo, confirme a seleção inicial do
   idioma do sistema e que uma escolha manual posterior é preservada.
2. Abra **Gerenciar dicionários**, instale um idioma e selecione-o em
   **Idiomas ativos**. Em um campo editável real do WhatsApp Web, confirme a
   disponibilidade da correção e a atualização dos perfis já abertos.
3. Cancele um download grande e confirme que não existe `.bdic` final/parcial;
   repita com a rede indisponível e confirme que instalados e cache continuam
   visíveis.
4. Remova um idioma não ativo e, separadamente, o último idioma ativo. Confirme
   a pergunta reforçada, a desativação explícita e o comportamento do WebEngine.
5. Reinicie e confirme persistência, migração idempotente e ausência de
   alteração na pasta legada. Repita nos formatos/plataformas mantidos antes de
   retirar qualquer semente embarcada.
6. Repita com o diretório padrão ausente, vazio e com cinco `.bdic` mas sem
   manifesto. Confirme em todos esses casos o uso do store gerenciado, a ação
   **Gerenciar** visível e um único download automático para o locale do sistema
   (ou uma variante do mesmo idioma), nunca para um idioma sem relação. Os
   demais só podem ser instalados manualmente. Reinicie, remova voluntariamente
   o idioma provisionado e confirme que ele não é baixado de novo em silêncio.
   Em um perfil limpo com apenas as variantes de inglês, confirme que o
   onboarding passa a exibir o idioma do sistema quando o download termina e
   que concluir antes do download não grava o inglês como escolha; uma escolha
   feita no seletor antes do download deve ser mantida.
7. Nos artefatos oficiais de AppImage, Snap e Flatpak, confirme que nenhum
   `.bdic` ou `QTWEBENGINE_DICTIONARIES_PATH` interno é instalado/configurado,
   que **Gerenciar** aparece e que o idioma do sistema é salvo exclusivamente
   no store gravável. No Flatpak, confirme também que o cleanup retirou o
   diretório herdado da base PyQt do artefato final.

Se o Chromium falhar com `sandbox_host_linux.cc ... Operation not permitted`,
repita fora do sandbox e registre a limitação; não considere esse cenário como
validação do spellchecker em runtime.

## Backend Freedesktop indisponível

Use um perfil XDG descartável. O objetivo é confirmar que a ausência de balões
deixa rastro no log em vez de parecer um problema do desktop; o som continua
vindo da página do WhatsApp Web e não prova nada sobre o backend.

### Sem bus de sessão

1. Fora do Flatpak, inicie o ZapZap com `DBUS_SESSION_BUS_ADDRESS` apontando
   para um socket inexistente, por exemplo `unix:path=/nonexistent`.
2. Confirme no log um aviso do backend Freedesktop dizendo que não há conexão
   com o bus de sessão e um aviso de `NotificationService` dizendo que as
   notificações foram desabilitadas para a sessão.
3. Confirme que o app continua utilizável e que nenhuma outra exceção aparece.

### Daemon reiniciado durante a sessão

1. Em uma sessão gráfica real, com o ZapZap aberto e conectado, encerre o
   daemon de notificações do desktop (por exemplo, o processo que possui
   `org.freedesktop.Notifications` no bus de sessão).
2. Provoque uma notificação e confirme um único aviso de indisponibilidade no
   log, sem repetição a cada nova mensagem.
3. Restaure o daemon, provoque outra notificação e confirme que o balão volta a
   aparecer sem reiniciar o ZapZap.

## Seletor integrado de contas

Em sessão gráfica real, habilite o seletor em Aparência com pelo menos duas
contas. A sidebar do WhatsApp deve conter um único botão de navegação sem
avatar/nome da conta atual, com cor e dimensões dos ícones vizinhos. Mensagens
não lidas na própria conta não devem acender o indicador; em outra conta devem
acendê-lo. Clique e confirme que o popover mostra só outras contas habilitadas,
prioriza as com atividade e apresenta suas contagens. Selecione outra conta:
a troca deve ser imediata e o popover deve fechar. Teste teclado, Esc e clique
externo, chegada de novas mensagens com o popover aberto e desativação/remoção
de uma conta. Confirme o estado vazio quando não há outra conta habilitada.

Alterne a sidebar nativa do ZapZap e o painel flutuante: as preferências devem
continuar independentes. Desative o seletor com o popup aberto, recarregue a
página e reative: deve existir somente um botão e nenhum popup automático.
Teste temas claro/escuro, zoom WebEngine, escala Qt, mudança de monitor e CSR.
Verifique reinserção após mudanças do DOM, ações extras (Beta/perfil), containers
com clipping e ausência da sidebar: nunca sobreponha conversas ou controles
nativos. Repita em Linux X11/Wayland, Windows e macOS. O DOM sintético nos testes
WebEngine não comprova aparência, foco ou compatibilidade com o WhatsApp remoto.

## Sidebar de coluna única

Com a opção ligada (padrão) e uma conta logada, a coluna do WhatsApp deve
sumir e a do ZapZap mostrar Conversas, Chamadas, Status, Comunidades,
Silenciar, Mais, Configurações e Perfil, com o destino atual marcado e os
contadores do WhatsApp como selo. Clique em cada destino e no Perfil; abra o
Mais e use Canais, Meta AI/Mídia (se existirem), Configurações do WhatsApp e
cada ação do ZapZap; fixe e desafixe itens e reinicie o app. Inicie um
download: o botão deve aparecer, abrir o popover e sumir 2 min depois de
terminar. Troque de conta, abra a grade e as doações, recarregue a página e
desligue/religue a opção sem reiniciar. Com uma conta ainda no QR code a
coluna do WhatsApp fica e o ZapZap usa o fallback. Rode o smoke test antes:
um `FAIL` em `native_nav_*` explica um fallback permanente. Confira temas
claro/escuro, zoom e escala: o `offscreen` não prova aparência.

## Painel flutuante de Acesso rápido

Em sessão gráfica real, habilite o painel em Aparência, mova-o pela barra de
título e confirme rolagem com várias contas, temas claro/escuro e ícones de
mute. Oculte/minimize a janela principal: o painel deve continuar disponível.
Selecione uma conta e abra configurações, verificando restauração e foco da
principal. Teste áudio e downloads e confirme que fechar o painel não encerra
o app nem desativa a preferência. Desative/reative em Aparência, reinicie a
interface e confirme ausência de janela órfã. Repita com CSR, X11/Wayland e
Windows/macOS; testes offscreen não comprovam decoração ou foco do compositor.

Para as opções do painel, teste os três modos: sempre, principal oculta ou
minimizada, e sob demanda. Em Aparência, confirme que os subitens ficam ocultos
com o painel desativado e reaparecem com os valores anteriores ao reativá-lo.
Em cada modo, feche pelo botão nativo e Esc;
confirme que dados/contadores/opções não reabrem uma janela dispensada. No modo
automático, um novo ciclo de ocultar/restaurar deve reaplicar a política; sob
demanda, somente uma solicitação explícita abre. Reabra por Exibir, bandeja e
Aparência sem alternar o interruptor. Teste bandeja desativada e menu oculto.

Mova o painel, reinicie app/interface, confira restauração, desative lembrar
posição e confirme que novas posições não sobrescrevem a salva. Remova o monitor
original e use Reset para recuperar o painel. Ligue manter acima com outros apps
ativos, verificando foco e diálogos modais. Bloqueie a posição: a barra de título
nativa e seu fechamento permanecem disponíveis, sem botão de fechar duplicado
no conteúdo; o desbloqueio no cabeçalho continua acessível;
tente arrastar pelo sistema e desbloqueie novamente. Valide com tema claro/escuro,
tradução, teclado, escalas e telas pequenas. Em Wayland, controles de
posicionamento devem ficar indisponíveis com explicação e conservar os valores.
Repita em X11, Windows/macOS e CSR. Flags e testes offscreen comprovam contratos
Qt, não a aplicação das políticas pelo compositor.

## Lista redimensionável de conversas

Clique em **Compact chat list → Aplicar** em Aparência. Confirme que a lista
vai diretamente a 85 px em todas as contas ativas, que o redimensionamento é
habilitado e que arraste/teclado continuam disponíveis. Amplie novamente e
repita a ação, incluindo após recarga e antes da montagem da lista.

Habilite **Lista de conversas redimensionável** em Aparência, em sessão gráfica
real. Arraste a borda até o mínimo de 85 CSS px: confira a largura dos avatares,
altura/posição das linhas e rolagem nativas, sem grandes espaços entre contatos.
Abaixo de 200 px, cabeçalho, busca, filtros e menu ficam ocultos por CSS.
Com CSS customizado desligado, confira hover e seleção em 85 px: o destaque
deve envolver e centralizar o avatar. Repita pelo botão e pelo arraste,
nos temas claro/escuro e após rolagem. Ao chegar a 200 px, restaurar a largura
ou desativar o recurso, confirme o retorno das margens nativas do frame.
Confirme contador sobre a foto e nome do contato no tooltip, incluindo novas
mensagens e linhas reutilizadas após rolagem. Um segundo clique em Aplicar
deve restaurar a largura anterior da página. Amplie a lista e confira que
todo o conteúdo volta a caber normalmente. Teste cliques, teclado, Home/End,
Enter e duplo clique; ao reiniciar/recarregar, a largura salva deve voltar.

Repita com duas contas, painéis sobrepostos, temas, zoom e plataformas mantidas.
Uma antiga preferência de compacto habilitada não deve fixar a largura ou
impedir o redimensionamento. Testes sintéticos/offscreen não comprovam aparência
nem o comportamento da versão remota do WhatsApp.

Abaixo de 200 px, confirme que **Nova conversa** aparece no início da barra do
WhatsApp e funciona por clique e teclado, também após recarga, montagem tardia,
troca de tema e zoom; ao ampliar, restaurar ou desativar, o botão original
reaparece.

## Compartilhamento de tela

Exige sessão gráfica real (de preferência Wayland) e uma segunda conta de
teste para a chamada; `offscreen` não abre o portal. Acompanhe a memória do
processo principal (`ps -o rss= -p <pid>` a cada 2 s) e esteja pronto para
encerrá-lo: a falha que a proteção evita esgota a memória em segundos.

1. Num perfil novo (ou na primeira abertura da 7.5.3), **Screen sharing** e
   **Screen with audio** em **Permissões > Compartilhamento** já vêm ligados.
   Desligue os dois e reinicie: **Compartilhar tela** numa chamada não faz
   nada. **Desempenho experimental** não tem opção de compartilhamento.
2. Ligue **Screen sharing**: a barra pede reinício completo. Reinicie. As **Informações de execução** de **Reportar um
   problema** mostram `EGL_PLATFORM=surfaceless` (Linux/Wayland) e
   `screen_sharing: true`, e `XDG_SESSION_TYPE=wayland`. A janela e as
   conversas devem ser desenhadas
   normalmente; janela em branco é o defeito de `surfaceless` relatado em GPU
   híbrida Intel+NVIDIA. No Linux/Wayland `QTWEBENGINE_CHROMIUM_FLAGS` traz
   `--disable-gpu` mesmo com **Desativar GPU** desligado; se puder, repita com
   um monitor HDMI conectado (o caso que deixava a página em branco).
3. Numa chamada de vídeo na janela separada, clique em **Compartilhar tela**:
   o portal abre um único diálogo; escolha uma tela e confirme que o outro
   lado a vê, sem pergunta do ZapZap antes do portal.
   O log não pode trazer "Screen capturing is not available" nem
   `shared_x_display.cc ... Unable to open display` (sinal de que o WebRTC
   tentou X11 em vez do PipeWire).
4. Pare, compartilhe de novo e encerre a chamada: a janela da chamada segue
   desenhada, o ZapZap não fecha e a memória fica estável por um minuto.
5. Desligue as duas permissões de tela e reinicie pela barra de reinício: `EGL_PLATFORM` some das
   informações de execução (ou volta ao valor anterior), `--disable-gpu` sai
   das flags (a menos que **Desativar GPU** esteja ligado) e o passo 1 vale.
   **Permitir todas** volta a ligar as duas permissões de tela.
6. Em X11, com a permissão ligada, `EGL_PLATFORM` não aparece e o passo 1 vale.

## Tela cheia

Exige uma sessão gráfica real; `offscreen` não comprova foco, compositor nem
aparência.

1. Em uma conversa, abra um vídeo e use o botão de tela cheia: o vídeo ocupa a
   tela inteira, sem a barra lateral nem a barra de título, e um aviso
   **Pressione Esc para sair da tela cheia** aparece por alguns segundos.
2. Pressione Esc: o vídeo volta à conversa e o teclado volta a funcionar na
   visão da conta. Repita com F11, saindo pelo botão do próprio vídeo e fechando
   a janela em tela cheia pelo compositor.
3. Em uma videochamada na janela separada, use a tela cheia se o WhatsApp
   oferecer a opção, saia com Esc e confirme que a janela volta ao tamanho
   anterior e que Esc volta a servir ao WhatsApp.
4. Com um vídeo em tela cheia, clique em uma notificação de mensagem da mesma
   conta e depois saia da tela cheia: a conversa e a visão da conta continuam
   funcionando.
