# Inicialização e encerramento

Onde: `zapzap/app/application.py`, `single_application.py`,
`unix_signal_bridge.py`, `desktop_application_dbus.py`,
`core/environment/` (`SetupManager`), `tools/flatpak_runner.py`. Ordem do
bootstrap: [arquitetura](../architecture.md#ciclo-de-vida-do-processo).

## Decisões

- `run.py` só encaminha argumentos ao `FlatpakRunner`, que prepara o SDK,
  compila o checkout e inicia o app no Flatpak. Não há outros modos.
- `SingleApplication` impede duas instâncias sobre o mesmo perfil e coordena
  reinício só da interface e reinício completo do processo.
- **Trava do perfil (#1038):** quando o socket local não responde, a
  instância toma `instance.lock` (`QLockFile`) no diretório de dados antes de
  criar qualquer perfil WebEngine; se outro processo vivo o mantém, sai com
  código 1 e uma mensagem com o PID. Mantenha `setStaleLockTime(0)`: o
  `flock()` do Qt já protege a trava viva no Unix, mas onde ele não vale (home
  em NFS) o padrão de 30 s liberaria a trava de uma instância antiga e viva. A trava de um processo morto é retomada pelo PID. Cada sandbox Flatpak tem
  seu próprio espaço de PIDs e o ZapZap sempre recebe o mesmo PID baixo (2
  no `flatpak build`); se a trava grava o PID do próprio processo, ela veio
  de outro sandbox, e `_discardLockFromOtherPidNamespace()` decide pelo
  `flock()`: livre, a trava é apagada; presa, a instância viva continua
  protegida. `fcntl` só existe em POSIX: importe-o condicionalmente, porque
  o Windows importa este módulo e lá a verificação é pulada. A espera
  de até 10 s (`INSTANCE_LOCK_TIMEOUT_MS`) cobre o reinício completo, cujo
  sucessor inicia antes de o processo antigo sair. Diretório de dados sem
  escrita não impede a inicialização.
- **Arranque leve:** `application.main` adia imports e objetos de relatórios,
  onboarding, doação, provisionamento de dicionário e diálogos de
  Configurações. O `__getattr__` de
  `application` mantém os pontos de entrada acessíveis para testes, mas não
  deve voltar a criá-los no caminho normal de inicialização.
- **TMPDIR no Flatpak:** `SetupManager.apply_flatpak_temp_dir()` define
  `TMPDIR=$XDG_RUNTIME_DIR/app/$FLATPAK_ID` antes de `SingleApplication`. O
  `/tmp` do sandbox é privado e o QtWebEngine grava ali a imagem arrastada
  para fora da página; o destino recebia um caminho inexistente no host. Um
  `TMPDIR` explícito é respeitado. Enquanto existir no `/tmp` privado o socket
  de instância única de uma versão anterior, o `/tmp` continua em uso para o
  novo lançamento encontrar essa instância.
- **Backend gráfico:** `system/display_backend` (`auto`, `wayland`, `xcb`).
  Sem a chave nova, o booleano legado `system/wayland` migra (`true` vira
  Wayland, `false` vira `auto`) e continua sincronizado, sem participar da
  escolha. No Linux, `QT_QPA_PLATFORM` externo e `--wayland` têm precedência.
  O Flatpak não define `QT_QPA_PLATFORM` (o runtime escolhe entre Wayland e
  `fallback-x11`), por isso a opção não aparece nele.
- **Compartilhamento de tela (#848):** o Qt WebEngine deixa
  `ScreenCaptureEnabled` desligado e `getDisplayMedia()` falha antes de
  qualquer pedido de permissão. As permissões `screen_contents` e
  `screen_contents_audio` (`permissions/auto_grant/*`, padrão `True` desde a
  7.5.3; as outras permissões seguem `False`) também
  decidem se a captura existe: `PermissionSettings.screen_sharing_enabled()`
  é lido uma vez em `SetupManager.apply()` e a decisão fica em
  `SetupManager.screen_sharing`, que `WebView._configure_profile` copia para o
  perfil de cada conta. No Linux a captura só liga no Wayland e sempre junto
  com `EGL_PLATFORM=surfaceless`, que na 7.5.2 deixou a página em branco
  (Intel+NVIDIA com HDMI ligado). Decisão do mantenedor: compartilhar tela
  vem ligado por padrão e "Permitir todas" inclui as duas, mesmo custando a
  GPU no Wayland. `PermissionSettings.migrate_screen_sharing()` liga as duas
  uma vez para quem já usa o app e marca
  `permissions/screen_sharing_default_on`: até a 7.5.2 o assistente inicial
  gravava `False`, que não distingue escolha de padrão; depois disso os
  interruptores do usuário valem. Com a captura ligada no
  Linux/Wayland, `--disable-gpu` também entra (renderização por software,
  `SetupManager.screen_sharing_software_rendering`), que sai no reinício pelo
  app quando a captura for desligada (as flags voltam do valor original, ver
  abaixo); nessa máquina só assim a página e o compartilhamento
  funcionaram. "Desativar GPU" não muda. As chaves antigas
  `performance/screen_sharing` e `permissions/screen_sharing_reset` (só de
  desenvolvimento) são removidas na migração. Com o display EGL padrão do Mesa, o
  `eglTerminate()` do capturador Wayland do WebRTC derruba o display da thread
  de GPU do QtWebEngine (mesmo processo), e parar o compartilhamento ou
  encerrar a chamada trava ou estoura a memória. Qualquer outro
  `EGL_PLATFORM` é substituído; o anterior fica em
  `ZAPZAP_PREVIOUS_EGL_PLATFORM` e volta no início seguinte com a opção
  desligada, inclusive após reinício pelo app (que herda o ambiente). O
  WebRTC só usa o capturador PipeWire (portal) se `XDG_SESSION_TYPE=wayland`
  e `WAYLAND_DISPLAY` estiverem definidos; senão tenta X11 e o Qt registra
  "Screen capturing is not available". O `flatpak build` do
  `tools/flatpak_runner.py` não repassa `XDG_SESSION_TYPE`, então, com a
  opção ligada e o Qt no Wayland, os dois são definidos (`wayland` e
  `wayland-0` se faltarem) com o mesmo marcador `ZAPZAP_PREVIOUS_<nome>`. O
  Qt WebEngine do BaseApp 6.11 já vem com `webengine_webrtc_pipewire` e o
  Chromium 140 não precisa de `--enable-features=WebRTCPipeWireCapturer`. X11
  mantém a captura desligada (não medido); Windows e macOS só ligam o
  atributo. Nunca ligue o atributo sem essa decisão de início. Detalhes e
  recuperação: [desempenho experimental](../performance-experimental.md#screen-sharing).

## Invariantes e armadilhas

- `aboutToQuit` é a autoridade do cleanup (notificações, tema, D-Bus,
  WebEngine). Integrações de plataforma apenas pedem a saída normal do Qt.
- `SIGTERM` (POSIX, inclusive macOS) passa pelo wakeup fd → `socketpair` →
  `QSocketNotifier` → `QApplication.quit()`. Nunca chame Qt dentro do handler
  Unix. A ponte restaura handler e wakeup fd anteriores; falha ao instalá-la
  não impede a inicialização. `SIGINT` e `SIGHUP` mantêm a semântica antiga;
  não acrescente sinais, Session Management ou drenagem de `DeferredDelete`
  sem um cenário reproduzível e teste.
- Diálogos abertos antes do loop (senha do proxy) também fecham com `SIGTERM`;
  `main()` encerra pelo caminho normal quando o loop começa.
- Destrua páginas WebEngine antes do `QApplication` e de forma idempotente;
  a ordem de destruição causa crashes nativos.
- O reinício completo é um novo processo que herda o ambiente do anterior, onde
  `QTWEBENGINE_CHROMIUM_FLAGS` já contém as flags montadas por `SetupManager`.
  Para que desligar uma opção remova a flag, `SetupManager.apply()` guarda em
  `ZAPZAP_ORIGINAL_CHROMIUM_FLAGS` o valor com que o ZapZap foi iniciado (vazio
  se não havia) e, quando essa variável existe, monta as flags a partir dela em
  vez do valor herdado.
- A consulta de atualização começa depois do event loop, no máximo uma por
  execução, e pertence ao `QApplication` (sobrevive a reinício da interface).

## Testes

`test_unix_signal_shutdown.py` (sinais reais só em subprocesso isolado; nunca
envie `SIGTERM` ao runner), `test_flatpak_temp_dir.py`,
`test_display_backend.py`, `test_software_video_decoding.py`,
`test_gpu_environment.py`, `test_desktop_application_dbus.py`,
`test_single_instance_lock.py` (instâncias reais em subprocessos),
`test_screen_sharing.py`, `test_chromium_flag_composition.py`.
