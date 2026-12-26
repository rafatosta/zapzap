"""Read and register the JavaScript that ZapZap injects into WhatsApp Web.

Every script lives in ``scripts/`` next to this module. Placeholders are
replaced in a single pass, so a value that contains another placeholder is
never expanded again.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Mapping, Optional

from PyQt6.QtCore import QFile, QTextStream
from PyQt6.QtWebEngineCore import QWebEngineScript

SCRIPTS_DIR = Path(__file__).resolve().parent / "scripts"
WEB_CHANNEL_SCRIPT_NAME = "zapzap_qwebchannel"

InjectionPoint = QWebEngineScript.InjectionPoint
ScriptWorldId = QWebEngineScript.ScriptWorldId

_SCRIPT_SOURCES: dict[Path, str] = {}
_PLACEHOLDER_PATTERNS: dict[tuple[str, ...], re.Pattern[str]] = {}
_WEB_CHANNEL_SOURCE: Optional[str] = None


def read_script(
    file_name: str,
    placeholders: Optional[Mapping[str, str]] = None,
) -> str:
    """Return the source of ``scripts/<file_name>`` with placeholders replaced.

    Raises ``OSError`` when the file cannot be read.
    """
    script_path = SCRIPTS_DIR / file_name
    source = _SCRIPT_SOURCES.get(script_path)
    if source is None:
        source = script_path.read_text(encoding="utf-8")
        _SCRIPT_SOURCES[script_path] = source
    if not placeholders:
        return source
    keys = tuple(placeholders)
    pattern = _PLACEHOLDER_PATTERNS.get(keys)
    if pattern is None:
        pattern = re.compile("|".join(re.escape(key) for key in keys))
        _PLACEHOLDER_PATTERNS[keys] = pattern
    return pattern.sub(lambda match: placeholders[match.group(0)], source)


def install_script(
    profile,
    name: str,
    source: str,
    *,
    injection_point: InjectionPoint = InjectionPoint.DocumentReady,
    runs_on_subframes: bool = False,
    world: ScriptWorldId = ScriptWorldId.MainWorld,
) -> QWebEngineScript:
    """Register ``source`` on ``profile``, replacing scripts with the same name."""
    remove_scripts(profile, name)
    script = QWebEngineScript()
    script.setName(name)
    script.setInjectionPoint(injection_point)
    script.setRunsOnSubFrames(runs_on_subframes)
    script.setWorldId(world)
    script.setSourceCode(source)
    profile.scripts().insert(script)
    return script


def remove_scripts(profile, name: str) -> None:
    """Remove every script registered on ``profile`` under ``name``."""
    collection = profile.scripts()
    for script in collection.find(name):
        collection.remove(script)


def web_channel_source() -> str:
    """Return Qt's ``qwebchannel.js``, which defines ``QWebChannel``."""
    global _WEB_CHANNEL_SOURCE
    if _WEB_CHANNEL_SOURCE is None:
        file = QFile(":/qtwebchannel/qwebchannel.js")
        if not file.open(QFile.OpenModeFlag.ReadOnly):
            raise RuntimeError(file.errorString())
        try:
            _WEB_CHANNEL_SOURCE = QTextStream(file).readAll()
        finally:
            file.close()
    return _WEB_CHANNEL_SOURCE


def install_web_channel(profile) -> QWebEngineScript:
    """Define ``QWebChannel`` before any ZapZap script that talks to Python."""
    return install_script(
        profile,
        WEB_CHANNEL_SCRIPT_NAME,
        web_channel_source(),
        injection_point=InjectionPoint.DocumentCreation,
    )
