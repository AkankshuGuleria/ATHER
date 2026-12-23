# Measure on the laptop

The headless physics check provides no evidence about graphics speed. Use a separate rendered workload.

## Build a repeatable route

Pin the build, driver, power mode, resolution, camera path and seed. Include a wide island view, close water reflections and a busy dock. Warm up for 30 seconds. Alternate baseline and candidate for three 60-second runs each. Keep raw samples.

## Find the bottleneck

Record CPU and GPU frame times, peak RAM and VRAM, disk stalls and loading time. Compare median and 95th percentile frame times per run. Lower resolution alone first. A strong improvement suggests GPU pressure. Check CPU traces before changing physics.

## Choose one intervention

For GPU pressure, test shadow distance or reflection resolution. For memory pressure, stream mip levels and evict unused previews. For CPU pressure, defer indexing. Pause local inference before reducing gameplay quality. Treat shared graphics memory separately.

## Provisional acceptance

At 1080p, try a 16.67 ms frame budget or explicitly choose 33.33 ms for a slower device. Reject a median of run-level p95 times over 5% worse than baseline. Review matched clips for shimmer, missing objects and silhouette changes. No laptop target has been validated yet.
