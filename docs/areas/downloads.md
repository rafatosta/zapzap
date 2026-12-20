# Downloads

Onde: `features/downloads/` (`DownloadManager`, menu e histórico em `ui/`),
domínio em `core/config/settings/`.

## Decisões

- `system/download_path` é a pasta de **Salvar** e do modo automático.
- **Salvar como** e "perguntar sempre" compartilham
  `DownloadManager._choose_download_target`. Com
  `downloads/remember_last_save_as_directory` (`True`), a última pasta válida
  fica só em memória, por conta (`WebView.last_download_directory`); nunca em
  QSettings ou SQLite. Desligar a opção limpa as `WebView`s vivas por sinal
  (conectado uma vez por `WebView`); `Esc` no conteúdo, fechar conversa,
  fechar para segundo plano e teardown também limpam.
- Abertura automática: `auto_open_pdf` e `auto_open_images`, por MIME
  verificado. A migração de `downloads/auto_open_media` copia só para chaves
  novas ausentes e depois remove a antiga.
- Fila global de seis downloads ativos para o app inteiro; o excedente fica
  **Na fila**.
- O popover e a janela de histórico são criados no primeiro uso
  (`MainWindowController._downloads_menu`/`_downloads_window`).
- Proteção contra downloads repetidos (`_authorize_repeated_download`): o Qt
  não diz se o pedido veio de um gesto do usuário, então só um pedido a até
  `REPEATED_DOWNLOAD_WINDOW_SECONDS` (2 s) do anterior conta como rajada e
  consulta `downloads/whatsapp_multiple_download_permission`. Downloads
  separados passam sempre. No diálogo, só **Permitir sempre** é gravado; Bloquear, `Esc`
  e fechar recusam apenas o pedido atual (#1018).
- Nomes recebidos são sanitizados e o destino final não sai da pasta
  escolhida (inclusive por link simbólico).

## Testes

`test_download_settings.py`, `test_main_window_shortcuts.py` (Ctrl+J).
Manual: [downloads](../manual-checks.md#downloads) e
[atalho](../manual-checks.md#atalho-de-downloads); o seletor nativo/portal só
se valida em sessão real.
