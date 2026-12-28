# Changelog

All changes and additions to ZapZap are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/).
Every pull request or commit that changes the repository must add or update an
entry under the version currently marked `In development`, including internal,
documentation, test, packaging, and workflow changes.

This mandatory record starts after version 7.4.1. The 7.4.1 entry below is the
historical baseline; older release summaries remain available in the GitHub
releases and the AppStream metadata.

## [7.5.4] - In development

### Fixed

- Use “Guardar como” consistently in the European Portuguese catalog.

- Open external links unchanged (#1128). ZapZap decoded the whole query string
  before handing a link to the browser, so `%23`, `%26` and `%2B` turned into
  `#`, `&` and `+`: a search for "C# curso" opened as "C", and URLs nested in a
  parameter lost their encoding. The `QUrl` now goes to the desktop as it is.
  Add a regression test.

- Flush pending `QSettings` writes through `SettingsManager.sync()` before
  spawning a restarted ZapZap process and during shutdown so recent preference
  changes (such as tray icon theme and window state) are written to disk before
  the next instance reads them. Covered by settings persistence tests.

- Stop the compact chat list from running its layout pass on every animation
  frame. The script copied the labels of WhatsApp's new chat button onto its
  own compact button even when they had not changed, its own mutation observer
  saw those writes and scheduled another pass, and each pass measured the
  layout and walked every chat row. Attributes are now written only when their
  value changes, and the unread markers of the rows are no longer removed and
  set again on every pass. Add a regression test that watches a settled
  compact list for DOM writes.

- Rebuild the Chromium flags on a restart from the restart bar. The new
  process inherited the Chromium flags the old one had built and treated them
  as the user's own, so turning off an option such as in-process GPU, process
  per site, Disable GPU or the JavaScript memory limit kept its flag until a
  cold start. ZapZap now keeps the flags it was started with in
  `ZAPZAP_ORIGINAL_CHROMIUM_FLAGS` and composes from them at every start. The
  environment variables that some options set (`QT_OPENGL` for software
  rendering, `QTWEBENGINE_FORCE_USE_GBM`, the accessibility switches) are
  still inherited until a cold start. Add regression tests and document the
  composition.

- Keep the JavaScript memory limit when the predictable GC schedule is on.
  ZapZap passed two `--js-flags` switches to Chromium, which keeps only the
  last one, so enabling the predictable GC schedule silently dropped
  `--max-old-space-size` (checked on Qt WebEngine 6.11: the heap limit went
  back to the default). All V8 flags, including those of a `--js-flags`
  switch the user already passes, now share one switch, quoted when it holds
  more than one flag. Flag lists are split on spaces outside double quotes,
  so `update_chromium_flag()` and the diagnostics keep the quoted switch as
  one flag. Add regression tests.

- Back off the retry after a failed page load. ZapZap reloaded WhatsApp Web
  every 5 seconds for as long as the load kept failing, so with the network
  down or after a suspend every account kept loading and failing in a loop.
  The delay is now 5, 10, 20, 40 and 60 seconds, then stays at 60 seconds, and
  starts over after a successful load. Any other reload, such as F5, cancels
  a pending retry, which would otherwise reload the working page up to a
  minute later. A pending crash reload, a disabled account and application
  exit are handled as before. Add regression tests.

- Apply **Force GBM** only in Wayland sessions. The option also set
  `QTWEBENGINE_FORCE_USE_GBM=1` on X11, where it made the WebEngine GPU process
  crash at startup with NVIDIA, so a switch left on from a Wayland session kept
  ZapZap from opening. The saved switch is unchanged and a
  `QTWEBENGINE_FORCE_USE_GBM` set outside ZapZap is still respected. Covered by
  startup tests (#1061).

- Paste a clipboard image only once, as the 7.5.2 fix intended: the next key
  after Ctrl+V, such as a caption letter or Enter, no longer pastes it again
  (#1111). The shared input filter added in the same release never forwarded
  the paste key's `ShortcutOverride` to the view, so that fix never ran. The
  paste shortcut tests now go through the shared filter.

- Make the notification sound setting actually silence the message tone: it
  was only saved and applied to the desktop notification hint, which GNOME
  ignores; it now also drives the in-page tone guard, live from the settings
  dialog.

- Play chat videos where Qt WebEngine has no H.264/AAC decoder, as in the
  Windows executable: opening one failed and WhatsApp then offered only a size
  label that did nothing, also for videos it had only tried in the background.
  ZapZap now plays the video in its own player over the page, at its real
  size, with seek, mute, fullscreen and save. It uses the FFmpeg that Qt
  Multimedia already brings with PyQt6, keeps the video in memory and follows
  the global mute. Engines that can decode the video, and PyQt6 packages
  without Qt Multimedia, behave as before. Sending videos and GIFs that play by themselves are unchanged
  (#861). Translate the new strings for eleven languages, add regression tests
  and document the manual validation.

### Changed

- Limit the enabled selector observer to the navigation rail and its ancestors.
  Test rail replacement and recovery.

- Test the video fallback with codec support explicitly disabled in the test page.
  Align dictionary fixtures with PDF settings and verify the account menu tab
  order from photo synchronization to editing.

- Correct 67 fuzzy translations and revise 41 European Portuguese strings. Rebuild the message catalogs.

- Cache rendered icons, avatar pixmaps and script sources. Test cache keys and per-account substitutions.

- Add a synthetic QtWebEngine benchmark with process tree metrics, report tests and usage instructions.

- Load optional startup and Settings services on demand. Build diagnostic details on expansion and test import isolation.

- Defer the floating panel and integrated selector. Test activation, shutdown and unread indicators.

- Stop searching the whole WhatsApp Web page for its own theme option on every
  DOM change. The observer that removes that option from WhatsApp's settings
  ran `document.querySelector` over the page on each frame with mutations,
  although the option is almost never there. It now looks only inside the
  nodes added in each mutation record and removes the option as soon as it is
  inserted. Cover an option inserted alone, inside a settings panel and while
  unrelated nodes are added with a regression test.

- Connect the integrated account selector's page observer only while the
  selector is enabled. The observer watches `document.documentElement` and
  every class, style and `aria-*` change in the page, and it was created in
  every account even though the selector is off by default and the callback
  returned at once; Blink still built a mutation record for each change. The
  state sent with `setState` now connects or disconnects it, and what it
  observes while the selector is enabled is unchanged. Cover the disabled,
  enabled and disabled-again states and the button's placement after DOM
  changes with regression tests.

- Skip the unread-count update when an account's count did not change.
  WhatsApp Web rewrites the page title much more often than the count moves,
  and every `titleChanged` ran the whole chain: the sidebar button tooltip,
  a new tray SVG, `accounts_changed`, which rebuilds the integrated selector,
  sends `setState` to every page and refreshes the floating panel, even with
  both features off. `update_account_notifications` now returns when the
  count equals the one on the account's button, so a button that is new or was
  reset by disabling the account, and a title reset by a reload, still
  propagate their count. Cover repeated counts, the tray total across
  accounts, reload, disable and enable, and a new account with regression
  tests.

## [7.5.3] - 2026-12-21

### Changed

- Turn screen sharing in calls on by default: **Screen sharing** and
  **Screen with audio** in Permissions start on, and **Allow all** includes
  them. On Linux under Wayland this means ZapZap draws without the graphics
  card and may use more CPU; turning both switches off and restarting brings
  the graphics card back. Existing users get both switches on once at the
  first start of this version (`permissions/screen_sharing_default_on`),
  because earlier first-run setups saved them off without asking; after that
  their own choice is kept. X11, Windows and macOS keep the GPU; X11 still
  has no screen sharing. Both switches are automatic grants, so with either
  on ZapZap no longer asks before a call shares the screen: on Wayland the
  system portal still asks what to share, while on Windows and macOS
  ZapZap no longer shows its own question first. Turning both off and
  restarting removes screen sharing entirely.
  The section text drops "Experimental" and explains the cost. Catalogs
  updated (pt_BR, pt_PT, es, fr, it, zh_CN, id, tr and cs translated).
  Covered by migration and permission page tests.

- Prepare 7.5.3 for publication with dated release notes, a versioned
  comparison link and a user-facing AppStream summary for Flathub.

### Fixed

- Keep the page from staying blank on Wayland when screen sharing is on:
  since 7.5.2 screen capture starts with `EGL_PLATFORM=surfaceless`, and on
  an Intel and NVIDIA laptop with an HDMI display connected the WebEngine
  lost its EGL context. On Linux under Wayland, screen sharing now also turns
  GPU acceleration off (`--disable-gpu`, software rendering), which kept both
  the page and sharing working there. The "Disable GPU" setting is
  unchanged, and an in-app restart with sharing off gives the GPU back
  (`ZAPZAP_SCREEN_SHARING_DISABLED_GPU` marks the flag ZapZap added). Covered
  by startup tests.

## [7.5.2] - 2026-12-21

### Added

- Add a single-column sidebar, on by default with a switch in Appearance >
  Interface. ZapZap's column shows the accounts with their unread number,
  WhatsApp Web's Chats, Calls and Status, pinned items, Downloads and the
  update action only while they matter, Mute, a "More" menu for the rest
  (Channels, Communities, Meta AI, Media, WhatsApp settings and the rarer
  ZapZap actions, each pinnable) and the WhatsApp profile. A new injected
  script (`native_navigation.js`) finds WhatsApp's own navigation column by
  `data-navbar-item` or its geometry and the destinations by `data-icon`, and
  hides that column only while every required destination was found, no
  button is unknown and ZapZap listens on the bridge; otherwise the column
  stays and the sidebar falls back to accounts and ZapZap actions. The theme
  controller now shares its `QWebChannel` bridge as `window._zapZapBridge`.
  New preferences: `system/unified_sidebar_enabled` and
  `system/unified_sidebar_pinned` (stable IDs). The WhatsApp smoke test now
  checks the navigation column and each native button the sidebar uses.
  Cover the state contract, the script on a synthetic DOM, the three layouts,
  pinning, contextual downloads and the settings switch with regression
  tests (`tests/test_unified_sidebar.py`) and document the area, the
  WhatsApp boundary and the manual validation.

- Add an optional `--actions` mode to the WhatsApp smoke test
  (`tools/whatsapp_smoke.py`): after the read-only checks it switches the
  theme through the theme controller, opens Calls, Status, Communities,
  Channels and Settings through `native_navigation.js` and returns to Chats,
  and focuses and closes the chat list search. Each action restores the
  page, never types, sends or reads page text, and reports `OK`, `WARN`,
  `FAIL` or `SKIP` with a reason code; `--actions=theme,navigation,search`
  picks groups and a failed action makes the exit status 1. Document it in
  the WhatsApp boundary guide.

- Add Indonesian (`id`) interface translation catalog (`po/id.po`,
  `po/LINGUAS`, compiled `zapzap/po/id/LC_MESSAGES/zapzap.mo`) and
  regression test coverage (`tests/test_indonesian_translation.py`).

- Respect the system Do Not Disturb status for WhatsApp Web's message tone
  (#896, #624). A new QtDBus monitor follows the notification server's
  `Inhibited` property (KDE Plasma) and the portal show-banners setting
  (GNOME), including when the notification server disappears or restarts.
  While Do Not Disturb is on and the new "Respect Do Not Disturb"
  notification setting (enabled by default) is active, an injected script
  makes the page's `play()` a no-op for WhatsApp Web's message tone only, so
  calls, voice notes and videos keep their sound. The state is baked into
  the script source so reloads start with the right value. Cover the
  monitor, the tone guard against a real WebEngine and the settings UI with
  regression tests, translate the two new strings for Italian and Brazilian
  Portuguese and document the manual validation.
- Add a "Remember password" switch to the proxy credentials, on by default, so
  nothing changes for existing setups. When it is off, applying the settings
  removes `proxy/password` from ZapZap's settings and keeps the password in
  memory until ZapZap exits; at the next start ZapZap asks for it once, before
  any WebEngine profile exists, and Qt WebEngine uses it for every account. A
  SIGTERM while the prompt is open closes it and quits ZapZap through the
  usual exit path, and a link sent by another instance in that moment is
  ignored instead of raising an `AttributeError`. Cover the storage, the
  startup prompt, its place in the startup order, the signal handling and the
  settings switch with regression tests, translate the new strings for
  Italian, Brazilian Portuguese and Turkish and document the manual
  validation.

- Add Czech (`cs`) interface translation with all 1,059 catalog
  messages translated.

- Add an architecture review (`docs/architecture-review.md`) with measurements
  of the main process memory, application event filters and injected
  MutationObservers, a map of every channel between ZapZap and WhatsApp Web,
  prioritized recommendations and an incremental refactoring plan.
- Add an audit of the UI component library (`docs/ui-components-audit.md`)
  with widget creation and memory measurements, unnecessary container
  widgets, per-instance style sheets, eagerly created popovers and
  prioritized simplifications, without code changes.

- Add experimental screen sharing in calls (#848), controlled by the
  **Screen sharing** and **Screen with audio** switches in Permissions >
  Sharing (both off by default): with either one on, ZapZap starts with
  screen capture on and shares without asking; with both off, calls cannot
  share the screen, and changing them shows the full-restart bar. It first
  landed in this cycle as a separate **Enable screen sharing** switch in
  Performance experimental; having it in two places read as contradictory,
  so it was folded into Permissions and the `performance/screen_sharing`
  key is migrated at startup (on turns both screen permissions on) and then
  removed. Qt WebEngine ships with screen capture
  turned off, so `getDisplayMedia()` failed before any permission request and
  clicking "Share screen" in a call did nothing. Turning screen capture on
  alone was not safe in testing: on Fedora KDE Plasma (Wayland) with Mesa on
  AMD and Qt 6.11.2, ending a call in WhatsApp's separate call window then
  made the main process grow by about 1 GB a second, even without sharing (one
  run reached the kernel's out-of-memory killer). With
  `EGL_PLATFORM=surfaceless` it did not. When it is on, ZapZap starts
  with screen capture on in every account; on Linux only under Wayland and
  together with `EGL_PLATFORM=surfaceless`, which replaces any other value,
  since sessions can carry `EGL_PLATFORM=wayland` unasked. It applies at the
  next start, and the replaced value comes back once it is off, also across
  an in-app restart. On Wayland the request still goes through the desktop
  portal's picker. Translate
  the new strings for Italian, Brazilian Portuguese and Turkish, add
  regression tests for the startup decision, the profile and the settings
  page, list `EGL_PLATFORM` and the option in the runtime diagnostics and
  document the option, its manual validation and how to turn it off when
  the window stays blank (#1075, contributed by the-beper).

### Security

- Refuse to hand popup URLs with schemes other than `http`, `https` and
  `mailto` to the desktop. A popup opened by the page used to reach
  `QDesktopServices.openUrl` with any scheme, so `file:`, `smb:`, `ssh:` or a
  custom URL handler registered on the system could be launched from web
  content. The refused popup is still disposed once, and a warning is logged.
  Cover both the refused and the accepted schemes with regression tests.
- Escape the notification body for Freedesktop notification servers that
  advertise `body-markup`. The body comes from the page (message text and
  contact names), and servers such as KDE Plasma render a subset of HTML in
  it, including clickable `<a href>` links. The capability is read once per
  connection with `GetCapabilities`; servers without markup keep receiving plain text. Unknown capabilities
  use escaped text without disabling notifications. Bound the capability
  query to 500 ms and restore the original D-Bus timeout. Cover failures
  and reconnection with regression tests.

### Fixed

- Clean up the translation catalogs. Remove from `po/zapzap.pot` and every
  `.po` the strings the app no longer uses (the old Performance experimental
  screen sharing switch, its Calls section and tooltip, and the
  `Ctrl+Shift+/, Ctrl+?` label) and the obsolete `#~` entries that `msgmerge`
  had piled up (from 1 in Czech and Indonesian to over 200 in Brazilian
  Portuguese); strings still used through f-strings or `_(label)` stay. Add
  the 13 strings of the single-column sidebar that were missing from the
  template and the catalogs, and the 9 proxy, Flatpak and screen sharing
  strings missing from Czech and Indonesian. Translate the missing strings
  for Brazilian and European Portuguese, Spanish, French, Italian, Turkish,
  Czech, Indonesian and Simplified Chinese (which now has no empty or fuzzy
  entry) and recompile every `.mo`. A new test fails when a catalog keeps a
  string that is not in the code, and the Chinese catalog test now checks
  strings that still exist.

- Start again after a Flatpak instance died without releasing its profile
  lock. Every sandbox has its own PID namespace where ZapZap always gets the
  same PID (2 under `flatpak build`), so the dead instance's
  `instance.lock` named the new process itself, Qt took it for a live owner
  and ZapZap exited with "already running (PID 2) but does not answer" on
  every launch. A lock that records the process's own PID is now decided by
  `flock()` alone, which a live instance in another sandbox still holds.
  The check imports `fcntl` only where it exists, so Windows, which has no
  `flock()` and no PID namespaces, still starts and skips it; the Quality
  workflow's Windows job had failed to import the application. Cover both
  cases with regression tests.

- Make the experimental screen sharing option find screens on Wayland when
  the session does not reach the sandbox. With the option on, Qt logged
  "Screen capturing is not available" and WebRTC tried X11
  (`Unable to open display`): its PipeWire capturer needs
  `XDG_SESSION_TYPE=wayland` and `WAYLAND_DISPLAY`, and `flatpak build`
  (used by `tools/flatpak_runner.py`) passes no `XDG_SESSION_TYPE`. When the
  option is on and Qt runs on Wayland, ZapZap now sets both (keeping values
  already there) and gives the previous ones back once the option is off,
  like `EGL_PLATFORM`. The development runner also exposes the PipeWire
  socket, as the Flatpak manifest does. Covered by regression tests; the
  manual check now looks for these log lines.

- Give Downloads and the update action different icons: the sidebar's
  Downloads button reused the update arrow, and the floating panel's
  Downloads button showed an upload arrow. Downloads now uses a tray with a
  downward arrow everywhere and the update action an upward arrow in a
  circle.

- Let the macOS app ask for the microphone and camera (#993): the bundle's
  `Info.plist` now declares `NSMicrophoneUsageDescription` and
  `NSCameraUsageDescription`, without which macOS denied capture silently.
- Give the macOS app its icon (#940): the new `build-icon.sh` renders the
  app SVG into an `.icns` with QtSvg and `iconutil`, and the spec passes it
  to the bundle and stops the build when it is missing. The spec test checks
  both keys and the icon, and renders every iconset size.

- Select the system-language spell checker dictionary on first launch (#911).
  When only unrelated dictionaries were installed, the first one (English
  (Australia)) was saved as the selection before the system dictionary was
  provisioned, and onboarding saved it again as a manual choice. Keep that
  default provisional, refresh the onboarding list when the system dictionary
  arrives and save the dictionary only when the user picks one. Earlier manual
  and same-language selections are preserved. Add regression coverage and
  document the manual first-run validation.


- Space out the reloads after a renderer crash. ZapZap reloaded the page one
  second after every crash, so a renderer that kept crashing reloaded in a
  loop. The delay is now 1, 3, 9, 27 and 81 seconds, then stays at 81 seconds.
  The crash count resets only once a reloaded page has stayed up for five
  minutes, not on a successful load, so a page that loads and crashes again
  straight away keeps getting longer delays. Another reload, such as F5,
  cancels a pending crash reload, and the retry after a failed load no longer
  cuts a pending crash reload short. Add regression tests.


- Give every settings row control an accessible name. 45 controls on several
  settings pages (35 switches, 9 drop-down lists and one text field) exposed
  no name to assistive technology, and nine buttons exposed only their own
  text, such as "Apply" or "Reset", not the row they belong to. The settings
  row component now names its control after the row's title and describes it
  with the row's description, unless the page set its own; a button keeps its
  text as its name, so voice control still matches it, and gets the row's
  title as description. Add regression tests, including one that builds every
  settings page and fails on any unnamed row control.

- Restore native WhatsApp colors when the theme controller recovers after
  ZapZap has enabled Chromium's forced dark mode. Wait for the page to
  apply the native theme before releasing the fallback for that account.

- Stop the resizable chat list from flickering in WhatsApp Web's Calls view
  (#1042). The widest allowed width was measured against the column's parent,
  which in that view shrinks to the column itself, so each applied width
  changed the limit and the column toggled between the custom and the native
  width on every frame. Measure the limit against the viewport instead and
  cover a shrink-wrapped parent with a regression test.
- Keep the resizable chat list at full height in WhatsApp Web's Calls view.
  There the column is a flex item of a vertical container, so the custom
  `flex-basis` set its height to the chosen width. Detect vertical parents
  and keep the native flex there, since the enclosing slot already sets the
  width, with a regression test.

- Keep the emoji, GIF and sticker panel inside the window when the chat list
  is compact (#1026). WhatsApp Web centres the panel on the composer button
  without clamping it to the viewport, so with the 85 px list it opened about
  117 px off-screen to the left. In compact mode the panel now starts to the
  right of the chat list, with a regression test.

- Align the "Message yourself" row with the other chats in the compact chat
  list (#962). Only the regular chat frame had its side margins cleared, so
  the self-chat avatar sat 10 px to the right of every other avatar. Clear the
  margins of `message-yourself-row` too, with a regression test.

- Stop the theme shortcuts from hijacking AltGr combinations (#999). Windows
  reports AltGr as `Ctrl+Alt`, so `Ctrl+Alt+2` switched to the light theme
  instead of typing `@` on Spanish and other European layouts. Move the
  Automatic, Light and Dark theme shortcuts to `Ctrl+Shift+1`, `Ctrl+Shift+2`
  and `Ctrl+Shift+3`, show the new keys in the Keyboard shortcuts dialog and
  refresh the translation catalogs.

- Open the keyboard shortcuts window with Ctrl+? (#888), which is Ctrl+Shift+/
  on US and ABNT2 layouts. Both keys were registered as one two-step sequence,
  which made the action unreachable from the keyboard. Register a single
  shortcut, since alternatives for the same physical key are ambiguous for Qt
  and trigger nothing. Add regression coverage for the registered shortcut and
  the key dispatch.

- Pre-configure `QGuiApplication.setDesktopFileName` before constructing
  `SingleApplication` in `zapzap/app/application.py`. This ensures `xdg-desktop-portal`
  associates the D-Bus connection with the application ID during initial platform
  integration and avoids portal registration errors (`Could not register app ID: Connection already associated with an application ID`).
- Prevent QtWebEngine `SIGABRT` (`Single mode supports only single profile.`)
  when Single Process mode (`performance/single_process` or `--single-process`)
  is active. Cap the effective account limit to 1 in Single Process mode,
  display a warning dialog explaining the single-profile limitation when trying
  to add or enable a second account or when enabling Single Process mode with
  multiple existing accounts, and automatically disable extra active accounts
  on startup if Single Process mode is already configured. Add regression tests
  for account creation, browser startup/activation, and performance settings.
- Show the contact or group photo in Linux notifications when the chat name
  contains a slash, such as `Class 25/26`. The photo was saved under the chat
  name, so the slash pointed into a missing subdirectory and the save failed.
  The Flatpak portal backend then sent the notification with no icon at all
  instead of falling back to the app icon like the Freedesktop backend does.
  Replace slashes in the file name, restore the app-icon fallback in the portal
  backend and add regression tests for both.
- Keep notification photos enabled for the whole session in the Flatpak. The
  portal backend turned the icon field off whenever a notification was sent
  without an icon, even when the portal had never rejected one, so a single
  photo that failed to render removed photos from every later notification
  until ZapZap restarted. Now it only learns from fields it actually sent, with
  a regression test.
- Paste images copied with "Copy image" in Chromium-based browsers (Chrome,
  Brave, Vivaldi) (#284, #974). Qt WebEngine gave the page no file for these
  clipboards, and the image normalization on window focus skipped them because
  Qt's `hasText()` is also true when the clipboard only holds URLs. Ctrl+V,
  Shift+Insert and the context menu Paste now read the image bytes directly
  when the clipboard holds an image and no text or copied files, and hand them
  to WhatsApp Web as a file in a paste event, with a drop on the open chat as
  fallback. Everything else still uses the normal paste. The normalization on
  focus is removed, so ZapZap no longer writes to the clipboard when it gains
  focus (#498, #523, #969). Its tests are replaced with tests for the new
  selection rules and for the paste script in a real WebEngine page.
- Paste a clipboard image only once. The image path took the Ctrl+V
  `KeyPress`, but Qt WebEngine had already accepted the `ShortcutOverride`
  and stored a "Paste" edit command, which it sends with the next key down.
  The next key, usually Enter in WhatsApp's media preview, then pasted the
  image a second time. The event filter now also keeps the `ShortcutOverride`
  from Qt WebEngine when the image path will take the `KeyPress`, with a
  regression test.
- Keep the Do Not Disturb fan-out tests from failing while the desktop's Do
  Not Disturb is on. The main window started the real monitor, which read the
  state from the session bus, so the first assertion found every account
  already silenced. The tests now set the state themselves and only check that
  the window starts the monitor.

- Keep the plain-text paste tests from timing out on the macOS CI runner,
  where the first page load of the test process ran past the 15-second
  timeout, probably because it also starts Chromium. The test class now loads
  one page with a 60-second budget of its own before its tests run, and fails
  with its own message if even that page does not load. The testing guide
  describes the pattern.

- Complete the Italian translation. Translate the 269 messages that had none,
  rewrite the 80 fuzzy ones, which were often wrong ("Dictionary catalog
  status" read "Lingua del dizionario"), and fix five translations that were
  wrong, such as "Mostra o nascondi l'applicazione principale Chrome." for
  "Show or hide primary application chrome." and "Candidati a" for "Apply to".
  Recompile the Italian catalog.

- Stop reloading a page every 5 seconds when the proxy refuses the
  credentials. Chromium gives up on such a load with
  `net::ERR_TOO_MANY_RETRIES` after sending the credentials about 30 times,
  and the automatic reload started over, so a missing or wrong proxy password
  made the proxy receive about 6 attempts a second (a wrong one with the real
  user name, which a directory-backed proxy may count as failed logins).
  ZapZap now leaves the error page in place and, when a proxy server is
  configured, shows a notice that points to the proxy settings. Other failures
  keep the 5-second reload. Toasts now also show apostrophes and quotes in
  their message, and screen readers announce them. Add regression tests, one
  of them through a local proxy that refuses every request, translate the
  notice for Italian, Brazilian Portuguese and Turkish and document the manual
  validation.

- Let files dragged onto a chat from outside the Flatpak's shared folders
  reach WhatsApp (#1008). Qt WebEngine handed the page the host path, which
  the sandbox cannot read, so WhatsApp got an empty file and refused it. When
  a dragged file cannot be read, ZapZap now gives Qt WebEngine the paths the
  document portal returns for the key that file managers such as Dolphin put
  in the drag; without that key, or if the portal fails, it refuses the drag
  and shows a notice that points to WhatsApp's attach button and the Flatpak
  permissions. Add regression tests that drop files into a real WebEngine
  page, translate the new notice for Italian, Brazilian Portuguese and Turkish
  and document the manual validation.

- Make images dragged out of ZapZap reach other applications in the Flatpak
  (#522). The sandbox has a private `/tmp`, where Qt WebEngine saved the
  dragged file, so the drop target received a path that does not exist outside
  the sandbox: an empty attachment, or a "file not found" error in a file
  manager. ZapZap now uses `$XDG_RUNTIME_DIR/app/$FLATPAK_ID`, which Flatpak
  already shares with the host under the same path, as its temporary
  directory, so no new filesystem permission is needed. An explicit `TMPDIR`
  is respected. The single-instance socket also lives in the temporary
  directory, so while an instance started before this change is still running
  the private `/tmp` keeps being used and the new launch still finds it. Add
  tests for the selection rules and the bootstrap order.

- Complete the Spanish, French and European Portuguese translations (#1097,
  #1096, #1089) and recompile their catalogs, which the translation pull
  requests left out.

- Stop the repeated-download dialog from saving a permanent block (#1018,
  #1006, #992). Choosing Block, pressing Esc or closing the dialog stored a
  permanent block, after which every later WhatsApp download was refused with
  no dialog to undo it, so only the first download of each session worked
  until the permission was reset in Settings. Those answers now refuse only
  the current request and the dialog appears again; Always allow is still
  remembered and an already saved block can still be cleared with Reset.

- Let later downloads work without restarting ZapZap (#1018). The
  repeated-download protection treated every download after the first one of
  the session as a "multiple download", so once the prompt had been dismissed or answered with
  Block (also the Enter/Escape default), every later download was silently
  cancelled until restart. Only requests that follow another one within two
  seconds now count as a burst that needs the permission; separate downloads
  are always allowed, even with a block saved before the previous fix.
  Update the regression tests accordingly.

- Stop a second instance from opening the profile while an earlier ZapZap
  process still holds it but no longer answers on the single-instance socket
  (#1038). The second instance showed the QR login page and reset the quota
  database. Each instance now takes a lock file in the data directory before
  it creates any WebEngine profile, and exits with a message naming the other
  process when the lock stays taken. A successor started by "Restart
  application" waits up to 10 seconds for the old process to exit, and the
  lock of a crashed or killed process is taken over; the lock never expires
  by age while its process is alive. Add regression tests that run real
  separate instances.

### Removed

- Remove code with no callers: `AddonsManager`, which looked for a
  `features/js` directory that does not exist and injected an empty list on
  every page load, the unused `ExtensionRuntimeManager`, the theme observer
  registry that nothing registered with, and 40 methods, a widget class and
  unused imports reported by `tests/check_unused_code.py` and confirmed to
  have no reference in the code, tests or tools. Persisted settings keys are
  untouched.

### Changed

- Prepare 7.5.2 for publication with dated release notes, a versioned
  comparison link and a user-facing AppStream summary for Flathub.

- Apply items 1 to 6 of `docs/ui-components-audit.md`. Disabled account
  avatars are grayed with Qt image conversion instead of a per-pixel Python
  loop (44 ms to 0.16 ms per avatar). Primitives and repeated settings
  components no longer call `setStyleSheet` per instance: their rules live
  once in `ThemeStylesheet.PRIMITIVES`, selected by dynamic properties, and
  font sizes moved to `QFont`; `Button` no longer connects every instance to
  `theme_changed`, and `ComboBox` no longer applies its popup rules twice.
  Settings rows, the account card, the account menu, the update popover and
  the sidebar use nested layouts instead of container widgets, and
  `SettingsCard.add_subrow` indents the row instead of wrapping it. The
  update popover, the downloads popover and the downloads window are created
  on first use, and the floating panel and integrated selector skip building
  rows while disabled. Feature style rules that the per-instance sheets used
  to override now apply (red validation errors, warning boxes, the setup
  wizard's active step, grid colors); dead rules that would change sizes or
  button looks were removed instead. All eleven settings pages build in
  about 280 ms instead of 500 ms, with about 100 fewer widgets.

- Send diagnostics through `logging` instead of `print()` in the browser,
  accounts, autostart, Portal notifications, crash dump and signal bridge
  modules. The command line feedback of `startup_options` stays on stdout.

- Shorten `AGENTS.md` to a code map, an on-demand reading table, the rules
  and the validation commands. It no longer asks agents to read about 210 KB
  of documentation before every change; only the `In development` section of
  the changelog and the documents that match the task. Add `CLAUDE.md`, which
  imports `AGENTS.md`, so Claude Code reads the same guide.

- Bring the technical documentation in line with the refactored code: turn the
  `docs/README.md` reading list into an on-demand index that also lists the
  memory benchmark, describe the single application input filter in its own
  paragraph, add the injected-script, input-filter, startup-pacing and
  notification-click rules to the maintenance recipes, fix the
  `customizations` description (no extensions), list every `tools/` entry,
  mark steps 1 to 5 of the architecture review as done and list the macOS DMG
  in the README. The development environment rules now live in `AGENTS.md`
  and `docs/testing.md` instead of being repeated in `docs/architecture.md`.

- Add a manual smoke test against the real WhatsApp Web,
  `tools/whatsapp_smoke.py`, kept out of the unittest suite because it needs a
  display, internet and a logged-in account. It opens WhatsApp Web with
  ZapZap's theme controller, in a separate `zapzap-smoke` profile or in a
  closed account's profile, and reports whether the selectors, internal
  modules and title format the injected scripts rely on still exist. The
  probe returns only counts and booleans, never message text or names.
  `tests/test_whatsapp_smoke.py` runs the probe on a synthetic page and
  covers the verdict logic; `docs/whatsapp-boundary.md` explains how to run
  it.

- Remove or merge 43 low-value tests: string checks of the Windows and
  AppImage build scripts and workflows, the obsolete PyInstaller
  `--collect-submodules` check (the macOS spec test covers it), a source scan
  with `inspect.getsource`, a `page_controller.py` text search, font-weight,
  pixel, window-flag and indicator-geometry pins that `offscreen` cannot
  prove, and redundant macOS notification backend cases, which merge from 38
  into 29 tests with the same assertions. `test_windows_packaging.py` and
  `test_component_typography.py` are deleted.

- Split the technical documentation by area to cut what agents read before a
  change: `docs/architecture.md`, `docs/maintenance.md` and
  `docs/testing.md` shrink from 160 KB to 19 KB and keep only layers,
  bootstrap order, release rules, test commands and inventories; each area
  now has one short file in `docs/areas/` with its decisions, invariants,
  pitfalls and tests; `docs/whatsapp-boundary.md` lists every channel and
  fragile WhatsApp Web selector; manual graphical checks move to
  `docs/manual-checks.md`; per-test coverage prose and repeated rules are
  dropped. `tests/test_documentation_structure.py` now inventories
  `docs/areas/` and fails on broken relative links or anchors between
  documents.

- Read and register every injected WhatsApp Web script through one helper
  module, `features/browser/web/page_scripts.py`, instead of six copies of
  the same `QWebEngineScript` setup with three ways of reading files and
  replacing placeholders. Qt's `qwebchannel.js` is now its own
  `DocumentCreation` script rather than being pasted into the theme
  controller source, which keeps the theme script about 16 KB smaller.

- Use one application event filter for all accounts instead of one per
  `WebView`. Every filter installed on `QApplication` costs a Python call for
  each event of the process (about 0.55 µs per filter in a benchmark), so five
  accounts made every event about ten times more expensive than no filter. The
  shared filter discards unrelated event types first and forwards Escape,
  Paste and native gestures only to the view that owns the target widget. The
  update popover's outside-click filter now exists only while the popover is
  visible.
- Space out the first load of accounts started together. The selected account
  loads at once and each other enabled account waits one more second, so the
  renderers do not all compete for CPU and network while the window appears.
  Showing an account that is still waiting loads it immediately, and an
  account added later loads at once. No account is suspended.

- Route every notification click through
  `features/notifications/account_activation.py`. The Portal, Freedesktop,
  Windows and macOS backends each looked up the main window with
  `QApplication.instance().getWindow()` and called the browser themselves;
  they now pass only the account id and, on Linux, the activation token. The
  Freedesktop backend also no longer fails when a click arrives while there
  is no main window. Cover the shared path with regression tests.

- Move everything that talks to WhatsApp Web into a new package,
  `features/browser/whatsapp/`: `WhatsAppSession` registers the injected
  scripts on the account profile, connects the `QWebChannel` bridge and runs
  commands in the loaded document; `commands.py` holds that JavaScript as pure
  functions without Qt (toast, theme, message tone, PDF clicks, account
  selector, chat list, plain-text paste, Escape, new chat, unread counter);
  `bridge.py` turns the page's calls into Qt signals; the scripts and
  `page_scripts.py` moved there from `features/browser/web/`. `WebView` goes
  from 1,426 to about 1,190 lines and keeps the same public methods, so the
  browser shell is unchanged. Packaging (setuptools, macOS spec, Windows
  build) follows the new scripts path. Add `tests/test_whatsapp_session.py`,
  which covers the boundary without a real page.

## [7.5.1] - 2026-10-15

### Added

- Add an experimental opt-in for supplied macOS notification images through
  public UserNotifications communication content, with an image-attachment and
  Qt fallback. Normal installations keep Qt notifications; the native bridge
  loads only with `ZAPZAP_EXPERIMENTAL_NATIVE_NOTIFICATIONS=1`. Native request
  acceptance has not established visible delivery on all Mac installations.
  Cover default routing, exact opt-in and unavailable bridge fallback. Keep each
  request paired with its own account/click callback, bound pending submission
  lifetime, contain asynchronous Qt fallback failures and remove requests on
  close, timeout or shutdown. Respect hidden
  sender photos and existing sound policy without Siri donation. Accept group
  name/photo metadata only when explicitly supplied; the normal WebEngine
  presenter still supplies one image and live group pairing is not implemented.
  Compile the bridge on native Mac builders, declare the messaging activity in
  the bundle and cover lifecycle, privacy, native ABI and portable packaging.
- Improve diagnostic evidence without changing application behavior: explicitly
  distinguish previous-session termination, current Python exceptions and
  unattributed history; preserve structured Chromium versions and UTC times,
  report process flags rather than recomputed preferences, and expose bounded
  Flatpak runtime metadata. Extend existing opt-in traces with content-free
  operation stages. Minimize local crash ZIPs, bound retained ZIPs/fatal history
  and manual tail reads, and remove URL identifiers and unknown flag values.
  Add precision/privacy regressions and document the issue diagnostic matrix,
  resource costs and remaining manual investigation requirements.

### Changed

- Add a troubleshooting note to the README for stickers that keep loading
  forever while WhatsApp's automatic photo download is off. The same guidance
  left the documentation when `docs/technical-documentation.md` was removed.

- Prepare 7.5.1 for publication with dated release notes, a versioned
  comparison link and a user-facing AppStream summary for Flathub.

### Fixed

- Remove native chat frame side margins only in compact chat lists so hover
  and selection highlights enclose the avatar at 85 CSS px (#962). Add a
  WebEngine geometry regression covering the compact threshold, restoration
  and scope, and document manual validation.
- Stop replacing newer clipboard content with an older image when the window
  gains focus (#969, #523). Clipboard images are no longer written back while
  ZapZap already owns the selection, which Wayland still reports right after
  refocus, and a normalized image is discarded if the clipboard changed while
  it was being re-encoded. Images copied in other applications are still
  normalized for pasting (#284) and mixed text clipboards stay untouched
  (#498). Add regression tests and document the manual validation.

## [7.5] - 2026-10-09

### Added

- Attribute unexpected termination reports to the failed process session and
  its loaded Qt/WebEngine/PyQt versions; fingerprint the latest fatal record
  by signal and application frames instead of one generic constant. Preserve
  unknown attribution for legacy, rotated or missing logs.
- Add opt-in bounded WebEngine event/lifecycle traces and process-only A/B
  variants for removing the event override or consuming native gestures.
  Document runtime comparisons and native backtrace collection; default
  gesture and lifecycle behavior is preserved, with no crash workaround.

- Prefer native bottom utility icons for account-selector colors, avoiding
  highlighted conversation tabs without ARIA selection. Retain the last
  sampled color while native actions are temporarily unavailable; extend
  WebEngine theme regressions.

- Keep the integrated account selector icon matched to native WhatsApp rail
  actions when compact New conversation is present; ignore injected icons
  when sampling theme colors and cover light/dark coexistence in WebEngine.

- Show New conversation at the start of the WhatsApp rail only while the
  resizable chat list is at its compact 85 px width. Forward to the original
  action and restore it on expansion or disabling, preserving persisted keys.
  Documented lifecycle and manual checks and added WebEngine regressions.

- Added a Compact chat list action in Appearance that immediately sets active
  accounts' native chat lists to 85 CSS px and enables existing resizing.
  The width is saved per account and remains freely adjustable afterwards,
  without a fixed mode or presentation changes. Added UI/WebEngine regressions,
  translations and technical/manual-validation documentation.

- Lowered the resizable chat list minimum to 85 CSS px, allowing the existing
  edge to reach avatar width without changing native rows, avatar placement,
  chat header, search, filters or selection. Removed the fixed compact mode
  and its Appearance switch; the previous compact preference is left untouched
  but no longer applied. Kept per-account widths and keyboard/reset behavior,
  with regression coverage and updated technical documentation.

- Added an Appearance switch that makes the WhatsApp Web chat list resizable.
  Dragging the edge of the list changes its width, double-clicking restores the
  WhatsApp default, and the width is kept per account across restarts. The edge
  is also a focusable separator: arrow keys, Home and End resize the list and
  Enter restores the default. The width
  is limited so the conversation keeps at least 380 px, and panels opened over
  the list (profile, archived chats, settings) follow it. The new
  `system/resizable_chat_list_enabled` preference is `False` by default and
  applies live to every active account. Translated the new texts into
  Portuguese, Turkish and Chinese, added real WebEngine and settings regression
  tests and updated technical documentation.

- Simplified the floating panel to fill its client area without a rounded card
  border or duplicate close button. Kept native decoration and its close action
  when position is locked, retaining move correction and in-panel unlocking.
  Updated regressions and lifecycle/manual-validation documentation.

- Added floating-panel display modes (always, while the main window is hidden
  or minimized, and on demand), optional stay-on-top, remembered screen position,
  position locking with an in-panel unlock action, and screen-position recovery.
  Kept the footer reachable on smaller screens and macOS tool windows available
  when another application has focus.
  Added direct reopening from View, tray and Appearance without changing the
  mode or enabled preference. Closing dismisses the panel until a new main-window
  visibility cycle or an explicit request. Preserved existing settings and
  independent sidebar/selector behavior; Wayland placement controls explain the
  compositor limitation. Added native/CSR lifecycle regressions, translated
  Portuguese, Turkish and Chinese controls and updated technical/manual-validation documentation.

- Implemented the integrated WhatsApp account selector as one sidebar button
  indicating unread activity in other enabled accounts. Its compact native
  popover omits the current account, lists unread accounts first with counts,
  switches immediately by the original stable ID and closes after selection.
  Reused resilient DOM mounting, icon/theme matching and WebChannel from the
  previous integration, without restoring its outside-sidebar fallback or grid
  navigation. Added DOM, zoom/bridge, lifecycle and controller regression tests
  and updated technical documentation; existing Appearance keys stay unchanged.

- Implemented the Appearance floating monitoring panel as an independent native
  Quick Access window with real account avatars, names, unread counts, active
  selection and a scrollable account list. Reused the previous stable-ID
  activation and existing account, mute, downloads and settings flows, including
  numeric IDs and restoring the hidden main window. Closing only hides the
  panel; preferences and the integrated selector remain independent. Added
  regression coverage and updated lifecycle and manual-validation documentation.

- Added visual-only scaffolding for the next Quick Access iteration: a
  `FloatingMonitoringPanel` permanent monitoring interface and an
  `IntegratedAccountSelector` compact account-navigation interface meant to sit
  over WhatsApp Web. Both are independent components with their own
  show/hide/toggle lifecycle and visibility signal, can be visible at the same
  time, and do not read or depend on the browser sidebar's visibility. Neither
  switches accounts, shows monitoring data, persists state, nor opens or
  closes automatically; that functional wiring is deferred to a later stage.

- Reshaped `FloatingMonitoringPanel`'s internal layout to match the account
  list, "+ New account" row, divider, and Audio/Downloads/Settings footer
  described for the permanent panel, using existing SVG icons (including a
  new `download` icon), `UserIcon` placeholder avatars, `SettingsBadge`
  unread indicators, and `SettingsDivider`. Added a `FloatingAccountEntry`
  scaffold dataclass and `set_accounts`/`clear_accounts` methods that only
  render rows, plus `account_activation_requested`, `add_account_requested`,
  `audio_toggle_requested`, `downloads_requested`, and `settings_requested`
  signals that only emit; none of them read real account data, switch
  accounts, or perform audio/download/settings actions yet.

- Added a "Quick Access" section to Appearance settings with two independent
  switches, disabled by default, that persist whether the
  `FloatingMonitoringPanel` and `IntegratedAccountSelector` scaffolds are
  enabled (`system/floating_monitoring_panel_enabled` and
  `system/integrated_account_selector_enabled`).

- Wired both Quick Access switches to the real scaffold instances:
  `MainWindowController` now owns one `FloatingMonitoringPanel` and
  `BrowserController` owns one `IntegratedAccountSelector` (anchored over
  the WhatsApp Web pages area), applied from the persisted preference at
  startup and toggled live from Appearance settings via
  `set_floating_monitoring_panel_enabled`/
  `set_integrated_account_selector_enabled`. Each switch only shows or hides
  its own scaffold; neither performs real account switching, monitoring
  data, or exclusive mode between the two, and each remains independent from
  the browser sidebar's visibility.

- Added a tray-menu Accounts shortcut that restores ZapZap and opens the
  existing native account overview.

- Added Quick Access controls to Appearance settings, with the existing panel
  enabled by default and three persisted display modes: on demand, while the
  main window is hidden, or always visible. The same panel now optionally
  remembers or locks its position and stays above other windows, preserves all
  subordinate choices while disabled, and migrates the former sidebar-hide
  preference to the closest new mode.

- Added a live Downloads preference for remembering the Save As folder only
  within each account context. Unified destination selection, kept plain Save
  and automatic downloads in the configured folder, and cleared suggestions
  on Escape, context closure and disabling the preference. Added regression
  coverage, translations and lifecycle documentation; removed duplicate obsolete
  Turkish catalog entries that prevented gettext compilation.

- Added a direct WhatsApp profile photo sync action to the account popup on the
  initial user menu, reusing the same authenticated avatar lookup and
  photo-only validation as the account editor without changing the account name.
- Added an optional manual WhatsApp profile photo synchronization action to the
  account editor. It reads one avatar from that account's active WebEngine
  session, validates and normalizes it through the existing embedded avatar
  format, and applies the photo only after explicit confirmation and the
  existing Save action.
- Added plain-text paste inside WhatsApp Web: Ctrl+Shift+V on Linux/Windows
  (Cmd+Shift+V on macOS) now reads only the system clipboard's text
  representation and routes it from a window-level Qt shortcut to the active
  account. The insertion resolves the contenteditable owning the current DOM
  selection, with Chromium's native PasteAndMatchStyle as a fallback, so
  spreadsheet/HTML clipboard content is not pasted as an image while the
  existing Ctrl+V rich-paste behavior remains unchanged.
- Added Ctrl+J as a discoverable View-menu shortcut for opening the full
  downloads history window.
- Added an application-wide persistent mute override with synchronized tray,
  menubar and sidebar controls. It mutes every live WhatsApp Web page and
  internal popup without disabling notifications or overwriting the existing
  notification-sound preference; supported Linux notification backends also
  suppress their own alert sound while the override is active.
- Aligned native window decorations with the explicit ZapZap light/dark theme
  when the installed Qt exposes an application color-scheme override. Auto
  continues to follow the desktop scheme, and older distribution Qt builds
  remain compatible.
- Added a native PyQt6 account overview with lightweight cards that reuse each
  account's persisted avatar and name plus the existing unread counter. The
  overview no longer captures, caches or renders WebView thumbnails and keeps
  account activation on the existing stable-ID path.
- Added a compact floating account button in the top-left corner of the
  browser content area, shown only while the sidebar is hidden. It mirrors the
  active account's avatar, stays anchored on window resize, and opens the
  existing account grid switcher on click, without duplicating any account
  management logic. The button can also be moved by clicking and holding the
  left mouse button; ordinary clicks continue to open the account switcher.
- Replaced the floating account button's direct grid navigation with a compact
  native quick panel. The panel reuses persisted account avatars, names and
  unread counts, activates the selected page directly by stable ID, exposes the
  existing add-account flow, and routes audio, downloads and settings to their
  existing controllers while preserving drag behavior and screen-bound
  positioning.
- Refined the native quick account panel with a compact account search, clearer
  active-account and unread states, header pin/settings shortcuts, and
  vertically arranged quick actions. The pin is local to the panel window;
  search filters only existing account rows and leaves account state and action
  routing unchanged. Expanded the panel width to 320 px for improved spacing.
- Added a dedicated sidebar launcher for Quick Access and an independent Qt
  window presentation that reuses the existing account panel, runtime data and
  action callbacks. The window remains available when the main window or
  sidebar is hidden, updates on account-registry changes, and closes without
  quitting the application; the existing Overview remains unchanged.
- Fixed quick-panel account selection for numeric persisted user IDs by keeping
  the signal argument's original type instead of requiring a string, and kept
  account switching safe in controller harnesses without the optional panel.
- Fixed the missing gettext import used by the main window's mute controls.
- Added an optional WhatsApp Web quick-accounts entry point that appears only
  while the native sidebar is hidden. It reuses the existing WebChannel and
  native account grid, reinserts itself after dynamic DOM changes, and fails
  silently without affecting the WhatsApp page or account lifecycle. It now
  prefers the tall left navigation rail, centers the button horizontally near
  its bottom while leaving room for the WhatsApp profile control, reuses the
  sidebar's `view_grid` icon with live light/dark theme updates, and migrates an
  existing fallback button into that rail when it becomes available.
- Added a sidebar suboption to choose the account shortcut presentation while
  the sidebar is hidden: integrated in WhatsApp or the floating ZapZap button.
  The setting preserves floating as the default and ensures only the selected
  shortcut is shown.
- Added shared recent-download menus to the sidebar and right side of the
  menubar, including native platform file-type icons, per-item progress bars
  and percentages, queued/paused/interrupted/cancelled/blocked/completed
  states, pause/resume/cancel controls, per-item folder access, history
  clearing, the downloads-folder shortcut, localized labels, and a five-second
  automatic popup after direct downloads. File icons are resolved through Qt's
  native file-icon provider on Linux, Windows and macOS, with MIME-theme and
  generic-system fallbacks rather than bundled type artwork.
- Added Chrome-style repeated-download protection for WhatsApp: only the first
  download request in an application session is implicitly allowed; every
  later request requires the shared ask/allow/block permission, so spacing
  automated requests apart cannot bypass the prompt. Remembered decisions can
  be reset in Settings, and a global cap of six active WhatsApp downloads
  queues excess requests. Paused transfers do not occupy an active slot.
- Added download behavior preferences for preserving the existing confirmation
  dialog, saving directly to the selected folder, or asking for a destination
  every time, plus independent opt-in automatic opening for completed PDFs and
  raster images with the system default applications. Both auto-open switches
  remain disabled by default and require verified file content, a compatible
  safe extension and no conflicting server MIME type. Download names and final
  target paths are sanitized/canonicalized to prevent directory traversal and
  symlink escape.
- Refined the download experience with a Chrome-style two-level downloads UI:
  the sidebar and menubar buttons open a compact dropdown limited to the five
  most recent items, while its footer opens a separate small, vertically
  scrollable history window retaining up to 100 recent/session records.
  Hovering a finished row reveals outline-only palette-aware folder and trash
  actions; the trash deletes the downloaded file from disk while keeping its
  history record. Right-click menus expose state-appropriate actions including
  pause/resume/cancel, show-in-folder, delete-file and remove-from-history.
  Active transfers expose a right-side X that cancels into the Cancelled state.
  The history window footer uses icon-only clear-history, downloads-folder and a
  true gear-shaped download-settings shortcut. Active rows show percentage,
  smoothed current
  transfer speed and estimated time remaining. The download button no longer
  overlays a percentage; a proportional circular progress ring is drawn around
  the icon only while the estimated remaining time is greater than five seconds,
  without resizing the button or icon.
- Kept download presentation stable during fast transfers: unstarted requests
  dismissed from the save dialog no longer appear as cancelled, terminal states
  retain their original request position, and long names are middle-elided while
  preserving the extension. PDF, image and other file-type artwork now prefers
  the current desktop MIME icon theme before falling back to Qt's native generic
  file provider.
- Added a Linux/Windows/macOS quality matrix for download and tray regression
  coverage so queueing, path hardening, settings, MIME validation, native file
  presentation and tray interaction behavior are exercised on maintained
  desktop operating systems.
- Changed tray activation to respect each desktop's native contract. On
  Windows/macOS and tray backends that report primary activation, a primary
  click toggles the application window and a context/right click opens the
  menu. Linux StatusNotifier/AppIndicator keeps its native context menu because
  GNOME-style hosts may consume primary/context clicks themselves; when those
  hosts emit their Activate event as Qt Trigger or DoubleClick, ZapZap toggles
  the window without opening a second application-side menu.
- Show native taskbar/dock unread badges on supported Qt platforms, following
  the existing unread-counter preference. Added regression coverage and
  documented the integration and manual validation.
- Added a structured graphics/runtime diagnostic snapshot to the project
  reporting flow, with allowlisted environment data and explicit handling for
  missing GPU, VAAPI, Vulkan, and Flatpak metadata so the report stays robust
  on unsupported or minimal Linux systems.
- Added a complete Simplified Chinese (`zh_CN`) interface translation,
  including the compiled gettext catalog and regression coverage for catalog
  loading, language discovery, fallback behavior, and placeholder integrity.

### Changed

- Hide floating monitoring panel suboptions in Appearance until the panel is
  enabled, preserving their saved values when disabled.

- Simplified the checkout launcher to call FlatpakRunner directly and removed
  unused browser account adapters and the aggregate auto-open-media accessor.
  Preserved download preference migration and all other persisted settings.
  Documented the legacy WebRTC Shield's incoming-candidate-only scope and the
  mismatch with its current UI description, retaining its behavior and option.

- Removed the browser-sidebar presentation radio options from Appearance while
  retaining each installation's saved floating/integrated behavior.
- Removed the mute and downloads icon buttons from the window menu bar while
  keeping mute in the browser sidebar and downloads accessible from the sidebar
  and View menu.
- Updated the testing guide to list all tests in the Ubuntu/Windows/macOS
  quality matrix and distinguish them from the Ubuntu structural checks.
- Clarified that the installed Flatpak is the official Python, Qt and test
  environment, replaced host/virtualenv test instructions with a validated
  reusable Flatpak command, and documented expected host-side PyQt6 import
  failures for maintainers and coding agents.
- Increased the WebEngine integration-test timeout for plain-text paste so
  slower macOS CI startup does not produce a false failure while preserving
  the same real QWebEnginePage behavior check.
- Completed the Turkish interface catalog for currently active UI strings,
  replacing missing and fuzzy entries across reporting, dictionaries,
  donations, update UI, network/rendering settings and related dialogs.
- Extended the internal popup and external link regression tests to cover the
  deferred disposal and the shutdown path that still stopped a page
  reentrantly.
- Expanded the runtime diagnostics report with a privacy-safe graphics section
  covering the active Qt session, GPU topology, VAAPI and Vulkan hints, Flatpak
  metadata, and the effective Chromium flags assembled for the app. The
  structured data is kept in the same report builder and Markdown flow without
  broadening the runtime surface or enabling automatic workarounds.

- Prepared version 7.5 for publication: closed the changelog, aligned its
  comparison link with the release tag, verified distributed gettext catalogs
  and added the user-facing AppStream release summary.

### Removed

- Removed the previous Quick Access popover, floating launcher and injected
  WhatsApp account selector, together with their preference controls, in
  preparation for implementing the floating monitoring panel and integrated
  account selector as separate features.

### Fixed

- Resolve AppImage Qt WebEngine resources, locales and helper paths relative
  to the mounted bundle. Fail packaging when required data is missing; add
  regression coverage and document artifact validation.

- Preserve absolute positioning of virtualized chat rows in compact mode,
  preventing avatar gaps caused by adding normal-flow height to native offsets.
  Keep unread badges anchored and add a WebEngine spacing regression.

- Treat chat lists below 200 CSS px as compact through an HTML attribute,
  hide search/header/filters with CSS, overlay native unread counts on avatars
  and expose contact names as row titles. Compact chat list now restores the
  previous page width on a second click. Added WebEngine regressions and updated
  technical/manual documentation; existing persisted keys remain unchanged.

- Stopped the resizable chat list handle from covering WhatsApp panels that
  open over the chat list edge, such as the emoji, GIF and sticker picker.
  The handle now only takes the pointer where the chat list edge is visible,
  so the line no longer shows on top of those panels and clicks under it reach
  the panel. Added a WebEngine regression; no persisted settings changed.

- Reduced typing stutter in chats: the integrated account selector script no
  longer scans the whole page and forces layout on every DOM change while the
  selector is disabled, ignores composer, message and chat-list updates, and
  reuses the sidebar it already found. ThemeContext discovery coalesces bursts
  of DOM changes with a short timer that also runs in background accounts, and
  the application-wide WebView event filter checks the event type before
  widget ancestry. Added WebEngine and event filter regressions; no persisted
  settings changed.

- Fixed custom JavaScript files not running on WhatsApp Web. Each enabled file
  is now executed through `runJavaScript` instead of an inline `<script>`
  element, which the nonce-based Content Security Policy of the page blocked.
  Files keep their order and shared global scope, and a file with a syntax
  error no longer affects the others; added a WebEngine regression test.

- Kept the integrated account popup anchored above its button after Qt layout
  or live account updates change its height; added resize regression coverage.

- Positioned the integrated account selector popover above its sidebar button,
  aligned to its left edge and constrained to the available screen.

- Disabled the AppImage self-updater on release candidate builds so a candidate
  is no longer replaced in place by the previous stable release.

- Completed the Turkish Quick Access settings translations and removed their
  obsolete fuzzy markers so the shipped catalog passes validation.

- Removed the transparent outer margin from the independent Quick Access window
  so its content uses the full available area.

- Prevented GNOME from treating each Quick Access opening as a new main window
  notification while retaining the system window decoration.

- Kept the independent Quick Access window visible when changing its pin state.

- Restored the main window when an account or quick action is selected from
  Quick Access while ZapZap is hidden.

- Made the independent Quick Access window request the system title bar and
  close control, while preserving the frameless presentation of its anchored
  pop-up.

  clipped navigation containers, with a measured free-slot fallback and
  WebEngine regression checks for visibility, reinsertion and clicking.

- Prevented the integrated overview button from overlapping WhatsApp navigation
  offset. Added layout regression coverage for extra actions and resizing.

- Made the integrated accounts overview icon follow the visible WhatsApp
  navigation icons’ color and dimensions after DOM and theme changes, retaining
  the native theme fallback when no reference icon is available.

- Fixed manual WhatsApp profile photo synchronization ignoring the authenticated
  CDN avatar in the chat-list header. The action now reads the avatar URL from
  that header, downloads its bytes, and converts them to the embedded PNG
  format, without touching the local account name.
- Updated the Portuguese locale entries for the WhatsApp profile photo sync
  action and confirmation dialogs so the new localized strings are applied in
  the Brazilian and European Portuguese catalogs.
- Preserved mixed text/image clipboard formats when ZapZap gains focus so
  spreadsheet copies retain their text representation for Ctrl+Shift+V.
- Kept Linux native title bars under the window manager/compositor's ownership:
  explicit dark/light themes use Qt's native color-scheme hint, Auto releases
  the override back to the system, and ZapZap no longer forces its client-side
  frame merely to mimic a dark server-side decoration.
- Reduced the compact downloads popover by 20 percent horizontally and about
  30 percent vertically while keeping the full downloads window unchanged.
- Avoided accessing the optional Qt NativeGesture event enum when it is not
  exposed by older distribution PyQt6 builds, preventing startup failures on
  those systems while keeping gesture handling enabled where supported.
- Prevented links opened from an internal WhatsApp popup, such as a call
  window, from crashing Qt WebEngine by deferring the popup disposal until
  after its navigation request has been processed. Closing the window from
  inside the navigation callback hid its view and made Chromium discard the
  web contents of the navigation still in flight.
- Prevented a popup whose internal window cannot be created during shutdown
  from stopping its page inside the same navigation callback.
- Logged why the Freedesktop notification backend is unavailable instead of
  disabling desktop notifications silently. The three early returns of the
  D-Bus connection setup (no session bus, `org.freedesktop.Notifications` not
  registered, signal subscription failure), the runtime `Notify` and
  `CloseNotification` failures, and the facade fallback to no backend now emit
  a warning; the notification sound kept playing from the WhatsApp Web page,
  so the missing balloons looked like a desktop problem. Added regression
  coverage and documented the manual validation.

## [7.4.5] - 2026-09-23

### Added

- Show native taskbar/dock unread badges on supported Qt platforms, following
  the existing unread-counter preference. Added regression coverage and
  documented the integration and manual validation.
- Remembered, in memory only and for the currently open conversation, the last
  directory picked with a download's "Save as", suggesting it as the initial
  directory for the next downloads of the same conversation; plain "Save"
  keeps its default behavior and does not update this state. The state is
  discarded when the conversation closes, the window closes, or the app quits,
  and never touches the persisted global download directory.
- Added a structured graphics/runtime diagnostic snapshot to the project
  reporting flow, with allowlisted environment data and explicit handling for
  missing GPU, VAAPI, Vulkan, and Flatpak metadata so the report stays robust
  on unsupported or minimal Linux systems.

### Fixed

- Prevented links opened from an internal WhatsApp popup, such as a call
  window, from crashing Qt WebEngine by deferring the popup disposal until
  after its navigation request has been processed. Closing the window from
  inside the navigation callback hid its view and made Chromium discard the
  web contents of the navigation still in flight.
- Prevented a popup whose internal window cannot be created during shutdown
  from stopping its page inside the same navigation callback.
- Logged why the Freedesktop notification backend is unavailable instead of
  disabling desktop notifications silently. The three early returns of the
  D-Bus connection setup, runtime notification failures, and the facade
  fallback to no backend now emit a warning; the notification sound kept
  playing from the WhatsApp Web page, so missing balloons looked like a
  desktop problem. Added regression coverage and documented the manual
  validation.

### Changed

- Extended the internal popup and external link regression tests to cover the
  deferred disposal and the shutdown path that still stopped a page
  reentrantly.
- Expanded the runtime diagnostics report with a privacy-safe graphics
  section covering the active Qt session, GPU topology, VAAPI and Vulkan
  hints, Flatpak metadata, and the effective Chromium flags assembled for the
  app. The structured data is kept in the same report builder and Markdown
  flow without broadening the runtime surface or enabling automatic
  workarounds.

## [7.4.4] - 2026-09-01

### Added

- Added a read-only clipboard diagnostics collector for reproducing browser,
  LibreOffice, and desktop clipboard interoperability problems without storing
  clipboard payload contents.

### Fixed

- Prevented external conversation links from crashing Qt WebEngine by avoiding
  a reentrant stop while its navigation request is still being processed.

## [7.4.3] - 2026-08-30

### Added

- Added Default, Compatibility, and automatically detected Manual rendering
  profiles while retaining every advanced performance control, including new
  GPU video-buffer and zero-copy compatibility switches.
- Added an in-app, privacy-preserving problem reporter with a localized,
  mandatory review, sanitized crash preparation, bounded local history,
  Markdown copying, and a safe handoff to GitHub for account-authenticated
  publication.
- Added a cross-platform Qt WebEngine dictionary manager with verified
  downloads from the official catalog, offline cache, local imports, removal,
  progress, cancellation, search, filters, and accessible active-language
  management.

### Changed

- Expanded interface scale choices from 50% through 200% to use 5% increments
  while preserving the existing global scale setting and restart behavior.
- Added a dedicated Conventional Commits guide and required every code or
  structural change to include a copy-ready commit suggestion.
- Moved managed spell-check dictionaries to one application-owned data
  directory and non-destructively migrate valid dictionaries from legacy
  package or custom locations before Qt WebEngine starts. Package catalogs
  remain in place only when a matching manifest proves they are complete;
  partial catalogs use the managed store, provision only the system-language
  dictionary, and leave every other download user-driven.
- Adopted versioned development cycles so new work identifies itself with the
  next numeric version while release builds retain the version being published.
- Allowed the documentation validator to verify both an active development
  cycle and the documented closed-release state used for publication.

### Fixed

- Kept WhatsApp voice and video call pop-ups inside authenticated ZapZap
  windows while continuing to hand external links to the default browser and
  cleaning every temporary or internal WebEngine page. Page-requested closure
  now closes the native popup, while unsafe manual closure is blocked with clear
  guidance to use WhatsApp's End call action.
- Selected the native Qt display backend automatically on Linux, using Wayland
  for Wayland sessions and XCB for X11 while preserving explicit environment,
  command-line, user fallback, and Flatpak behavior.
- Restored client-side decorated windows correctly after hiding them with
  Ctrl+W, including their normal, maximized, or fullscreen state.
- Matched the client-side Adwaita close button to the neutral gray
  window-control palette instead of displaying it in red on GNOME.

### Removed

- Removed bundled Qt WebEngine dictionaries from AppImage and Snap and the
  inherited dictionary directory from Flatpak; official packages now provision
  the system language into writable data and leave other downloads to the user.
- Removed the experimental desktop-sharing picker after Wayland portal and
  PipeWire sessions caused unbounded memory growth; the existing WebEngine
  permission flow remains unchanged while the integration is redesigned.

## [7.4.2] - 2026-08-14

### Fixed

- Prevented invalid HTTP cache limits from stopping startup by repairing stored
  values and falling back to Qt's automatic cache management.
- Prevented malformed Qt-facing settings from aborting startup or account
  loading by repairing scale, window state, cache type, tray theme, zoom,
  spellcheck, proxy, theme, and download parameters with scoped fallbacks.
- Kept failed proxy changes pending with visible feedback while preserving the
  previously active proxy, and isolated a failed WebEngine profile so other
  accounts can still load and the failed account can be retried.
- Connected the persistent-cookies preference to each WebEngine profile and
  migrated the JavaScript memory-limit selector to the startup flag while
  keeping its legacy key synchronized.

### Added

- Added a sidebar shortcut for WhatsApp Web's native app lock, keeping lock
  setup and authentication entirely inside WhatsApp.
- Added this changelog as the mandatory source of truth for all project changes
  and additions.
- Added strict proxy isolation for explicit HTTP and SOCKS5 proxies, using
  Chromium's native policy to block non-proxied WebRTC UDP after restart.

### Changed

- Applied the global proxy before any functional WebEngine profile is created
  and kept proxy failures fail-closed without a direct-connection fallback.

### Removed

- Removed misleading per-account proxy settings and proxy changes during
  account switching; all accounts now use the single global proxy.

## [7.4.1] - 2026-08-12

### Added

- Added an update indicator with release details and quick access to release
  notes and downloads.

### Changed

- Improved reliability when ZapZap is closed by the operating system.
- Included performance improvements.

[7.5.4]: https://github.com/rafatosta/zapzap/compare/7.5.3...HEAD
[7.5.3]: https://github.com/rafatosta/zapzap/compare/7.5.2...7.5.3
[7.5.2]: https://github.com/rafatosta/zapzap/compare/7.5.1...7.5.2
[7.5.1]: https://github.com/rafatosta/zapzap/compare/7.5...7.5.1
[7.5]: https://github.com/rafatosta/zapzap/compare/7.4.5...7.5
[7.4.5]: https://github.com/rafatosta/zapzap/compare/7.4.4...7.4.5
[7.4.4]: https://github.com/rafatosta/zapzap/compare/7.4.3...7.4.4
[7.4.3]: https://github.com/rafatosta/zapzap/compare/7.4.2...7.4.3
[7.4.2]: https://github.com/rafatosta/zapzap/compare/7.4.1...7.4.2
[7.4.1]: https://github.com/rafatosta/zapzap/releases/tag/7.4.1
