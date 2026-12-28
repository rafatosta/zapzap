# Testes

## Como executar

Use o wrapper `flatpak_python` e as regras de ambiente do
[`AGENTS.md`](../AGENTS.md#validação) (Flatpak, sem `.venv`, sem PyQt6 no
host). A partir da raiz:

```bash
flatpak_python -m unittest discover -s tests -q                    # suíte
flatpak_python -m unittest discover -s tests -p 'test_*_ui.py' -v  # só UI
flatpak_python -m unittest discover -s tests -p 'test_reporting.py' -v
```

Prefira descoberta a rodar o arquivo direto: ela põe `tests/` no caminho para
`qt_test_case`. Mensagens Qt como `This plugin does not support raise()` não
são falha quando a suíte termina em `OK`. Durante o trabalho rode o módulo
afetado; antes de entregar, a suíte e as verificações do `AGENTS.md`.

## Isolamento Qt

`tests/qt_test_case.py` põe o checkout antes de uma versão instalada, define
`QT_QPA_PLATFORM=offscreen` se não houver outro, mantém um único
`QApplication` e troca dados, configurações e cache XDG por temporários.

- Testes com widgets herdam de `QtTestCase`; testes puros, de
  `unittest.TestCase`.
- A suíte roda num único processo: restaure monkey patches, singletons e
  variáveis de ambiente com `addCleanup`, senão o resultado depende da ordem.
- Importe widgets de `zapzap.ui.primitives` e `zapzap.ui.components`, não de
  caminhos internos de features.
- A primeira página WebEngine de um processo inicia o Chromium (já passou de
  15 s no runner macOS). Módulos que esperam carga abrem uma página antes, em
  `setUpClass`, como `test_plain_text_paste.py`.
- `offscreen` não prova foco, cursor, bandeja, compositor, Wayland/X11 nem
  aparência: use as [validações manuais](manual-checks.md).
- A suíte nunca abre o WhatsApp real. Antes de uma release, rode o
  [smoke test com sessão real](whatsapp-boundary.md#smoke-test-com-sessão-real).

## Como escrever um teste

1. Arquivo `test_<comportamento>.py`, função `test_<resultado_observável>`.
2. Teste a API pública ou o contrato entre camadas, não a implementação.
3. Uma regressão deve falhar sem a correção.
4. Isole `QSettings`, SQLite, filesystem, ambiente, clipboard e singletons.
5. Em UI, prefira propriedades (texto, habilitado, sinal, persistência,
   `accessibleName`) a pixels.
6. Em backends de sistema, use fakes nas fronteiras D-Bus/Qt.
7. Acrescente o arquivo ao inventário abaixo e à seção de testes da
   [área](README.md#áreas) correspondente.

## CI

`quality.yml` roda no Ubuntu o manifesto de pacotes, a estrutura documentada,
o catálogo turco e `compileall`, e uma matriz Ubuntu/Windows/macOS com
contratos selecionados (downloads, badge, colagem, mute, som, links externos,
atalhos, barra de título e notificações macOS). No macOS, compila a ponte
nativa e roda `.github/packaging/macos/test-native.sh`, que testa a ponte
contra um centro em memória sem enviar notificação real. A matriz não roda a
suíte completa.

## Verificações estáticas

```bash
flatpak_python tests/check_unused_code.py              # imports, atributos, classes sem uso
flatpak_python tests/check_unused_code.py --no-fail    # só inventariar
flatpak_python tests/check_unused_code.py --packages-only
flatpak_python tests/test_documentation_structure.py -v
```

Sinais Qt, overrides, scripts JS e chamadas dinâmicas geram falsos positivos
no analisador: revise cada achado antes de remover. O teste de documentação lê
`zapzap.__version__` sem importar PyQt e confere os inventários, os links entre
documentos e o ciclo de versão do `CHANGELOG.md` (ver
[manutenção](maintenance.md#registro-obrigatório-de-mudanças)).

## Inventário de testes

Verificado contra `tests/test_*.py`. O que cada um protege está no próprio módulo
e na seção de testes de cada área.

<!-- structure-check:tests:start -->
- `test_about_settings_ui.py`
- `test_account_data_removal.py`
- `test_accounts_settings_ui.py`
- `test_appearance_settings_ui.py`
- `test_appimage_packaging.py`
- `test_browser_account_lifecycle.py`
- `test_browser_grid_view_ui.py`
- `test_browser_page_button_ui.py`
- `test_check_box.py`
- `test_chromium_flag_composition.py`
- `test_clipboard_image_paste.py`
- `test_custom_js_injection.py`
- `test_debugging_settings_ui.py`
- `test_deeplink.py`
- `test_desktop_application_dbus.py`
- `test_dictionary_manager.py`
- `test_dictionary_options.py`
- `test_display_backend.py`
- `test_do_not_disturb_monitor.py`
- `test_documentation_structure.py`
- `test_donations_page.py`
- `test_download_settings.py`
- `test_external_link_lifecycle.py`
- `test_flatpak_temp_dir.py`
- `test_freedesktop_notification_backend.py`
- `test_global_mute.py`
- `test_gpu_environment.py`
- `test_http_cache_size.py`
- `test_indonesian_translation.py`
- `test_initial_setup_ui.py`
- `test_macos_notification_backend.py`
- `test_macos_notification_packaging.py`
- `test_main_window_shortcuts.py`
- `test_memory_benchmark.py`
- `test_native_titlebar_theme.py`
- `test_native_video_player.py`
- `test_network_privacy_settings_ui.py`
- `test_notification_sound_guard.py`
- `test_notification_sound_setting.py`
- `test_notification_window_activation.py`
- `test_notifications_settings_ui.py`
- `test_performance_experimental_settings_ui.py`
- `test_permissions_settings_ui.py`
- `test_plain_text_paste.py`
- `test_portal_file_drop.py`
- `test_portal_notification_backend.py`
- `test_profile_sync.py`
- `test_proxy_auth_reload.py`
- `test_proxy_password_memory.py`
- `test_qt_parameter_fallbacks.py`
- `test_quick_access_integration.py`
- `test_quick_access_panels_ui.py`
- `test_renderer_crash_backoff.py`
- `test_reporting.py`
- `test_reporting_ui.py`
- `test_resizable_chat_list.py`
- `test_screen_sharing.py`
- `test_segmented_control.py`
- `test_send_message_to_number.py`
- `test_settings_card.py`
- `test_settings_lazy_loading.py`
- `test_settings_radio_group.py`
- `test_settings_row_accessibility.py`
- `test_shortcuts_model.py`
- `test_single_instance_lock.py`
- `test_software_video_decoding.py`
- `test_spellcheck_language_picker.py`
- `test_system_startup_settings_ui.py`
- `test_taskbar_badge.py`
- `test_translations.py`
- `test_turkish_translation.py`
- `test_unified_sidebar.py`
- `test_unix_signal_shutdown.py`
- `test_update_checker.py`
- `test_web_load_and_input_routing.py`
- `test_webengine_diagnostics.py`
- `test_whatsapp_app_lock.py`
- `test_whatsapp_session.py`
- `test_whatsapp_smoke.py`
- `test_window_state_restore.py`
<!-- structure-check:tests:end -->
