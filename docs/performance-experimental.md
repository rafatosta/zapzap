# Experimental performance settings

Experimental performance settings can change how QtWebEngine and Chromium use
the GPU, memory, and processes. Restart ZapZap after changing an option when the
restart prompt is shown.

## Rendering profiles

The rendering profile is a convenience layer over the existing GPU and
rendering switches. All advanced controls remain visible and editable. The
effective values are the source of truth: ZapZap reports **Default** or
**Compatibility** only when every controlled setting matches that preset, and
reports **Manual** otherwise. This preserves settings created by older versions
without a migration or a separate mode marker. Editing a controlled switch
immediately recalculates the profile; recreating an exact preset selects it
again automatically.

Both presets keep the automatic multi-GPU workaround enabled and leave cache,
process, JavaScript memory, background, accessibility, zoom, proxy, Wayland and
account preferences unchanged. Their exact controlled values are:

| Setting | Default | Compatibility |
|---|---:|---:|
| In-process GPU | off | off |
| Disable GPU | off | off |
| Automatic multi-GPU workaround | on | on |
| Disable GPU VSync | off | off |
| Force software rendering | off | off |
| Disable GPU memory buffer for video | off | on |
| Disable zero-copy | off | on |
| Use software video decoding | off | on |
| Force GBM | off | off |

Compatibility therefore adds
`--disable-gpu-memory-buffer-video-frames`, `--disable-zero-copy`, and
`--disable-accelerated-video-decode` at the next application start. It does not
add `--disable-gpu`, set `QT_OPENGL=software`, or change the Chromium process
model. Existing unrelated Chromium flags and ZapZap's mandatory flags remain
in place.

## How the Chromium flags are composed

At every start ZapZap builds `QTWEBENGINE_CHROMIUM_FLAGS` from the flags it was
started with, the hidden `QTWEBENGINE_CHROMIUM_FLAGS` setting and the options
above. It keeps the value it was started with in `ZAPZAP_ORIGINAL_CHROMIUM_FLAGS`
(empty when there was none). The restart bar starts a new process that inherits
the environment of the old one, and that new process composes from the saved
value, not from the flags the previous process built. Turning an option off and
restarting from the bar therefore removes its flag without a cold start. This
covers only the Chromium flags: the environment variables that some options
set (`QT_OPENGL=software` for **Force software rendering**,
`QTWEBENGINE_FORCE_USE_GBM`, `QT_ACCESSIBILITY`) are still inherited by the
new process and go away only at a cold start.

## HTTP cache size

The cache size is expressed in MiB because Qt receives a byte count calculated
with 1024 × 1024. `0 MiB` lets Qt manage the limit automatically. The largest
selectable value is `2047 MiB`, which keeps the byte count within the signed
32-bit range accepted by `QWebEngineProfile`. Older or corrupted values outside
that range are repaired to automatic mode during loading; if Qt still rejects
the setting, ZapZap retries with automatic mode and continues startup.
Unsupported cache-type values are repaired to disk cache. If Qt rejects the
selected type, ZapZap also retries with disk cache without stopping the account.

## Persistent cookies and JavaScript memory

**Persistent cookies** now maps directly to the persistent-cookie policy of
every account profile. If Qt rejects that policy, ZapZap preserves Qt's
persistent default so profile creation can continue.

The JavaScript memory selector stores its current stable index and synchronizes
the legacy MiB key for compatibility. At the next full restart, the selected
numeric value becomes Chromium's `--max-old-space-size` setting; **Automatic**
does not add a memory-limit flag.

Chromium keeps only one `--js-flags` switch, so ZapZap puts every V8 flag in a
single one: the memory limit, the predictable GC schedule and the V8 flags of
any `--js-flags` switch you already pass, yours first. With more than one V8
flag the value is quoted, for example
`--js-flags="--max-old-space-size=1024 --predictable-gc-schedule"`; Qt WebEngine
removes the quotes before passing the value on.

## Software video decoding

Enable **Use software video decoding** when:

- a video plays audio but does not show an image;
- the video area appears white or black;
- the interface flickers when a video opens;
- GIFs or status media are not rendered;
- ZapZap closes while playing media.

This option adds `--disable-accelerated-video-decode` to QtWebEngine's Chromium
flags at the next application start, regardless of whether ZapZap is installed
through Flatpak, DEB, RPM, AppImage, Snap, or run from source. It does not
disable all GPU acceleration. Software decoding can increase CPU usage and
battery consumption, so leave the option disabled unless it is needed as a
compatibility workaround.

