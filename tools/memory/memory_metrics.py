"""Platform-neutral metrics and report serialization for memory campaigns."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
from typing import Iterable, Mapping, Optional


SCHEMA_VERSION = 1
BYTE_METRICS = (
    "tracemalloc_current_bytes",
    "tracemalloc_peak_bytes",
    "rss_bytes",
    "pss_bytes",
    "uss_bytes",
)


def parse_smaps_rollup(text: str) -> dict[str, int]:
    """Parse Linux smaps_rollup values and convert kB to bytes."""
    values = {}
    for raw_line in text.splitlines():
        if ":" not in raw_line:
            continue
        name, raw_value = raw_line.split(":", 1)
        fields = raw_value.strip().split()
        if not fields:
            continue
        try:
            value = int(fields[0])
        except ValueError:
            continue
        unit = fields[1] if len(fields) > 1 else ""
        values[name] = value * 1024 if unit == "kB" else value
    return values


def calculate_uss(values: Mapping[str, int]) -> Optional[int]:
    """Approximate USS from the private mappings exposed by procfs."""
    names = ("Private_Clean", "Private_Dirty", "Private_Hugetlb")
    available = [values[name] for name in names if name in values]
    return sum(available) if available else None


def read_process_memory(path: Path = Path("/proc/self/smaps_rollup")) -> dict:
    """Read main-process native memory, leaving unsupported fields null."""
    try:
        values = parse_smaps_rollup(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        values = {}
    return {
        "rss_bytes": values.get("Rss"),
        "pss_bytes": values.get("Pss"),
        "uss_bytes": calculate_uss(values),
    }


PROCESS_TYPE_ORDER = (
    "main",
    "gpu",
    "zygote",
    "renderer",
    "utility",
    "other",
)


def parse_proc_status(text: str) -> dict:
    """Parse the procfs status fields used by the process-tree sampler."""
    values = {
        "name": None,
        "pid": None,
        "ppid": None,
        "vm_rss_bytes": None,
        "vm_size_bytes": None,
    }
    for raw_line in text.splitlines():
        if ":" not in raw_line:
            continue
        key, raw_value = raw_line.split(":", 1)
        key = key.strip()
        raw_value = raw_value.strip()
        if key == "Name":
            values["name"] = raw_value
            continue
        if key in ("Pid", "PPid"):
            try:
                values[key.lower()] = int(raw_value)
            except ValueError:
                continue
            continue
        if key in ("VmRSS", "VmSize"):
            fields = raw_value.split()
            if not fields:
                continue
            try:
                value = int(fields[0])
            except ValueError:
                continue
            unit = fields[1] if len(fields) > 1 else ""
            target = "vm_rss_bytes" if key == "VmRSS" else "vm_size_bytes"
            values[target] = value * 1024 if unit == "kB" else value
    return values


def read_proc_status(
    pid: int, proc_root: Path = Path("/proc")
) -> Optional[dict]:
    """Read one procfs status file, returning None when unavailable."""
    try:
        text = (Path(proc_root) / str(pid) / "status").read_text(
            encoding="utf-8"
        )
    except (OSError, UnicodeError):
        return None
    parsed = parse_proc_status(text)
    if parsed.get("pid") is None:
        parsed["pid"] = int(pid)
    return parsed


def parse_proc_cmdline(raw: bytes | str) -> list[str]:
    """Split a procfs cmdline into arguments.

    Linux uses NUL separators; some Chromium builds rewrite cmdline as one
    space-separated string, so keep a whitespace fallback for that form.
    """
    text = (
        raw.decode("utf-8", errors="replace")
        if isinstance(raw, bytes)
        else raw
    )
    if "\0" in text:
        return [part for part in text.split("\0") if part]
    return text.split()


def read_proc_cmdline(
    pid: int, proc_root: Path = Path("/proc")
) -> list[str]:
    """Read one procfs cmdline, returning an empty list when unavailable."""
    try:
        raw = (Path(proc_root) / str(pid) / "cmdline").read_bytes()
    except OSError:
        return []
    return parse_proc_cmdline(raw)


def classify_process_type(
    cmdline: Iterable[str],
    pid: Optional[int] = None,
    root_pid: Optional[int] = None,
) -> str:
    """Classify an application or Chromium process from --type= arguments."""
    if root_pid is not None and pid == root_pid:
        return "main"
    for argument in cmdline or ():
        for token in str(argument).split():
            if not token.startswith("--type="):
                continue
            kind = token.split("=", 1)[1].strip().lower()
            if kind.startswith("gpu"):
                return "gpu"
            if kind.startswith("zygote"):
                return "zygote"
            if kind.startswith("renderer"):
                return "renderer"
            if kind.startswith("utility"):
                return "utility"
            return "other"
    return "other"


def _process_totals(items: list[Mapping]) -> dict:
    """Only report a metric when it covers every process in the group."""
    totals = {"process_count": len(items)}
    for metric in ("rss_bytes", "pss_bytes", "uss_bytes"):
        values = [item.get(metric) for item in items]
        totals[metric] = None if None in values else sum(values)
    return totals


def aggregate_process_tree(processes: Iterable[Mapping]) -> dict:
    """Group process metrics by Chromium role and compute tree totals."""
    items = list(processes)
    grouped = {kind: [] for kind in PROCESS_TYPE_ORDER}
    for process in items:
        kind = process.get("type") or "other"
        if kind not in grouped:
            kind = "other"
        grouped[kind].append(process)

    return {
        "by_type": {kind: _process_totals(group) for kind, group in grouped.items()},
        "totals": _process_totals(items),
    }


def collect_process_tree(
    root_pid: int, proc_root: Path = Path("/proc")
) -> Optional[dict]:
    """Snapshot root_pid plus descendants from procfs, or None if unavailable."""
    proc_root = Path(proc_root)
    if not proc_root.is_dir():
        return None
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return None

    statuses = {}
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        status = read_proc_status(pid, proc_root)
        if status is None or status.get("ppid") is None:
            continue
        statuses[pid] = status

    if root_pid not in statuses:
        return None

    children_by_parent = {}
    for pid, status in statuses.items():
        children_by_parent.setdefault(status["ppid"], []).append(pid)

    selected = []
    queue = [root_pid]
    visited = set()
    while queue:
        pid = queue.pop(0)
        if pid in visited:
            continue
        visited.add(pid)
        if pid in statuses:
            selected.append(pid)
        queue.extend(children_by_parent.get(pid, ()))

    processes = []
    for pid in selected:
        status = statuses[pid]
        smaps = {}
        try:
            smaps = parse_smaps_rollup(
                (proc_root / str(pid) / "smaps_rollup").read_text(
                    encoding="utf-8"
                )
            )
        except (OSError, UnicodeError):
            smaps = {}
        rss_bytes = status.get("vm_rss_bytes")
        if rss_bytes is None:
            rss_bytes = smaps.get("Rss")
        cmdline = read_proc_cmdline(pid, proc_root)
        processes.append({
            "pid": pid,
            "ppid": status.get("ppid"),
            "name": status.get("name") or "",
            "type": classify_process_type(
                cmdline, pid=pid, root_pid=root_pid
            ),
            "cmdline": cmdline,
            "rss_bytes": rss_bytes,
            "pss_bytes": smaps.get("Pss"),
            "uss_bytes": calculate_uss(smaps),
        })

    type_order = {
        kind: index for index, kind in enumerate(PROCESS_TYPE_ORDER)
    }
    processes.sort(
        key=lambda process: (
            type_order.get(process["type"], len(type_order)),
            process["pid"],
        )
    )
    aggregated = aggregate_process_tree(processes)
    return {
        "root_pid": root_pid,
        "processes": processes,
        **aggregated,
    }


def add_deltas(samples: list[dict]) -> None:
    """Attach deltas from the prior scenario and campaign baseline."""
    if not samples:
        return
    baseline = samples[0]["metrics"]
    previous = None
    for sample in samples:
        metrics = sample["metrics"]
        sample["delta_from_previous_bytes"] = _metric_delta(
            metrics, previous
        )
        sample["delta_from_baseline_bytes"] = _metric_delta(
            metrics, baseline
        )
        previous = metrics


def _metric_delta(current, reference):
    deltas = {}
    for metric in BYTE_METRICS:
        value = current.get(metric)
        base = reference.get(metric) if reference is not None else None
        deltas[metric] = (
            value - base if value is not None and base is not None else None
        )
    return deltas


def aggregate_runs(runs: Iterable[dict]) -> list[dict]:
    """Calculate distribution statistics per scenario and metric."""
    grouped = {}
    for run in runs:
        for sample in run["scenarios"]:
            grouped.setdefault(sample["name"], []).append(sample)

    result = []
    for scenario_name, samples in grouped.items():
        metrics = {}
        for metric in (*BYTE_METRICS, "gc_tracked_objects", "elapsed_ms"):
            values = [
                sample["metrics"].get(metric)
                for sample in samples
                if sample["metrics"].get(metric) is not None
            ]
            metrics[metric] = distribution(values)
        result.append({"name": scenario_name, "metrics": metrics})
    return result


def distribution(values: list[float]) -> Optional[dict]:
    if not values:
        return None
    return {
        "count": len(values),
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
        "pstdev": statistics.pstdev(values),
    }


def build_metadata() -> dict:
    """Collect reproducibility metadata without importing QtWebEngine."""
    from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR

    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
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
        "pyqt": PYQT_VERSION_STR,
        "qt": QT_VERSION_STR,
        "platform": platform.platform(),
        "kernel": platform.release(),
        "qt_qpa_platform": os.environ.get("QT_QPA_PLATFORM"),
        "commit": commit,
        "pid": os.getpid(),
    }


def write_reports(report: dict, output_dir: Path) -> dict[str, str]:
    """Write the canonical JSON plus flat CSV and human-readable Markdown."""
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "benchmark_memory.json",
        "csv": output_dir / "benchmark_memory.csv",
        "markdown": output_dir / "benchmark_memory.md",
    }
    paths["json"].write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    _write_csv(report, paths["csv"])
    paths["markdown"].write_text(
        render_markdown(report), encoding="utf-8"
    )
    return {name: str(path) for name, path in paths.items()}


def _write_csv(report, path):
    fields = [
        "repeat",
        "scenario",
        *BYTE_METRICS,
        "gc_tracked_objects",
        "elapsed_ms",
        *(f"delta_baseline_{name}" for name in BYTE_METRICS),
        *(f"delta_previous_{name}" for name in BYTE_METRICS),
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for repeat_index, run in enumerate(report["runs"], start=1):
            for sample in run["scenarios"]:
                row = {
                    "repeat": repeat_index,
                    "scenario": sample["name"],
                    **sample["metrics"],
                }
                row.update({
                    f"delta_baseline_{key}": value
                    for key, value in sample[
                        "delta_from_baseline_bytes"
                    ].items()
                })
                row.update({
                    f"delta_previous_{key}": value
                    for key, value in sample[
                        "delta_from_previous_bytes"
                    ].items()
                })
                writer.writerow(row)


def render_markdown(report: dict) -> str:
    baseline_pss = None
    if report["summary"]:
        baseline_stats = report["summary"][0]["metrics"]["pss_bytes"]
        if baseline_stats is not None:
            baseline_pss = baseline_stats["median"]
    lines = [
        "# ZapZap memory benchmark",
        "",
        "Medians across fresh-process repetitions. Native metrics describe "
        "only the main process.",
        "",
        "| Scenario | Python mean / median | RSS median | PSS mean / median | Δ PSS baseline | USS median | Time median |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for scenario in report["summary"]:
        metrics = scenario["metrics"]
        lines.append(
            "| {name} | {python} | {rss} | {pss} | {delta} | {uss} | {time} |".format(
                name=scenario["name"],
                python=_format_mean_median(
                    metrics["tracemalloc_current_bytes"]
                ),
                rss=_format_stat(metrics["rss_bytes"]),
                pss=_format_mean_median(metrics["pss_bytes"]),
                delta=_format_delta(metrics["pss_bytes"], baseline_pss),
                uss=_format_stat(metrics["uss_bytes"]),
                time=_format_time(metrics["elapsed_ms"]),
            )
        )
    lines.extend((
        "",
        "RSS includes shared mappings; PSS apportions shared mappings; USS is "
        "approximated from private mappings. None includes Chromium child "
        "processes.",
        "",
    ))
    return "\n".join(lines)


def _format_stat(stats):
    if stats is None:
        return "n/a"
    return _format_bytes(stats["median"])


def _format_mean_median(stats):
    if stats is None:
        return "n/a"
    return f"{_format_bytes(stats['mean'])} / {_format_bytes(stats['median'])}"


def _format_delta(stats, baseline):
    if stats is None or baseline is None:
        return "n/a"
    delta = stats["median"] - baseline
    prefix = "+" if delta > 0 else ""
    return prefix + _format_bytes(delta)


def _format_time(stats):
    if stats is None:
        return "n/a"
    return f"{stats['median']:.1f} ms"


def _format_bytes(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    units = ("B", "KiB", "MiB", "GiB")
    scaled = float(value)
    for unit in units:
        if abs(scaled) < 1024 or unit == units[-1]:
            return f"{scaled:.1f} {unit}"
        scaled /= 1024
