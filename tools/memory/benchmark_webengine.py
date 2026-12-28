#!/usr/bin/env python3
"""Measure the real QtWebEngine process-tree memory with synthetic pages."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from tools.memory.memory_metrics import (  # noqa: E402
    PROCESS_TYPE_ORDER,
    SCHEMA_VERSION,
    collect_process_tree,
    distribution,
)


WORKER_MARKER = "ZAPZAP_WEBENGINE_MEMORY_WORKER="
SIDEBAR_ROWS = 300
MAIN_MESSAGES = 500
SYNTHETIC_BASE_URL = "http://localhost/"


class BenchmarkError(RuntimeError):
    pass


def parse_accounts(value: str) -> list[int]:
    try:
        accounts = sorted({int(item) for item in value.split(",")})
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "accounts must be comma-separated positive integers"
        ) from error
    if not accounts or accounts[0] < 1:
        raise argparse.ArgumentTypeError("accounts must be positive")
    return accounts


def build_synthetic_html(
    side_rows: int = SIDEBAR_ROWS,
    main_messages: int = MAIN_MESSAGES,
) -> str:
    previews = (
        "See you tomorrow at 9",
        "The invoice was attached",
        "Can you review the draft?",
        "Meeting confirmed",
        "Thanks for the update!",
        "I will call you later",
        "Everything is ready",
        "Please check the group",
        "New message in the project",
        "Ok, sending it now",
    )
    rows = []
    for index in range(side_rows):
        unread = (
            f'<span class="unread">{index % 9 + 1}</span>'
            if index % 4 == 0 else ""
        )
        active = " active" if index == 0 else ""
        rows.append(
            f'<div class="chat-row{active}" data-row="{index}">'
            f'<div class="avatar" style="background:hsl({(index * 37) % 360} '
            f'55% 45%)"></div>'
            f'<div class="chat-body">'
            f'<div class="chat-line"><span class="chat-name">Contact '
            f'{index + 1}</span><span class="chat-time">'
            f'{8 + (index % 12):02d}:{index % 60:02d}</span></div>'
            f'<div class="chat-line"><span class="chat-preview">'
            f'{previews[index % len(previews)]}</span>{unread}</div>'
            f'</div></div>'
        )

    messages = []
    for index in range(main_messages):
        outgoing = " outgoing" if index % 3 else ""
        status = "&#10003;&#10003;" if outgoing else ""
        text = previews[(index * 5) % len(previews)]
        messages.append(
            f'<div class="message-row{outgoing}" data-message="{index}">'
            f'<div class="bubble"><span class="message-text">{text} '
            f'#{index + 1}</span><span class="message-meta">'
            f'{9 + (index % 12):02d}:{index % 60:02d} {status}</span></div>'
            f'</div>'
        )

    style = """