## Force GBM

**Force GBM** starts QtWebEngine with `QTWEBENGINE_FORCE_USE_GBM=1`, a known
workaround for typing lag on NVIDIA under Wayland. ZapZap sets it only in a
Wayland session, including when Qt itself runs through XWayland. On X11 the
switch stays saved but has no effect, because forcing GBM there crashed the
WebEngine GPU process at startup (#1061). A value set outside ZapZap is kept.

## Screen sharing

Screen sharing is not on this page: it is controlled by **Screen sharing**
and **Screen with audio** in **Permissions > Sharing** (both on by default since 7.5.3).
With either one on, ZapZap starts with screen capture on and shares without
asking; with both off, calls cannot share the screen. This section documents
what turning it on does to startup, since it carries the same risks as the
options on this page. Qt WebEngine ships with screen capture turned off;
without it, clicking "Share screen" does nothing.

Turning capture on alone was not safe in testing. On Fedora KDE Plasma
(Wayland) with Mesa on AMD and Qt 6.11.2, ending a call in WhatsApp's separate
call window then made ZapZap's main process grow by about 1 GB a second, even
when the screen was never shared; one run reached the kernel's out-of-memory
killer. Started with `EGL_PLATFORM=surfaceless`, the same calls kept memory
stable. Other GPUs and drivers are untested, and one report in #848 saw a
blank window with `surfaceless` on an Intel and NVIDIA laptop.

The choice takes effect at the next start (the Permissions page shows the
restart bar). ZapZap decides then, by platform:

| Platform | Startup environment | Screen capture |
|---|---|---|
| Linux, Wayland, `EGL_PLATFORM` unset | `EGL_PLATFORM=surfaceless` | on |
| Linux, Wayland, `EGL_PLATFORM=surfaceless` already set | unchanged | on |
| Linux, Wayland, another `EGL_PLATFORM` value | `EGL_PLATFORM=surfaceless` | on |
| Linux, X11 | unchanged | off (untested there) |
| Windows, macOS | unchanged | on |

Sessions can carry `EGL_PLATFORM=wayland` without the user choosing it, so
another value is replaced too. ZapZap keeps the value it replaced (empty when
there was none) in `ZAPZAP_PREVIOUS_EGL_PLATFORM` and puts it back at the next
start with the option off, including a restart from the restart bar, which
inherits the environment. Programs that ZapZap
starts while the option is on, such as the browser for a link on a native
package, inherit `EGL_PLATFORM=surfaceless` as well (inferred from the code,
not tested); in Flatpak links open through the desktop portal instead.

If the window stays blank after turning screen sharing on, open Settings from
the sidebar or tray, turn both screen switches off in Permissions, then
restart. When Settings cannot be reached, quit ZapZap and set
`screen_contents=false` and `screen_contents_audio=false` under
`[permissions]` (the `auto_grant` group) in `ZapZap/ZapZap.conf` in the
configuration folder (inside `~/.var/app/com.rtosta.zapzap/config/` on
Flatpak).

On Linux under Wayland, screen sharing also adds `--disable-gpu`, as if
**Disable GPU** were on, without changing that switch. In 7.5.2 the
surfaceless setup alone left the page blank on an Intel and NVIDIA laptop
with an HDMI display connected; with the GPU off, both the page and sharing
worked there. Rendering then runs in software and uses more CPU. An in-app
restart composes the flags from the value ZapZap was started with, so turning
sharing off gives the GPU back; a `--disable-gpu` chosen by the user stays. Ending a call in this mode has not been tested on the Mesa/AMD
setup where the memory growth happened.

Screen sharing is one of the most requested features, so since 7.5.3 both
switches are on by default and **Allow all** includes them, at the cost of
GPU acceleration on Linux under Wayland. Up to 7.5.2 the first-run setup
saved both as off, which does not tell a choice from the old default, so at
the first 7.5.3 start both are turned on once and
`permissions/screen_sharing_default_on` is recorded; after that the user's
switches are kept. To get the GPU back, turn both off and restart.

During 7.5.2 development this was a separate **Enable screen sharing** switch
in this page (`performance/screen_sharing`). That key is removed in the same
one-time step.

On Wayland, sharing still asks for the choice in the desktop portal. System audio is not
shared on Linux: Qt WebEngine captures it only on Windows, as reported in #848
(not verified here).
