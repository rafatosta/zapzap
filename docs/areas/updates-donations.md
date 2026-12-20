# Aviso de versão, doações e links externos

Onde: `core/update_checker.py`, `ui.components.UpdateAvailablePopover`,
`features/donation/`, `features/alerts/external_url.py`.

## Verificação passiva de versão

- `core.update_checker` concentra comparação numérica, política e parsing;
  widgets só consomem `UpdateState`. Sidebar e Sobre observam o mesmo estado.
- Consulta só `releases/latest` de `rafatosta/zapzap`, com
  `QNetworkAccessManager`, timeout de 5 s, sem retry, persistência,
  identificador ou alerta de erro. Drafts, prereleases e tags não numéricas
  são rejeitados.
- Política conservadora: só canal `Official`, provedor `GitHub Actions`,
  repositório `rafatosta/zapzap` e `BUILD_PACKAGING` em `DEB`, `macOS`,
  `Windows x86_64 (exe)` ou `Windows arm64 (exe)`. AppImage, Flatpak, Snap,
  RPM/COPR, wheel, builds comunitários e checkouts não consultam. Ao criar um
  formato, decida se a atualização é manual, própria ou da distribuição; os
  valores vêm de `.github/packaging/common/build-info.sh`.
- Notas aceitam só URL HTTPS de release oficial; **Baixar** abre
  `https://rtosta.com/zapzap/#download`, nunca um instalador direto.
- O popover de hover é `Qt.Tool` mostrado sem ativação; `Qt.Popup` captura o
  mouse, alterna enter/leave no botão e faz o painel piscar. Há um pequeno
  atraso para o ponteiro ir do botão ao popover. O botão não tem tooltip
  nativo (competiria com o popover).

## Doações e links externos

- Uma única `DonationsPageController`, página da pilha do
  `BrowserController`; todas as entradas chamam
  `MainWindowController.open_donations()` e nenhuma recria ou navega uma
  `WebView`. Fechar ou `Esc` volta à conta ou grade anterior.
- `donation_methods()` lista GitHub Sponsors, Pix, PayPal, Wise e Ko-fi com
  URLs HTTPS centralizadas em `zapzap.__init__`. Nada de chave Pix, QR code ou
  dado de pagamento na UI.
- Links externos passam por `open_external_url()`, que recusa esquemas não
  HTTPS e oferece copiar o endereço se `QDesktopServices` falhar.

## Testes

`test_update_checker.py`, `test_donations_page.py`,
`test_about_settings_ui.py`.
