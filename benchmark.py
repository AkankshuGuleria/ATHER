"""Three paired runs on an isolated, deterministic Godot island route."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

import engine
import verify

MODES = {"full": (30000, 60000), "quick": (1000, 4000), "smoke": (100, 300)}
STAGES = ("baseline", "candidate") * 3


def adapter(mode, index):
    """Resolve one explicit device for the whole suite. Never select by timing."""
    if mode == "smoke":
        if index is not None:
            raise ValueError("Headless smoke mode cannot select a GPU")
        return None, None
    name = None
    if index is None:
        preference = verify.RESULTS / "benchmark-gpu.json"
        if not preference.exists():
            return None, None
        config = json.loads(preference.read_bytes())
        if not isinstance(config, dict) or set(config) != {"index", "device"}:
            raise ValueError("Expected index and device in benchmark-gpu.json")
        index, name = config["index"], config["device"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Missing GPU name in benchmark-gpu.json")
    if type(index) is not int or not 0 <= index <= 2147483647:
        raise ValueError("Invalid GPU index")
    return index, name


def capture(scene, script, mode, stage, preview=None, gpu_index=None):
    warm, duration = MODES[mode]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "project.godot").write_text("config_version=5\n")
        (folder / "dock.tscn").write_bytes(scene)
        (folder / "benchmark.gd").write_bytes(script)
        target = folder / "sample.json"
        options = [] if gpu_index is None else ["--gpu-index", str(gpu_index)]
        log, code = engine.run(folder, *options, "--script", "res://benchmark.gd", "--",
                               target.as_posix(), stage, str(warm), str(duration),
                               *([str(preview)] if preview else []),
                               rendered=mode != "smoke", timeout=30 + (warm + duration) // 1000)
        if code or "ERROR:" in log or not target.is_file():
            raise RuntimeError(f"Godot benchmark failed ({code})\n{log[-1400:]}")
        if gpu_index is not None and re.findall(r"Using Device #(\d+)\b", log) != [str(gpu_index)]:
            raise RuntimeError(f"Godot did not confirm GPU index {gpu_index}")
        return json.loads(target.read_bytes())


def collect(mode, previews=None, gpu_index=None):
    gpu_index, expected_device = adapter(mode, gpu_index)
    dock = verify.GAME / "dock.tscn"
    route = verify.ROOT / "benchmark.gd"
    source, script = dock.read_bytes(), route.read_bytes()
    scene = verify.proposal(source)
    runs = []
    for index, stage in enumerate(STAGES):
        print(f"Pair {index // 2 + 1} | {stage}", flush=True)
        preview = previews / stage if previews and index >= 4 and mode != "smoke" else None
        options = {} if gpu_index is None else {"gpu_index": gpu_index}
        run = capture(scene, script, mode, stage, preview, **options)
        if dock.read_bytes() != source or route.read_bytes() != script:
            raise RuntimeError("Benchmark inputs changed")
        validate(run, mode, stage)
        if expected_device is not None and run["device"] != expected_device:
            raise ValueError(f"Expected {expected_device}, got {run['device']}. Check benchmark-gpu.json")
        print(f"  {len(run['frame_us'])} frames | {run['peak_static_bytes']} static bytes | "
              f"{run['peak_video_bytes']} video bytes | {run['device'] or 'headless'}", flush=True)
        runs.append(run)
    return {"schema": 1, "task": "benchmark", "mode": mode, "runs": runs, "gpu_index": gpu_index,
            "scene_sha256": hashlib.sha256(scene).hexdigest(),
            "route_sha256": hashlib.sha256(script).hexdigest()}


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def validate(run, mode, stage):
    """Check the route, sample boundaries and telemetry before comparing runs."""
    warm, duration = MODES[mode]
    rendered = mode != "smoke"
    if not isinstance(run, dict):
        raise ValueError("Missing run")
    expected = {"stage": stage, "seed": 709, "viewport": [1920, 1080],
                "scale": 1.0 if stage == "baseline" else 0.75,
                "warmup_ms": warm, "sample_ms": duration}
    if (run.get("rendered") is not rendered or not positive(run.get("scale"))
            or any(run.get(k) != v for k, v in expected.items())):
        raise ValueError("Run settings do not match the route")
    for field in ("engine", "cpu", "device", "renderer", "driver"):
        if not isinstance(run.get(field), str) or ((rendered or field != "device") and not run[field].strip()):
            raise ValueError(f"Missing device metadata: {field}")
    if (not positive(run.get("load_us")) or not positive(run.get("peak_static_bytes"))
            or not positive(run.get("warmup_us")) or run["warmup_us"] < warm * 1000):
        raise ValueError("Missing loading, memory or warm-up evidence")
    frames = run.get("frame_us")
    if (not isinstance(frames, list) or len(frames) < 3 or not all(map(positive, frames))
            or not sum(frames[:-1]) < duration * 1000 <= sum(frames)):
        raise ValueError("Invalid or incomplete frame sequence")
    for field in ("render_cpu_ms", "render_gpu_ms"):
        series = run.get(field)
        if not rendered:
            if series != []:
                raise ValueError("Unexpected graphics data in headless run")
        elif (not isinstance(series, list) or len(series) != len(frames)
              or not all(type(x) in (float, int) and math.isfinite(x) and x >= 0 for x in series)
              or not any(series)):
            raise ValueError(f"Missing or invalid {field}")
    if not rendered and run.get("peak_video_bytes") != 0:
        raise ValueError("Unexpected graphics memory in headless run")
    if rendered and not positive(run.get("peak_video_bytes")):
        raise ValueError("Missing graphics memory data")


def percentiles(series):
    """Median and nearest-rank p95. Do not pool runs of different frame counts."""
    ordered = sorted(series)
    return {"p50": statistics.median(ordered), "p95": ordered[math.ceil(0.95 * len(ordered)) - 1]}


def summarize(record):
    runs = record["runs"]
    mode = record["mode"]
    if len(runs) != len(STAGES):
        raise ValueError("Expected three complete pairs")
    for stage, run in zip(STAGES, runs):
        validate(run, mode, stage)
        if any(run[k] != runs[0][k] for k in ("engine", "cpu", "device", "renderer", "driver")):
            raise ValueError("Device or build changed between runs")
        run["frame_ms"] = percentiles([us / 1000 for us in run["frame_us"]])
        if mode != "smoke":
            for field in ("render_cpu_ms", "render_gpu_ms"):
                run[field + "_summary"] = percentiles(run[field])
    medians = {stage: statistics.median(r["frame_ms"]["p95"] for r in runs if r["stage"] == stage)
               for stage in ("baseline", "candidate")}
    summary = {"median_p95_ms": medians, "decision": "smoke_only" if mode == "smoke" else "quick_only"}
    if mode == "full":
        baseline, candidate = medians["baseline"], medians["candidate"]
        summary.update(change_percent=(candidate / baseline - 1) * 100,
                       frame_budget_ms=33.33, within_budget=candidate <= 33.33,
                       decision="regression" if candidate > baseline * 1.05 else "no_regression")
    record["summary"] = summary
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, default="full",
                        help="full rendered benchmark, quick rendered diagnostic or headless smoke")
    parser.add_argument("--gpu-index", type=int, help="pin the same Godot GPU index for all six rendered trials")
    parser.add_argument("--report", help="new JSON path under local-results (default timestamped)")
    args = parser.parse_args(argv)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    try:
        target = verify.report_path(args.report or verify.RESULTS / f"benchmark-{stamp}.json")
        previews = None
        if args.mode != "smoke":
            verify.RESULTS.mkdir(exist_ok=True)
            previews = Path(tempfile.mkdtemp(prefix="views-", dir=verify.RESULTS))
        record = collect(args.mode, previews, args.gpu_index)
        record["started_utc"] = stamp
        if previews:
            record["views"] = previews.name
        summary = summarize(record)
        verify.save(record, target)
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Benchmark unavailable: {error}", file=sys.stderr)
        return 2
    print(f"Report | {target.relative_to(verify.RESULTS.parent)}")
    print(json.dumps(summary))
    return 1 if summary["decision"] == "regression" else 0


if __name__ == "__main__":
    sys.exit(main())