* { box-sizing: border-box; }
html, body, #app { margin: 0; height: 100%; font-family: sans-serif; }
body { background: #e9edef; color: #111b21; }
#app { display: flex; }
#side { width: 30%; min-width: 280px; display: flex; flex-direction: column;
        background: #fff; border-right: 1px solid #d1d7db; }
#side-header, .main-header { height: 56px; display: flex; align-items: center;
        padding: 0 16px; font-weight: 600; background: #f0f2f5;
        border-bottom: 1px solid #d1d7db; }
#chat-list { flex: 1; overflow-y: auto; }
.chat-row { display: flex; gap: 10px; padding: 10px 12px; min-height: 64px;
        border-bottom: 1px solid #e9edef; }
.chat-row.active { background: #f0f2f5; }
.avatar { width: 44px; height: 44px; border-radius: 50%; flex: none; }
.chat-body { flex: 1; min-width: 0; }
.chat-line { display: flex; justify-content: space-between; gap: 8px;
        line-height: 1.35; }
.chat-name { font-weight: 600; }
.chat-preview { color: #667781; white-space: nowrap; overflow: hidden;
        text-overflow: ellipsis; }
.unread { background: #25d366; color: #fff; border-radius: 999px;
        padding: 0 6px; font-size: 11px; }
#main { flex: 1; display: flex; flex-direction: column; background: #efeae2; }
#messages { flex: 1; overflow-y: auto; padding: 16px 7%; display: flex;
        flex-direction: column; gap: 6px; }
.message-row { display: flex; }
.message-row.outgoing { justify-content: flex-end; }
.bubble { max-width: 65%; background: #fff; border-radius: 8px;
        padding: 6px 8px; box-shadow: 0 1px 1px rgba(0, 0, 0, .12);
        display: flex; gap: 8px; align-items: flex-end; }
.message-row.outgoing .bubble { background: #d9fdd3; }
.message-text { font-size: 14px; }
.message-meta { font-size: 10px; color: #667781; white-space: nowrap; }
.composer { height: 62px; display: flex; align-items: center; padding: 0 16px;
        background: #f0f2f5; border-top: 1px solid #d1d7db; color: #667781; }
"""
    script = """
window.addEventListener('load', function () {
  var list = document.getElementById('messages');
  if (list) list.scrollTop = list.scrollHeight;
  document.body.dataset.ready = '1';
});
"""
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        "<title>ZapZap Synthetic WhatsApp Memory Page</title>\n"
        f"<style>{style}</style>\n"
        "</head>\n"
        "<body>\n"
        '<div id="app">\n'
        '  <div id="side">\n'
        '    <div id="side-header">Chats</div>\n'
        '    <div id="chat-list">\n'
        + "".join(rows)
        + "\n    </div>\n"
        "  </div>\n"
        '  <div id="main">\n'
        '    <div class="main-header">Synthetic Conversation</div>\n'
        '    <div id="messages">\n'
        + "".join(messages)
        + "\n    </div>\n"
        '    <div class="composer"><span>Type a message</span></div>\n'
        "  </div>\n"
        "</div>\n"
        f"<script>{script}</script>\n"
        "</body>\n"
        "</html>\n"
    )


def collect_base_metadata() -> dict:
    """Stdlib-only parent metadata; PyQt versions are added from workers."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = None
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "kernel": platform.release(),
        "commit": commit,
        "pid": os.getpid(),
    }


def collect_worker_metadata() -> dict:
    """Collect runtime versions inside the worker process that imports PyQt6."""
    from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
    from PyQt6.QtWebEngineCore import (
        qWebEngineChromiumVersion,
        qWebEngineVersion,
    )

    return {
        "pyqt": PYQT_VERSION_STR,
        "qt": QT_VERSION_STR,
        "qtwebengine": qWebEngineVersion(),
        "chromium": qWebEngineChromiumVersion(),
        "qt_qpa_platform": os.environ.get("QT_QPA_PLATFORM"),
        "sandbox_disabled": (
            os.environ.get("QTWEBENGINE_DISABLE_SANDBOX") == "1"
        ),
        "chromium_flags": os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS"),
        "worker_pid": os.getpid(),
    }


def _unavailable_totals() -> dict:
    return {
        "process_count": None,
        "rss_bytes": None,
        "pss_bytes": None,
        "uss_bytes": None,
    }


def run_worker(
    account_count: int,
    timeout: float,
    settle_ms: int,
) -> dict:
    """Run one real QtWebEngine scenario inside a fresh worker process."""
    if account_count < 1:
        raise BenchmarkError("account_count must be positive")

    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(["zapzap-webengine-memory"])
    app.setApplicationName("zapzap-webengine-memory")
    app.setOrganizationName("ZapZap")
    with ExitStack() as cleanup:
        return _measure_pages(app, QWebEngineView, cleanup, account_count, timeout, settle_ms)


def _measure_pages(app, view_factory, cleanup, account_count, timeout, settle_ms):
    from PyQt6 import sip
    from PyQt6.QtCore import QEventLoop, QTimer, QUrl
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile

    scenario_started = time.perf_counter()
    load_results = {}
    pending = set(range(1, account_count + 1))
    load_loop = QEventLoop()

    def on_load_finished(index, ok):
        load_results[index] = bool(ok)
        pending.discard(index)
        if not pending:
            load_loop.quit()

    html = build_synthetic_html()
    base_url = QUrl(SYNTHETIC_BASE_URL)
    load_started = time.perf_counter()
    for index in range(1, account_count + 1):
        view = view_factory()
        # LIFO cleanup also releases pages before profiles on load failure.
        cleanup.callback(sip.delete, view)
        view.resize(1280, 800)
        profile = QWebEngineProfile(
            f"zapzap-memory-{os.getpid()}-account-{index}", view
        )
        cleanup.callback(sip.delete, profile)
        page = QWebEnginePage(profile, view)
        cleanup.callback(sip.delete, page)
        view.setPage(page)
        view.loadFinished.connect(
            lambda ok, account_index=index: on_load_finished(
                account_index, ok
            )
        )
        view.show()
        view.setHtml(html, base_url)

    if pending:
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(load_loop.quit)
        timer.start(max(1, int(timeout * 1000)))
        load_loop.exec()
        timer.stop()
    load_elapsed_ms = (time.perf_counter() - load_started) * 1000
    if pending:
        raise BenchmarkError(
            f"accounts_{account_count}: loadFinished timed out after "
            f"{timeout:g}s for accounts {sorted(pending)}"
        )
    failed = [index for index, ok in load_results.items() if not ok]
    if failed:
        raise BenchmarkError(
            f"accounts_{account_count}: loadFinished failed for accounts "
            f"{sorted(failed)}"
        )

    if settle_ms > 0:
        settle_loop = QEventLoop()
        settle_timer = QTimer()
        settle_timer.setSingleShot(True)
        settle_timer.timeout.connect(settle_loop.quit)
        settle_timer.start(settle_ms)
        settle_loop.exec()
        settle_timer.stop()
    app.processEvents()

    tree = collect_process_tree(os.getpid())
    elapsed_ms = (time.perf_counter() - scenario_started) * 1000
    if tree is None:
        processes = None
        by_type = None
        totals = _unavailable_totals()
        proc_available = False
    else:
        processes = tree["processes"]
        by_type = tree["by_type"]
        totals = tree["totals"]
        proc_available = True

    scenario = {
        "name": f"accounts_{account_count}",
        "accounts": account_count,
        "load_finished": True,
        "load_elapsed_ms": load_elapsed_ms,
        "settle_ms": settle_ms,
        "elapsed_ms": elapsed_ms,
        "proc_available": proc_available,
        "processes": processes,
        "by_type": by_type,
        "totals": totals,
        "metrics": {
            "rss_bytes": totals.get("rss_bytes"),
            "pss_bytes": totals.get("pss_bytes"),
            "uss_bytes": totals.get("uss_bytes"),
            "process_count": totals.get("process_count"),
            "elapsed_ms": elapsed_ms,
            "load_elapsed_ms": load_elapsed_ms,
        },
    }

    return {
        "metadata": collect_worker_metadata(),
        "scenario": scenario,
    }


def _worker_command(account_count: int, timeout: float, settle_ms: int):
    return [
        sys.executable,
        str(Path(__file__).resolve()),
        "--_worker",
        "--accounts",
        str(account_count),
        "--timeout",
        str(timeout),
        "--settle-ms",
        str(settle_ms),
    ]


def run_campaign(args) -> dict:
    """Run every scenario/repetition in a fresh isolated worker process."""
    runs = []
    first_worker_metadata = {}
    for repeat_index in range(1, args.repeat + 1):
        scenarios = []
        worker_metadata = None
        for account_count in args.accounts:
            environment = os.environ.copy()
            environment.setdefault("QT_QPA_PLATFORM", "offscreen")
            environment.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
            environment.setdefault(
                "QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu"
            )
            with tempfile.TemporaryDirectory(
                prefix="zapzap-webengine-memory-xdg-"
            ) as temp_root:
                for variable, directory in (
                    ("XDG_CACHE_HOME", "cache"),
                    ("XDG_CONFIG_HOME", "config"),
                    ("XDG_DATA_HOME", "data"),
                    ("XDG_STATE_HOME", "state"),
                ):
                    target = Path(temp_root) / directory
                    target.mkdir(parents=True, exist_ok=True)
                    environment[variable] = str(target)
                try:
                    result = subprocess.run(
                        _worker_command(
                            account_count, args.timeout, args.settle_ms
                        ),
                        cwd=REPOSITORY_ROOT,
                        env=environment,
                        capture_output=True,
                        text=True,
                        timeout=args.timeout + 30.0,
                    )
                except subprocess.TimeoutExpired as error:
                    raise BenchmarkError(
                        f"repetition {repeat_index} accounts_{account_count} "
                        f"exceeded subprocess timeout"
                    ) from error
            if result.returncode != 0:
                raise BenchmarkError(
                    f"repetition {repeat_index} accounts_{account_count} "
                    f"failed with exit code {result.returncode}:\n"
                    f"{result.stderr or result.stdout}"
                )
            worker_lines = [
                line[len(WORKER_MARKER):]
                for line in result.stdout.splitlines()
                if line.startswith(WORKER_MARKER)
            ]
            if len(worker_lines) != 1:
                raise BenchmarkError(
                    f"repetition {repeat_index} accounts_{account_count} "
                    "returned no unique worker payload"
                )
            try:
                payload = json.loads(worker_lines[0])
            except json.JSONDecodeError as error:
                raise BenchmarkError(
                    f"repetition {repeat_index} accounts_{account_count} "
                    "returned invalid worker JSON"
                ) from error
            scenarios.append(payload["scenario"])
            if worker_metadata is None:
                worker_metadata = payload.get("metadata", {})
            if not first_worker_metadata:
                first_worker_metadata = dict(worker_metadata)
        runs.append({
            "repeat": repeat_index,
            "metadata": worker_metadata,
            "scenarios": scenarios,
        })

    metadata = collect_base_metadata()
    metadata.update({
        key: first_worker_metadata.get(key)
        for key in ("pyqt", "qt", "qtwebengine", "chromium")
    })
    metadata.update({
        "repeat": args.repeat,
        "accounts": list(args.accounts),
        "timeout_seconds": args.timeout,
        "settle_ms": args.settle_ms,
        "mode": "webengine-synthetic",
        "fresh_process_per_repeat": True,
        "fresh_process_per_scenario": True,
        "synthetic_sidebar_rows": SIDEBAR_ROWS,
        "synthetic_main_messages": MAIN_MESSAGES,
        "synthetic_base_url": SYNTHETIC_BASE_URL,
        "qt_qpa_platform": first_worker_metadata.get("qt_qpa_platform"),
        "sandbox_disabled": first_worker_metadata.get("sandbox_disabled"),
        "chromium_flags": first_worker_metadata.get("chromium_flags"),
    })
    return {
        "schema_version": SCHEMA_VERSION,
        "metadata": metadata,
        "runs": runs,
        "summary": summarize_runs(runs),
    }


def summarize_runs(runs: list[dict]) -> list[dict]:
    """Aggregate scenario metrics across repetitions by median and mean."""
    grouped = {}
    for run in runs:
        for scenario in run.get("scenarios", []):
            grouped.setdefault(scenario["name"], []).append(scenario)

    summary = []
    for scenario_name, scenarios in grouped.items():
        metric_names = (
            "rss_bytes",
            "pss_bytes",
            "uss_bytes",
            "process_count",
            "load_elapsed_ms",
            "elapsed_ms",
        )
        metrics = {}
        for metric_name in metric_names:
            values = [
                scenario.get("metrics", {}).get(metric_name)
                for scenario in scenarios
            ]
            metrics[metric_name] = distribution([
                value for value in values if value is not None
            ])
        by_type = {}
        for kind in PROCESS_TYPE_ORDER:
            type_metrics = {}
            for metric_name in (
                "rss_bytes",
                "pss_bytes",
                "uss_bytes",
                "process_count",
            ):
                values = []
                for scenario in scenarios:
                    by_type_data = scenario.get("by_type") or {}
                    type_data = by_type_data.get(kind)
                    if type_data is None:
                        continue
                    value = type_data.get(metric_name)
                    if value is not None:
                        values.append(value)
                type_metrics[metric_name] = (
                    distribution(values) if values else None
                )
            by_type[kind] = type_metrics
        summary.append({
            "name": scenario_name,
            "metrics": metrics,
            "by_type": by_type,
        })
    return summary


def _format_bytes(value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    units = ("B", "KiB", "MiB", "GiB")
    scaled = float(value)
    for unit in units:
        if abs(scaled) < 1024 or unit == units[-1]:
            return f"{scaled:.1f} {unit}"
        scaled /= 1024
    return "n/a"


def _format_stat(stats) -> str:
    if stats is None:
        return "n/a"
    return _format_bytes(stats["median"])


def _format_mean_median(stats) -> str:
    if stats is None:
        return "n/a"
    return (
        f"{_format_bytes(stats['mean'])} / "
        f"{_format_bytes(stats['median'])}"
    )


def _format_count(stats) -> str:
    if stats is None:
        return "n/a"
    return f"{stats['median']:.0f}"


def _format_time(stats) -> str:
    if stats is None:
        return "n/a"
    return f"{stats['median']:.1f} ms"


def _format_number(value) -> str:
    if value is None:
        return "n/a"
    return f"{value:.1f}"


def render_markdown(report: dict) -> str:
    metadata = report.get("metadata", {})
    lines = [
        "# ZapZap QtWebEngine memory benchmark",
        "",
        "Real QtWebEngine process-tree measurements. Each scenario and "
        "repetition runs in a fresh worker process with temporary XDG "
        "directories and isolated profiles per account. The synthetic "
        "WhatsApp-like page has 300 sidebar rows and 500 messages and loads "
        "via `setHtml` with `http://localhost/` as base URL, without network.",
        "",
        "## Metadata",
        "",
        f"- Platform: {metadata.get('platform')}",
        f"- Kernel: {metadata.get('kernel')}",
        f"- Python: {metadata.get('python')}",
        f"- PyQt: {metadata.get('pyqt')} / Qt: {metadata.get('qt')}",
        f"- QtWebEngine: {metadata.get('qtwebengine')} / "
        f"Chromium: {metadata.get('chromium')}",
        f"- Commit: {metadata.get('commit')}",
        f"- Accounts: {metadata.get('accounts')}",
        f"- Repetitions: {metadata.get('repeat')}",
        f"- Timeout: {metadata.get('timeout_seconds')} s, "
        f"settle: {metadata.get('settle_ms')} ms",
        f"- QPA platform: {metadata.get('qt_qpa_platform')}, "
        f"sandbox disabled: {metadata.get('sandbox_disabled')}, "
        f"Chromium flags: {metadata.get('chromium_flags')}",
        "",
        "Process totals include the main process and every descendant "
        "process. RSS counts shared mappings in each process; PSS "
        "apportions shared mappings; USS approximates private mappings.",
        "",
        "## Summary",
        "",
        "Medians across repetitions. Timing columns show scenario "
        "load and total durations.",
        "",
        "| Scenario | Processes | RSS mean / median | "
        "PSS mean / median | USS median | Load median | Scenario median |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for scenario in report.get("summary", []):
        metrics = scenario.get("metrics", {})
        lines.append(
            "| {name} | {processes} | {rss} | {pss} | {uss} | "
            "{load} | {elapsed} |".format(
                name=scenario.get("name"),
                processes=_format_count(metrics.get("process_count")),
                rss=_format_mean_median(metrics.get("rss_bytes")),
                pss=_format_mean_median(metrics.get("pss_bytes")),
                uss=_format_stat(metrics.get("uss_bytes")),
                load=_format_time(metrics.get("load_elapsed_ms")),
                elapsed=_format_time(metrics.get("elapsed_ms")),
            )
        )

    lines.extend([
        "",
        "## PSS by process type (median)",
        "",
        "| Scenario | main | gpu | zygote | renderer | utility | other |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for scenario in report.get("summary", []):
        by_type = scenario.get("by_type", {})
        cells = [
            _format_stat(
                (by_type.get(kind) or {}).get("pss_bytes")
            )
            for kind in PROCESS_TYPE_ORDER
        ]
        lines.append(
            f"| {scenario.get('name')} | " + " | ".join(cells) + " |"
        )

    if report.get("runs"):
        lines.extend([
            "",
            "## Per-repetition totals",
            "",
            "| Repeat | Scenario | Processes | RSS | PSS | USS | "
            "Load ms |",
            "|---:|---|---:|---:|---:|---:|---:|",
        ])
        for run in report["runs"]:
            for scenario in run.get("scenarios", []):
                totals = scenario.get("totals") or {}
                metrics = scenario.get("metrics") or {}
                processes = (
                    totals.get("process_count")
                    if scenario.get("proc_available") else None
                )
                lines.append(
                    "| {repeat} | {name} | {processes} | {rss} | {pss} | "
                    "{uss} | {load} |".format(
                        repeat=run.get("repeat"),
                        name=scenario.get("name"),
                        processes=(
                            "n/a" if processes is None
                            else str(processes)
                        ),
                        rss=_format_bytes(totals.get("rss_bytes")),
                        pss=_format_bytes(totals.get("pss_bytes")),
                        uss=_format_bytes(totals.get("uss_bytes")),
                        load=_format_number(metrics.get("load_elapsed_ms")),
                    )
                )

    lines.extend([
        "",
        "If `/proc` is unavailable, process data and memory totals are "
        "`null`/`n/a` instead of failing the run.",
        "",
    ])
    return "\n".join(lines)


def write_reports(report: dict, output_dir: Path) -> dict[str, str]:
    """Write benchmark_webengine.json and benchmark_webengine.md."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "benchmark_webengine.json",
        "markdown": output_dir / "benchmark_webengine.md",
    }
    paths["json"].write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    paths["markdown"].write_text(
        render_markdown(report), encoding="utf-8"
    )
    return {name: str(path) for name, path in paths.items()}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--accounts", type=parse_accounts, default=[1, 3, 5],
        help="Comma-separated account counts to measure",
    )
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("memory-results")
    )
    parser.add_argument(
        "--timeout", type=float, default=90.0,
        help="Seconds to wait for loadFinished in each worker",
    )
    parser.add_argument(
        "--settle-ms", type=int, default=1000,
        help="Milliseconds to settle the event loop after loadFinished",
    )
    parser.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.repeat < 1:
        raise SystemExit("--repeat must be positive")
    if args.timeout <= 0:
        raise SystemExit("--timeout must be positive")
    if args.settle_ms < 0:
        raise SystemExit("--settle-ms must be non-negative")

    if args._worker:
        if len(args.accounts) != 1:
            raise SystemExit("--_worker expects exactly one account count")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
        os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
        try:
            payload = run_worker(
                args.accounts[0], args.timeout, args.settle_ms
            )
        except BenchmarkError as error:
            print(
                f"webengine memory worker failed: {error}",
                file=sys.stderr,
            )
            return 2
        print(WORKER_MARKER + json.dumps(payload, separators=(",", ":")))
        return 0

    try:
        report = run_campaign(args)
        paths = write_reports(report, args.output_dir)
    except BenchmarkError as error:
        print(f"webengine memory benchmark failed: {error}", file=sys.stderr)
        return 2

    print(json.dumps({"status": "ok", "outputs": paths}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
