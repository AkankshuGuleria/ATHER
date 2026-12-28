import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import benchmark
import verify


def sample(mode, stage, ms=10):
    warm, duration = benchmark.MODES[mode]
    rendered = mode != "smoke"
    frames = [ms * 1000] * ((duration + ms - 1) // ms)
    return {"stage": stage, "seed": 709, "viewport": [1920, 1080], "rendered": rendered,
            "scale": 1.0 if stage == "baseline" else 0.75,
            "engine": "4.8", "cpu": "test", "driver": "vulkan", "renderer": "mobile",
            "device": "test" if rendered else "", "load_us": 1000, "warmup_us": warm * 1000,
            "warmup_ms": warm, "sample_ms": duration, "frame_us": frames,
            "peak_static_bytes": 123, "peak_video_bytes": 456 if rendered else 0,
            "render_cpu_ms": [0.25] * len(frames) if rendered else [],
            "render_gpu_ms": [3.0] * len(frames) if rendered else []}


def record(mode="full", times=(20, 20, 20, 20, 20, 20)):
    return {"mode": mode, "runs": [sample(mode, stage, ms)
                                   for stage, ms in zip(benchmark.STAGES, times)]}


class BenchmarkTests(unittest.TestCase):
    def test_gpu_selection_is_explicit_and_stable_across_pairs(self):
        calls = []

        def capture(scene, script, mode, stage, preview, gpu_index):
            calls.append((stage, gpu_index))
            return sample(mode, stage)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "RESULTS", Path(tmp)), \
                mock.patch("benchmark.capture", side_effect=capture), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(benchmark.adapter("full", None), (None, None))
            preference = verify.RESULTS / "benchmark-gpu.json"
            preference.write_text('{"index":1,"device":"test"}')
            data = benchmark.collect("quick")
            self.assertEqual(data["gpu_index"], 1)
            self.assertEqual(calls, [(stage, 1) for stage in benchmark.STAGES])
            self.assertEqual(benchmark.adapter("full", 0), (0, None))
            self.assertEqual(benchmark.adapter("smoke", None), (None, None))
            preference.write_text('{"index":1,"device":"other"}')
            with self.assertRaisesRegex(ValueError, "Expected other"):
                benchmark.collect("quick")

    def test_invalid_or_headless_adapter_rejected(self):
        with self.assertRaises(ValueError):
            benchmark.adapter("smoke", 0)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "RESULTS", Path(tmp)):
            for config in (None, {}, {"index": True, "device": "test"},
                           {"index": 0, "device": ""}, {"index": -1, "device": "test"}):
                (verify.RESULTS / "benchmark-gpu.json").write_text(json.dumps(config))
                with self.assertRaises(ValueError):
                    benchmark.adapter("quick", None)

    def test_driver_must_confirm_requested_index(self):
        for logged in ("", "Using Device #0", "Using Device #10", "Using Device #1"):
            def engine_run(folder, *args, **kwargs):
                self.assertEqual(args[:2], ("--gpu-index", "1"))
                (folder / "sample.json").write_text("{}")
                return logged, 0

            with mock.patch("engine.run", side_effect=engine_run):
                if logged == "Using Device #1":
                    self.assertEqual(benchmark.capture(b"", b"", "quick", "baseline", gpu_index=1), {})
                else:
                    with self.assertRaisesRegex(RuntimeError, "did not confirm"):
                        benchmark.capture(b"", b"", "quick", "baseline", gpu_index=1)

    def test_absolute_budget_is_independent_of_relative_regression(self):
        result = benchmark.summarize(record(times=(50, 40) * 3))
        self.assertEqual(result["decision"], "no_regression")
        self.assertFalse(result["within_budget"])

    def test_statistics(self):
        self.assertEqual(benchmark.percentiles(range(1, 21)), {"p50": 10.5, "p95": 19})
        self.assertEqual(benchmark.percentiles([11, 2, 3]), {"p50": 3, "p95": 11})

    def test_median_of_run_p95_and_strict_threshold(self):
        summary = benchmark.summarize(record(times=(50, 21, 20, 21, 20, 100)))
        self.assertEqual(summary["median_p95_ms"], {"baseline": 20, "candidate": 21})
        self.assertEqual(summary["decision"], "no_regression")
        self.assertTrue(summary["within_budget"])

    def test_frame_spikes_regress_even_with_same_median(self):
        data = record()
        for run in data["runs"][1::2]:
            # Ten intervals total 200 ms, but one frame in ten now costs 38 ms.
            run["frame_us"] = ([20000] * 8 + [2000, 38000]) * 300
        summary = benchmark.summarize(data)
        self.assertEqual(summary["decision"], "regression")
        self.assertFalse(summary["within_budget"])
        self.assertEqual(summary["median_p95_ms"]["candidate"], 38)

    def test_no_performance_claim_for_short_runs(self):
        for mode in ("quick", "smoke"):
            summary = benchmark.summarize(record(mode))
            self.assertEqual(summary["decision"], mode + "_only")
            self.assertNotIn("within_budget", summary)

    def test_headless_report_cannot_claim_graphics_memory(self):
        run = sample("smoke", "baseline")
        run["peak_video_bytes"] = 1234
        with self.assertRaises(ValueError):
            benchmark.validate(run, "smoke", "baseline")

    def test_partial_or_misordered_pairs_rejected(self):
        for change in ("short", "reversed", "duplicate"):
            data = record("quick")
            runs = data["runs"]
            if change == "short":
                runs.pop()
            elif change == "reversed":
                runs.reverse()
            else:
                runs[1] = runs[0]
            with self.assertRaises(ValueError):
                benchmark.summarize(data)

    def test_bad_measurements_are_rejected(self):
        for key, value in (("peak_static_bytes", 0), ("peak_video_bytes", None),
                           ("rendered", False), ("frame_us", [2000] * 5),
                           ("render_cpu_ms", []), ("render_gpu_ms", [0] * 200),
                           ("warmup_us", 999999), ("scale", 0.75), ("scale", True), ("seed", 0),
                           ("device", "other"), ("engine", "different"), ("viewport", [800, 600])):
            with self.subTest(key=key, value=value):
                data = record("quick")
                data["runs"][2][key] = value
                with self.assertRaises(ValueError):
                    benchmark.summarize(data)
        for value in (float("nan"), float("inf"), -10, True):
            run = sample("quick", "baseline")
            run["frame_us"][0] = value
            with self.assertRaises(ValueError):
                benchmark.validate(run, "quick", "baseline")

    def test_collect_uses_same_repaired_copy_and_preserves_source(self):
        original = (verify.GAME / "dock.tscn").read_bytes()
        def capture(scene, script, mode, stage, preview):
            self.assertEqual(scene, verify.proposal(original))
            return sample(mode, stage)
        with mock.patch("benchmark.capture", side_effect=capture), contextlib.redirect_stdout(io.StringIO()):
            data = benchmark.collect("smoke")
        self.assertEqual([r["stage"] for r in data["runs"]], ["baseline", "candidate"] * 3)
        self.assertEqual((verify.GAME / "dock.tscn").read_bytes(), original)

    def test_mid_run_edit_stops_collection(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "GAME", Path(tmp)):
            dock = Path(tmp) / "dock.tscn"
            dock.write_bytes((verify.ROOT / "game/dock.tscn").read_bytes())
            def change(*args):
                dock.write_bytes(b"developer edit")
            with mock.patch("benchmark.capture", side_effect=change), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "inputs changed"):
                    benchmark.collect("smoke")
            self.assertEqual(dock.read_bytes(), b"developer edit")

    def test_no_evidence_from_stdout_or_engine_failure(self):
        for result in (("{}", 0), ("ERROR: bad", 0), ("", 1)):
            with mock.patch("engine.run", return_value=result), self.assertRaises(RuntimeError):
                benchmark.capture(b"", b"", "smoke", "baseline")

    def test_timeout_and_report_preconditions(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "RESULTS", Path(tmp).resolve()), \
                mock.patch("benchmark.collect", side_effect=subprocess.TimeoutExpired("godot", 5)) as collect, \
                contextlib.redirect_stderr(io.StringIO()):
            target = verify.RESULTS / "run.json"
            self.assertEqual(benchmark.main(["--report", str(target)]), 2)
            self.assertFalse(target.exists())
            target.write_text("keep")
            self.assertEqual(benchmark.main(["--report", str(target)]), 2)
            self.assertEqual(target.read_text(), "keep")
            collect.assert_called_once()

    def test_regression_preserves_raw_evidence(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "RESULTS", Path(tmp).resolve()), \
                mock.patch("benchmark.collect", return_value=record(times=(20, 25) * 3)), \
                contextlib.redirect_stdout(io.StringIO()):
            target = verify.RESULTS / "run.json"
            self.assertEqual(benchmark.main(["--report", str(target)]), 1)
            saved = json.loads(target.read_bytes())
            self.assertEqual(saved["summary"]["decision"], "regression")
            self.assertEqual(saved["runs"][1]["frame_us"], [25000] * 2400)
