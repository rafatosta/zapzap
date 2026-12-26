"""Tests for the WebEngine-free memory benchmark and result comparator."""

from __future__ import annotations

import csv
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools.memory.benchmark_memory import (
    FORBIDDEN_MODULE_PREFIXES,
    assert_webengine_not_imported,
    build_parser,
    imported_webengine_modules,
)
from tools.memory.benchmark_webengine import (
    SYNTHETIC_BASE_URL,
    build_parser as build_webengine_parser,
    build_synthetic_html,
    parse_accounts as parse_webengine_accounts,
    summarize_runs,
    write_reports as write_webengine_reports,
)
from tools.memory.compare_memory_results import (
    compare_reports,
    main as compare_main,
)
from tools.memory.memory_metrics import (
    BYTE_METRICS,
    SCHEMA_VERSION,
    add_deltas,
    aggregate_process_tree,
    aggregate_runs,
    calculate_uss,
    classify_process_type,
    collect_process_tree,
    parse_proc_cmdline,
    parse_proc_status,
    parse_smaps_rollup,
    write_reports,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = REPOSITORY_ROOT / "tools" / "memory" / "benchmark_memory.py"


def metrics(value):
    return {
        "tracemalloc_current_bytes": value,
        "tracemalloc_peak_bytes": value + 1,
        "rss_bytes": value + 2,
        "pss_bytes": value + 3,
        "uss_bytes": value + 4,
        "gc_tracked_objects": 10,
        "elapsed_ms": 1.5,
    }


def report_with_values(values):
    samples = [
        {"name": name, "metrics": metrics(value)}
        for name, value in values
    ]
    add_deltas(samples)
    runs = [{"metadata": {}, "scenarios": samples, "details": {}}]
    return {
        "schema_version": SCHEMA_VERSION,
        "metadata": {"mode": "without-webengine"},
        "runs": runs,
        "summary": aggregate_runs(runs),
    }


class ProcMemoryMetricsTest(unittest.TestCase):
    def test_smaps_parser_converts_kibibytes_to_bytes(self):
        parsed = parse_smaps_rollup(
            "Rss: 120 kB\nPss: 75 kB\nPrivate_Clean: 4 kB\n"
            "Private_Dirty: 9 kB\nPrivate_Hugetlb: 2 kB\n"
        )

        self.assertEqual(parsed["Rss"], 120 * 1024)
        self.assertEqual(parsed["Pss"], 75 * 1024)
        self.assertEqual(calculate_uss(parsed), 15 * 1024)

    def test_uss_is_unavailable_when_proc_has_no_private_fields(self):
        self.assertIsNone(calculate_uss({"Rss": 1024}))

    def test_proc_status_parser_extracts_name_ppid_and_rss(self):
        parsed = parse_proc_status(
            "Name:\tQtWebEngineProc\n"
            "State:\tS (sleeping)\n"
            "Pid:\t42\n"
            "PPid:\t7\n"
            "VmRSS:\t  1234 kB\n"
            "VmSize:\t 9999 kB\n"
        )

        self.assertEqual(parsed["name"], "QtWebEngineProc")
        self.assertEqual(parsed["pid"], 42)
        self.assertEqual(parsed["ppid"], 7)
        self.assertEqual(parsed["vm_rss_bytes"], 1234 * 1024)
        self.assertEqual(parsed["vm_size_bytes"], 9999 * 1024)

    def test_cmdline_parser_handles_nul_and_space_separated_forms(self):
        self.assertEqual(
            parse_proc_cmdline(b"python3\0worker.py\0--flag\0"),
            ["python3", "worker.py", "--flag"],
        )
        self.assertEqual(
            parse_proc_cmdline(
                b"/usr/lib/qt6/QtWebEngineProcess --type=renderer --no-sandbox"
            ),
            [
                "/usr/lib/qt6/QtWebEngineProcess",
                "--type=renderer",
                "--no-sandbox",
            ],
        )

    def test_process_type_classifier_recognizes_chromium_roles(self):
        self.assertEqual(
            classify_process_type(["python3", "tool.py"], 10, 10), "main"
        )
        self.assertEqual(
            classify_process_type(
                ["QtWebEngineProcess", "--type=gpu-process"], 11, 10
            ),
            "gpu",
        )
        self.assertEqual(
            classify_process_type(
                ["QtWebEngineProcess --type=zygote --no-sandbox"], 12, 10
            ),
            "zygote",
        )
        self.assertEqual(
            classify_process_type(
                ["QtWebEngineProcess", "--type=renderer"], 13, 10
            ),
            "renderer",
        )
        self.assertEqual(
            classify_process_type(
                ["QtWebEngineProcess", "--type=utility"], 14, 10
            ),
            "utility",
        )
        self.assertEqual(
            classify_process_type(
                ["QtWebEngineProcess", "--type=broker"], 15, 10
            ),
            "other",
        )

    def test_process_tree_aggregation_sums_by_type_and_total(self):
        result = aggregate_process_tree([
            {
                "type": "main",
                "rss_bytes": 100,
                "pss_bytes": 50,
                "uss_bytes": 40,
            },
            {
                "type": "renderer",
                "rss_bytes": 200,
                "pss_bytes": 100,
                "uss_bytes": 80,
            },
            {
                "type": "renderer",
                "rss_bytes": 60,
                "pss_bytes": 30,
                "uss_bytes": 20,
            },
            {
                "type": "mystery",
                "rss_bytes": 10,
                "pss_bytes": 5,
                "uss_bytes": 1,
            },
        ])

        self.assertEqual(result["by_type"]["renderer"]["process_count"], 2)
        self.assertEqual(result["by_type"]["renderer"]["rss_bytes"], 260)
        self.assertEqual(result["by_type"]["renderer"]["pss_bytes"], 130)
        self.assertEqual(result["by_type"]["renderer"]["uss_bytes"], 100)
        self.assertEqual(result["by_type"]["other"]["process_count"], 1)
        self.assertEqual(result["by_type"]["other"]["pss_bytes"], 5)
        self.assertEqual(result["by_type"]["gpu"]["process_count"], 0)
        self.assertEqual(result["totals"]["process_count"], 4)
        self.assertEqual(result["totals"]["rss_bytes"], 370)
        self.assertEqual(result["totals"]["pss_bytes"], 185)
        self.assertEqual(result["totals"]["uss_bytes"], 141)

    def test_incomplete_renderer_metric_does_not_become_a_partial_total(self):
        result = aggregate_process_tree([
            {"type": "renderer", "rss_bytes": 100, "pss_bytes": 50},
            {"type": "renderer", "rss_bytes": 200, "pss_bytes": None},
        ])
        for group in (result["by_type"]["renderer"], result["totals"]):
            self.assertEqual(group["rss_bytes"], 300)
            self.assertIsNone(group["pss_bytes"])
            self.assertIsNone(group["uss_bytes"])

    def test_collect_process_tree_reads_fake_procfs_and_excludes_outsiders(
        self,
    ):
        with tempfile.TemporaryDirectory() as directory:
            proc_root = Path(directory)
            self._write_fake_process(
                proc_root, 100, 1, "python3",
                b"python3\x00tool.py\x00",
                rss_kib=1000, pss_kib=500, private_kib=(100, 200, 0),
            )
            self._write_fake_process(
                proc_root, 200, 100, "QtWebEngineProc",
                b"/usr/lib/qt6/QtWebEngineProcess\x00--type=zygote\x00",
                rss_kib=400, pss_kib=200, private_kib=(50, 50, 0),
            )
            self._write_fake_process(
                proc_root, 300, 200, "QtWebEngineProc",
                b"/usr/lib/qt6/QtWebEngineProcess --type=renderer "
                b"--no-sandbox",
                rss_kib=300, pss_kib=150, private_kib=(20, 80, 0),
            )
            self._write_fake_process(
                proc_root, 400, 300, "QtWebEngineProc",
                b"/usr/lib/qt6/QtWebEngineProcess\x00--type=utility\x00",
                rss_kib=100, pss_kib=None,
            )
            self._write_fake_process(
                proc_root, 500, 300, "QtWebEngineProc",
                b"/usr/lib/qt6/QtWebEngineProcess\x00--type=gpu-process\x00",
                rss_kib=200, pss_kib=100, private_kib=(10, 30, 0),
            )
            self._write_fake_process(
                proc_root, 999, 1, "QtWebEngineProc",
                b"/usr/lib/qt6/QtWebEngineProcess\x00--type=renderer\x00",
                rss_kib=999, pss_kib=999,
            )

            tree = collect_process_tree(100, proc_root)

        self.assertIsNotNone(tree)
        self.assertEqual(
            [process["pid"] for process in tree["processes"]],
            [100, 500, 200, 300, 400],
        )
        self.assertEqual(
            [process["type"] for process in tree["processes"]],
            ["main", "gpu", "zygote", "renderer", "utility"],
        )
        self.assertEqual(tree["totals"]["process_count"], 5)
        self.assertEqual(tree["totals"]["rss_bytes"], 2000 * 1024)
        self.assertIsNone(tree["totals"]["pss_bytes"])
        self.assertIsNone(tree["totals"]["uss_bytes"])
        self.assertIsNone(tree["by_type"]["utility"]["pss_bytes"])
        self.assertEqual(tree["by_type"]["main"]["pss_bytes"], 500 * 1024)

    def test_collect_process_tree_returns_none_without_procfs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertIsNone(
                collect_process_tree(100, root / "missing")
            )
            self.assertIsNone(collect_process_tree(100, root))

    @staticmethod
    def _write_fake_process(
        proc_root, pid, ppid, name, cmdline, *,
        rss_kib, pss_kib, private_kib=None,
    ):
        directory = proc_root / str(pid)
        directory.mkdir(parents=True)
        (directory / "status").write_text(
            f"Name:\t{name}\nPid:\t{pid}\nPPid:\t{ppid}\n"
            f"VmRSS:\t{rss_kib} kB\n",
            encoding="utf-8",
        )
        (directory / "cmdline").write_bytes(cmdline)
        if pss_kib is not None:
            clean, dirty, hugetlb = private_kib or (0, 0, 0)
            (directory / "smaps_rollup").write_text(
                f"Rss: {rss_kib} kB\n"
                f"Pss: {pss_kib} kB\n"
                f"Private_Clean: {clean} kB\n"
                f"Private_Dirty: {dirty} kB\n"
                f"Private_Hugetlb: {hugetlb} kB\n",
                encoding="utf-8",
            )


class MemoryReportTest(unittest.TestCase):
    def test_json_csv_and_markdown_have_stable_schema(self):
        report = report_with_values((
            ("baseline_process", 100),
            ("after_qapplication", 150),
        ))
        with tempfile.TemporaryDirectory() as directory:
            paths = write_reports(report, Path(directory))
            loaded = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
            with Path(paths["csv"]).open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            markdown = Path(paths["markdown"]).read_text(encoding="utf-8")

        self.assertEqual(loaded["schema_version"], SCHEMA_VERSION)
        self.assertEqual(len(rows), 2)
        self.assertTrue(set(BYTE_METRICS).issubset(rows[0]))
        self.assertIn("delta_baseline_pss_bytes", rows[0])
        self.assertIn("Python mean / median", markdown)
        self.assertIn("Δ PSS baseline", markdown)

    def test_comparator_requires_explicit_relative_rule_to_fail(self):
        baseline = report_with_values((("grid_open", 100),))
        candidate = report_with_values((("grid_open", 120),))

        informational = compare_reports(
            baseline, candidate, "pss_bytes"
        )
        guarded = compare_reports(
            baseline,
            candidate,
            "pss_bytes",
            regression_threshold_percent=10,
        )

        self.assertFalse(informational["threshold_enabled"])
        self.assertFalse(informational["regression_detected"])
        self.assertTrue(guarded["regression_detected"])
        self.assertAlmostEqual(
            guarded["comparisons"][0]["delta_percent"],
            (20 / 103) * 100,
        )

    def test_comparator_cli_exit_code_changes_only_with_explicit_rule(self):
        baseline = report_with_values((("grid_open", 100),))
        candidate = report_with_values((("grid_open", 120),))
        with tempfile.TemporaryDirectory() as directory:
            baseline_path = Path(directory) / "baseline.json"
            candidate_path = Path(directory) / "candidate.json"
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
            with redirect_stdout(StringIO()):
                informational_exit = compare_main([
                    str(baseline_path), str(candidate_path)
                ])
                guarded_exit = compare_main([
                    str(baseline_path),
                    str(candidate_path),
                    "--regression-threshold-percent",
                    "10",
                ])

        self.assertEqual(informational_exit, 0)
        self.assertEqual(guarded_exit, 2)


class WebEngineBenchmarkTest(unittest.TestCase):
    def test_parser_defaults_and_account_parsing(self):
        args = build_webengine_parser().parse_args([])

        self.assertEqual(args.accounts, [1, 3, 5])
        self.assertEqual(args.repeat, 5)
        self.assertEqual(args.output_dir, Path("memory-results"))
        self.assertGreater(args.timeout, 0)
        self.assertEqual(parse_webengine_accounts("5,1,3,1"), [1, 3, 5])

    def test_synthetic_html_has_whatsapp_like_layout_counts(self):
        html = build_synthetic_html()

        self.assertIn('id="side"', html)
        self.assertIn('id="main"', html)
        self.assertEqual(html.count('class="chat-row'), 300)
        self.assertEqual(html.count('class="message-row'), 500)
        self.assertEqual(SYNTHETIC_BASE_URL, "http://localhost/")

    def test_parent_module_import_does_not_load_pyqt6(self):
        environment = os.environ.copy()
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; "
                "import tools.memory.benchmark_webengine; "
                "loaded = sorted(name for name in sys.modules "
                "if name.startswith('PyQt6')); "
                "assert not loaded, loaded; "
                "print('stdlib-only')",
            ],
            cwd=REPOSITORY_ROOT,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.stdout.strip(), "stdlib-only")

    def test_summarize_runs_reports_mean_median_and_type_breakdown(self):
        def scenario(pss):
            return {
                "name": "accounts_1",
                "metrics": {
                    "rss_bytes": pss + 10,
                    "pss_bytes": pss,
                    "uss_bytes": pss - 10,
                    "process_count": 4,
                    "load_elapsed_ms": 100.0,
                    "elapsed_ms": 1000.0,
                },
                "by_type": {
                    "main": {
                        "process_count": 1,
                        "rss_bytes": pss // 2 + 10,
                        "pss_bytes": pss // 2,
                        "uss_bytes": pss // 2 - 10,
                    },
                    "renderer": {
                        "process_count": 1,
                        "rss_bytes": pss // 2,
                        "pss_bytes": pss // 2,
                        "uss_bytes": pss // 2,
                    },
                },
            }

        summary = summarize_runs([
            {"repeat": 1, "scenarios": [scenario(100)]},
            {"repeat": 2, "scenarios": [scenario(120)]},
        ])

        self.assertEqual(len(summary), 1)
        self.assertEqual(summary[0]["name"], "accounts_1")
        pss = summary[0]["metrics"]["pss_bytes"]
        self.assertEqual(pss["count"], 2)
        self.assertEqual(pss["mean"], 110)
        self.assertEqual(pss["median"], 110)
        self.assertEqual(
            summary[0]["metrics"]["process_count"]["median"], 4
        )
        main_pss = summary[0]["by_type"]["main"]["pss_bytes"]
        self.assertEqual(main_pss["median"], 55)
        self.assertIsNone(
            summary[0]["by_type"]["gpu"]["pss_bytes"]
        )

    def test_webengine_reports_handle_proc_unavailable_and_write_files(self):
        scenario = {
            "name": "accounts_1",
            "accounts": 1,
            "proc_available": False,
            "processes": None,
            "by_type": None,
            "totals": {
                "process_count": None,
                "rss_bytes": None,
                "pss_bytes": None,
                "uss_bytes": None,
            },
            "metrics": {
                "rss_bytes": None,
                "pss_bytes": None,
                "uss_bytes": None,
                "process_count": None,
                "load_elapsed_ms": 50.0,
                "elapsed_ms": 60.0,
            },
        }
        runs = [{"repeat": 1, "scenarios": [scenario]}]
        report = {
            "schema_version": SCHEMA_VERSION,
            "metadata": {
                "accounts": [1],
                "repeat": 1,
                "timeout_seconds": 60.0,
                "settle_ms": 1000,
            },
            "runs": runs,
            "summary": summarize_runs(runs),
        }
        with tempfile.TemporaryDirectory() as directory:
            paths = write_webengine_reports(report, Path(directory))
            loaded = json.loads(
                Path(paths["json"]).read_text(encoding="utf-8")
            )
            markdown = Path(paths["markdown"]).read_text(encoding="utf-8")

        self.assertTrue(paths["json"].endswith("benchmark_webengine.json"))
        self.assertTrue(paths["markdown"].endswith("benchmark_webengine.md"))
        self.assertEqual(loaded, report)
        self.assertIn("# ZapZap QtWebEngine memory benchmark", markdown)
        self.assertIn("## PSS by process type", markdown)
        self.assertIn("| accounts_1 | n/a |", markdown)


