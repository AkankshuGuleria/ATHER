# Measure on the laptop

The headless physics check provides no evidence about graphics speed. Use a separate rendered workload.

## Build a repeatable route

Pin the build, driver, power mode, resolution, camera path and seed. Include a wide island view, close water reflections and a busy dock. Warm up for 30 seconds. Alternate baseline and candidate for three 60-second runs each. Keep raw samples.

## Find the bottleneck

Record CPU and GPU frame times, peak RAM and VRAM, disk stalls and loading time. Compare median and 95th percentile frame times per run. Lower resolution alone first. A strong improvement suggests GPU pressure. Check CPU traces before changing physics.

## Choose one intervention

For GPU pressure, test shadow distance or reflection resolution. For memory pressure, stream mip levels and evict unused previews. For CPU pressure, defer indexing. Pause local inference before reducing gameplay quality. Treat shared graphics memory separately.

## Provisional acceptance

At 1080p, try a 16.67 ms frame budget or explicitly choose 33.33 ms for a slower device. Reject a median of run-level p95 times over 5% worse than baseline. Review matched clips for shimmer, missing objects and silhouette changes. Report the absolute budget separately from the relative comparison. A result applies only to the measured device and configuration.

## Running the benchmark (A09)

Set GODOT as in the README. Use the same power mode and driver throughout. Close other workloads before comparing devices. Run from the repository root.

    python benchmark.py
    python benchmark.py --mode quick
    python benchmark.py --mode smoke

### Choosing an adapter on a hybrid laptop

Use `python benchmark.py --mode quick --gpu-index 1` to test a particular Godot device, then `python benchmark.py --gpu-index 1` for the full run. Indices are system-specific. Use the Godot executable with `--verbose` on a trusted Mobile renderer project to see its device list. Check the adapter printed for each run. A missing or mismatched index invalidates a pinned run. No hardware or OS setting is changed.

For repeatable local runs you can put a preference in the ignored file `local-results/benchmark-gpu.json`. On the tested dual-GPU Windows laptop the adapter connected to the internal panel was:

    {"index": 1, "device": "Intel(R) UHD Graphics"}

Use your device's exact name. The preference is read once for all six runs. A different reported name stops collection. A command-line index overrides the file. With neither setting, Godot selects the adapter. Remove the preference to restore the default. Smoke mode ignores the local file and rejects an explicit GPU. Keep the power source fixed. Never combine samples across adapters.

### Workload

The default mode starts six fresh Godot processes in baseline/candidate order. Each uses its own temporary project, the same repaired copy of the bundled dock and the same seed (709). The original dock stays disabled. A wide island orbit, a low pass over reflective water and a trip along the loaded dock each occupy a third of the route. Camera and boat positions depend on elapsed time. Each run warms the route for 30 seconds and samples it for 60 seconds.

The rendered workload uses the Mobile renderer and a 1920 x 1080 SubViewport. A centered 800 x 450 window previews that viewport, keeping its aspect ratio on resize. The title identifies the baseline or candidate. The preview adds a presentation pass to both variants. Compare paired runs made with the same preview version. The old 160 x 90 host could appear as an empty gray rectangle at the top left on Windows. Each island uses one MultiMesh for trunks and three for crowns. This groups 390 mesh instances into 12 batches while preserving the 195 seeded trees. Both variants use identical batches, shadows, reflections and route. The only difference within a pair is 3D render scale, from 1.0 to 0.75 (1440 x 810 before upscaling). V-sync is requested off. Drivers and window managers may still throttle background work. Inspect the viewport CPU and GPU timings alongside wall time before drawing conclusions.

Quick mode renders the same six runs with one second of warm-up and four seconds of sampling per run. Smoke mode uses no display, warms up for 100 ms and samples 300 ms per run. These modes verify the runner and produce no performance verdict. Headless timings measure the engine loop. They cannot measure graphics performance.

### Windows laptop checkpoint, 28 December 2026

Full mode on AC power, Core i7-12650H, Godot 4.8 stable, Mobile Vulkan, Intel UHD Graphics (index 1, connected to the 144 Hz internal display). Reproduce on this machine with `python benchmark.py --mode full --gpu-index 1`. The scene and metric use the settings above. Both the 33.33 ms budget and the 5 percent regression check passed.

| Pair | Baseline frames | Baseline p95 ms | Candidate frames | Candidate p95 ms |
|---|---:|---:|---:|---:|
| 1 | 8775 | 10.434 | 8661 | 8.845 |
| 2 | 7279 | 10.635 | 8314 | 10.312 |
| 3 | 8875 | 8.876 | 12081 | 6.623 |
| Median of p95 | | 10.434 | | 8.845 |

Candidate median p95 was 15.23 percent lower within this paired run. Seven of 29,056 candidate intervals exceeded the frame budget, all in pair one, with a maximum of 152.921 ms. The gate describes p95. Individual stalls remain possible. The six matched stills retained trees, boats, dock, crates and shadows. Stills cannot establish temporal stability.

The old default RTX 3050 Laptop GPU result of 47.559 ms and this result are from different adapters. The updated scene on that RTX measured 46.550 ms candidate p95 in quick mode. This diagnostic still shows a pacing issue there. The cause of the RTX delay is unresolved. In four short Intel baseline probes alternating the old and batched forests in ABBA order, viewport CPU medians went from 0.514 and 0.458 ms to 0.315 and 0.332 ms. Wall-clock p95 ranges overlapped. The batch change alone cannot explain the difference between adapters. No global driver or power settings were changed.

Full report SHA-256 `10b9a65afabc38bcfed4f2a84c77d2dd8bd201d68d7afe1ff4aa314e0e0293df`. Linux CI exercises the rendered route through software Vulkan in quick mode and does not establish a hardware frame budget.

### Reading the report

The command saves a timestamped JSON file under local-results. To choose a new name, add `--report local-results/islands.json`. Each rendered run records the following measurements.

- Raw wall-clock intervals in microseconds, measured between process frames. Godot viewport CPU and GPU render times are milliseconds and may arrive several frames late.
- Peak sampled Godot static memory and renderer-reported video memory in bytes. These counters do not measure total process RAM or all allocations on the GPU.
- Scene setup time through the first two process frames, excluding engine launch. The scene is built before sampling. Disk stalls, driver version, thermals and power are not collected automatically.
- Per-run median and nearest-rank p95. The comparison uses the median of three p95 intervals per variant. A full run exits 1 if the candidate exceeds baseline by more than 5%. The separate 33.33 ms budget is reported even when both variants miss it. Exit 2 means the benchmark could not produce valid evidence.

After sampling the last pair, the runner saves three matching 640 x 360 stills per variant under the report's views directory. Compare composition and missing objects there. Stills alone cannot establish motion quality. A timing result does not approve a visual change or modify the game.
