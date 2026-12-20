# Proxy e privacidade de rede

Onde: `ProxyManager` e domínio em `core/config/settings/`,
`app/proxy_password_prompt.py`, página `network_privacy`, flags em
`SetupManager`, `webrtc_shield.js`.

## Decisões

- **Proxy único e global** ao processo. Só `proxy/*` alimenta `ProxyManager`;
  trocar ou exibir conta não reaplica proxy. As chaves históricas
  `<user_id>/proxy/*` não são lidas nem migradas, para não promover sem aviso
  a configuração de uma conta a padrão global.
- `ProxyManager.apply()` roda depois de `SingleApplication` e antes da janela,
  do `BrowserController` e de qualquer perfil WebEngine.
- **Senha não lembrada:** `proxy/rememberPassword` (`True`). Desligado, aplicar
  remove `proxy/password` e guarda a senha só na memória do processo
  (sobrevive a reinício da interface). No bootstrap, depois do tema,
  `ask_for_proxy_password` pede a senha quando há proxy com servidor, usuário
  e nenhuma senha em memória. Uma senha serve a todas as contas: o QtWebEngine
  usa as credenciais do proxy da aplicação quando host e porta coincidem.
  Leia a senha só por `ProxyManager.password()`.
- Com **Skip**, o QtWebEngine responde aos desafios com credenciais vazias e o
  Chromium repete até `ERR_TOO_MANY_RETRIES` (~32 `CONNECT` por carga num
  teste local). É o mesmo comportamento de senha errada; o retry de 5 s da
  `WebView` não se aplica a esse erro (ver [navegador](browser.md)).
- **Strict proxy:** `privacy/strict_proxy` acrescenta a política Chromium
  `disable_non_proxied_udp` só com proxy explícito `HttpProxy` ou
  `Socks5Proxy`; proxy do sistema, `NoProxy` e cache não têm essa garantia.
  Exige reinício completo; `SetupManager` monta a flag sem duplicar nem apagar
  flags externas.
- **WebRTC Shield** (`privacy/webrtc_shield`) é ofuscação legada:
  `webrtc_shield.js` reescreve endereços `host`/`srflx` em `addIceCandidate`
  recebidos. Não bloqueia `RTCPeerConnection`, não filtra candidatos de saída
  nem mexe no SDP, e não é fronteira de isolamento. A descrição da UI promete
  mais do que isso; uma revisão deve tratar script, texto e chamadas juntos.
  Não converta a chave em `strict_proxy`.

## Invariantes

- Falha fecha: em erro de validação ou do Qt, `ProxyApplyResult` informa, o
  proxy anterior e o rascunho da UI ficam como estavam. Nunca caia para
  `NoProxy`/`DIRECT`.
- Nunca registre host, usuário ou senha.
- Teste sem rede; os cenários fail-closed reais estão em
  [validações manuais](../manual-checks.md#proxy-estrito).

## Testes

`test_network_privacy_settings_ui.py`, `test_proxy_password_memory.py`,
`test_proxy_auth_reload.py`, `test_software_video_decoding.py` (flag),
`test_qt_parameter_fallbacks.py`.