class WebEngineIsolationTest(unittest.TestCase):
    def test_forbidden_import_detection_lists_all_matching_modules(self):
        modules = {
            "json": object(),
            "PyQt6.QtWebEngineCore": object(),
            "PyQt6.QtWebChannel": object(),
        }

        self.assertEqual(
            imported_webengine_modules(modules),
            ["PyQt6.QtWebChannel", "PyQt6.QtWebEngineCore"],
        )
        with self.assertRaisesRegex(RuntimeError, "forbidden modules"):
            assert_webengine_not_imported(modules)

    def test_defaults_define_manual_campaign_with_twenty_cycles(self):
        args = build_parser().parse_args(["--without-webengine"])

        self.assertEqual(args.accounts, [1, 3, 5])
        self.assertEqual(args.repeat, 5)
        self.assertEqual(args.lifecycle_cycles, 20)

    def test_production_webview_factory_is_resolvable_before_qapplication(self):
        environment = os.environ.copy()
        environment["QT_QPA_PLATFORM"] = "offscreen"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from PyQt6.QtWidgets import QApplication; "
                "from zapzap.app.application import load_webview_factory; "
                "assert QApplication.instance() is None; "
                "factory = load_webview_factory(); "
                "app = QApplication(['zapzap-startup-order']); "
                "print(factory.__name__)",
            ],
            cwd=REPOSITORY_ROOT,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.stdout.strip().splitlines()[-1], "WebView")

    def test_short_headless_campaign_exercises_real_widgets_without_webengine(self):
        environment = os.environ.copy()
        environment["QT_QPA_PLATFORM"] = "offscreen"
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [
                    sys.executable,
                    str(BENCHMARK),
                    "--without-webengine",
                    "--accounts",
                    "1,3",
                    "--repeat",
                    "1",
                    "--lifecycle-cycles",
                    "2",
                    "--output-dir",
                    directory,
                ],
                cwd=REPOSITORY_ROOT,
                env=environment,
                check=True,
                capture_output=True,
                text=True,
            )
            status = json.loads(result.stdout.strip().splitlines()[-1])
            report = json.loads(
                Path(status["outputs"]["json"]).read_text(encoding="utf-8")
            )

        run = report["runs"][0]
        names = [sample["name"] for sample in run["scenarios"]]
        self.assertEqual(
            names,
            [
                "baseline_process",
                "after_qapplication",
                "main_window_1_account",
                "main_window_3_accounts",
                "settings_first_open",
                "settings_navigation_all",
                "settings_close",
                "grid_open",
                "lifecycle_cycles",
            ],
        )
        self.assertEqual(run["webengine_modules"], [])
        self.assertEqual(
            run["details"]["account_scenarios"]
            ["main_window_3_accounts"]["stub_webviews_created"],
            3,
        )
        self.assertEqual(
            run["details"]["lifecycle_trend"]["cycles"], 2
        )
        self.assertTrue(
            all(
                not name.startswith(FORBIDDEN_MODULE_PREFIXES)
                for name in run["webengine_modules"]
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
