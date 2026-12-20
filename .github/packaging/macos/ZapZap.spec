"""Repository-relative Mac bundle; build-native.sh and build-icon.sh run first."""
import ast
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

source = Path(SPECPATH).resolve().parents[2]
module = ast.parse((source / "zapzap" / "__init__.py").read_text(encoding="utf-8"))
version = next(
    ast.literal_eval(node.value)
    for node in module.body
    if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)
)
bridge = source / "build" / "native" / "libZapZapNotifications.dylib"
if not bridge.is_file():
    raise SystemExit("Run .github/packaging/macos/build-native.sh before PyInstaller")
icon = source / "build" / "icon" / "ZapZap.icns"
if not icon.is_file():
    raise SystemExit("Run .github/packaging/macos/build-icon.sh before PyInstaller")

a = Analysis(
    [str(source / "zapzap" / "__main__.py")],
    pathex=[str(source)],
    binaries=[(str(bridge), "zapzap/features/notifications")],
    datas=[
        (str(source / "zapzap" / "po"), "zapzap/po"),
        (str(source / "zapzap" / "assets"), "zapzap/assets"),
        (str(source / "zapzap" / "features" / "browser" / "whatsapp" / "scripts"),
         "zapzap/features/browser/whatsapp/scripts"),
    ],
    hiddenimports=collect_submodules("zapzap.features.settings.pages")
        + ["zapzap.features.notifications.macos_native_notifications"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name="ZapZap", console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ZapZap")
app = BUNDLE(
    coll, name="ZapZap.app", bundle_identifier="ZapZap", icon=str(icon),
    info_plist={
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "NSHighResolutionCapable": True,
        "NSUserActivityTypes": ["INSendMessageIntent"],
        # Without these keys macOS denies capture without asking (#993).
        "NSMicrophoneUsageDescription":
            "ZapZap uses the microphone for WhatsApp voice messages and calls.",
        "NSCameraUsageDescription":
            "ZapZap uses the camera for WhatsApp video calls and photos.",
    },
)
