# Interactive dock validation and engineering checkpoint

Base 6931de2 | 24 December 2026 UTC | Windows x86-64 | Godot 4.8 stable 6b1d9928d | OpenGL 3.3 Compatibility | NVIDIA RTX 3050 Laptop GPU, driver 621.47

**Disposition** The graphical dock diagnostic crossed with the repaired copy and fell with the disabled copy. A11 is queued with blank materials. No participants have been tested. A05 remains on hold. No release decision or acceptance criteria were changed.

## Follow-up review on 27 December 2026 UTC

[Windows and Ubuntu CI on bad4128](https://github.com/AkankshuGuleria/ATHER/actions/runs/52163959473) passed 145 tests per OS, native export checks and the two-case rehearsal. The Ubuntu release viewer ran on Xvfb with software OpenGL. Both native windows accepted Space, resized to 480 x 800 and exited via Escape. Repaired and disabled builds recorded 2009 and 2027 process intervals respectively. All three repaired lanes crossed and all three disabled lanes fell. This is automated window and physics evidence. Pixel inspection remains Windows-only.

The follow-up review found a missing parent and a duplicate Dock could both pass manual proposal validation. Both cases now stop. A new integration fixture writes to its own temporary scene during a real physics check. Digest checks on both sides of each engine call now reject that run. Large assets are hashed in 1 MiB blocks. These checks detect persistent scene changes, with the same limits on transient edits as other before-and-after comparisons.

Other fixes include failed imports and cleanup errors overriding any earlier success, atomic trust writes, rejecting malformed or linked trust records, keeping the result grid intact during unchanged scans and rejecting contradictory lane and station evidence. The integrity helper requires both scene references. No backlog state or release gate changed. The original Windows observations below remain dated evidence for the viewer. For the latest regression result use the Actions run for the exact review branch commit.

### Benchmark window correction

The A09 workload rendered 1920 x 1080 into an offscreen texture. Its blank 160 x 90 host requested a position outside the desktop, but Windows placed it at (0, 0). The host now displays the same texture at 800 x 450 with a stage title. All six fresh Windows launches in the quick check opened at client origin (560, 285) and retained the original benchmark viewport. [Desktop capture of the fixed preview](benchmark-preview.png).

The original host's six full runs measured median p95 of 47.552 ms baseline and 47.353 ms candidate on the laptop during development activity. Both missed the absolute 33.33 ms target. The preview version measured 34.202 and 34.958 ms in quick mode. Different timing windows, desktop load and presentation cost preclude a speedup claim.

## What was on screen

![Native build resized to 800 by 600 during a crossing](repaired-resize-middle.png)

The original A10 native executable rendered [the stock scene](stock-800.png) and [portrait view](stock-tall.png). The brown deck, dark side faces, teal water and gray background beyond the finite 60 m plane agree with the scene. The directional light gives the bodies shaded sides. No cast shadows are configured. The solid materials and meshes are built in. No external textures were expected and no missing resource errors or placeholders appeared.

The original automated export needs a result path. A direct graphical launch exited with code 2 after 2.541 s. With a path the repaired build opened a window at 1.882 s and finished in 14.853 s with three crossings and code 0. The disabled build returned three falls and code 1 after 15.010 s. Closing the window early yielded code 0 without evidence. Require the result file and its exact contents. The invisible physics bodies made these results impossible to follow by eye.

The disposable export now opens a viewer without a result argument on a graphical display. Three colored meshes follow the actual collision capsules. Space started a run and repeated it after completion. A second press during traversal did not create an extra run. Esc closed the first repaired process in about 187 ms after key dispatch. The viewer exits normally even after falls. The separate result-file path retains its release-only checks.

The camera stayed at (7, 8, 10) with rotation (-33, 35, 0) degrees. Narrow windows widen the field of view. During one continuous crossing the client changed from 1152 x 648 to 800 x 600, [480 x 800](repaired-resize-portrait.png) and 1440 x 810. The route and controls remained visible in these captures. Compare [native ready](extra-repaired-ready.png) with [editor binary ready](editor-ready.png). No material or composition discrepancy was apparent. Captures are desktop client pixels. The wide capture was excluded from the package because a desktop overlay overlapped the background. Completion and fall coordinates come from telemetry.

After settling, three CharacterBody3D probes move at 3 m/s along negative Z with gravity and floor checks at three stations. All repaired lanes finished at x = -1.5, 0, 1.5 m, y approximately 0.20 m and z approximately -4.55 m. Both disabled runs fell below water to y = -0.729 m at z = 4.5 m. Editor and release endpoints agreed. The fixture has no steerable character, jump, controller bindings or free camera. Manual locomotion and real character feel cannot be evaluated here.

## Measurements

| Windowed path | Trials | Process intervals | Median of run p95 (ms) | Worst (ms) | Outcome per run |
|---|---:|---:|---:|---:|---|
| Repaired native | 3 | 4523 | 7.507 | 18.101 | 3 crossed |
| Repaired editor binary | 3 | 4516 | 7.592 | 15.811 | 3 crossed |
| Disabled native | 2 | 2993 | 7.545 | 17.571 | 3 fell |
| Native live resize | 1 | 1502 | 7.771 | 19.857 | 3 crossed |

[Run summaries, events and positions](runs.json) and [raw ordered microseconds](intervals.csv) cover seven launches and nine trials. Each matched repaired path used two runs in one process plus a fresh launch. First ready observations were 1.541 s native and 1.709 s editor. The other launches varied. The 0.085 ms p95 difference is too small a sample to establish an advantage. No recorded interval exceeded 33.33 ms. Measurements are wall time between process callbacks during the entire route including idle ticks after a lane finishes. They exclude startup and result serialization. They do not measure GPU time, input latency or actual display presentation. Each p95 uses sorted sample number ceil(0.95 * N), counting from one.

## Reproduce

1. Use the repository Python and Godot setup. Cache the matching verified template once with `python export_template.py`. Run `python prepare_viewer.py` offline. Use its printed fresh directory. Leave the saved disabled scene alone.
2. Launch repaired/dock.exe or disabled/dock.exe with its adjacent PCK. Linux builds use dock.x86_64. For measurement set AETHER_FRAME_LOG=1 in the parent environment, capture stdout and append `--audio-driver Dummy --resolution 1152x648 --position 70,55`. No headless or fixed-FPS switch. Wait for VIEWER READY before sending Space. Wait for a VIEWER JSON line before replaying or exiting. Compare with the same flags on the Godot editor executable using `--path <output>/editor` in play mode. This comparison excludes the embedded editor UI.
3. Repeat once, restart for a third trial, and run the disabled control twice. In a separate repaired trial resize as above during motion. Record any warnings, end positions, visual anomalies and exit codes. The viewer writes no automated acceptance file.
4. Here a Windows harness sent window-specific key and size messages and captured client pixels. It launched native binaries with a fresh profile, no PATH, GODOT or Python configuration, and sampled child processes and internet sockets at ready and after trials. Both lists were empty and no AI, editor or Python service was needed by the executable. Python orchestrated the test externally. No firewall block was imposed. Sampling cannot exclude transient network activity. Audio was disabled. No Linux desktop, embedded editor, HiDPI matrix or extended thermal run was validated.

## Windows regression checkpoint

Baseline verification and 135 tests passed before edits. After edits, verify.py and all 138 unittest tests passed, including blank packet, repeatability and source checks. walk.py, negatives.py, check_projects.py, check_panel.py, check_index.py, check_planner.py, export_template.py and check_export.py passed. The automated export covered ten editor and ten release crossings and a disabled release fall. Actionlint and git diff --check passed. The saved dock SHA-256 remains 7efd149bcbea0d793ac78eee36eb8517b7f8316a4563c9eab6124146a852a61b.

Benchmark smoke and rendered quick diagnostics completed. The separate A09 quick scene measured 34.047 ms baseline and 34.270 ms candidate median p95. Both exceed 33.33 ms. Quick mode makes no acceptance decision. The longer A09 study was outside this regression run. Prior Ubuntu A10 evidence predates these changes. Linux regression and graphical parity remain open for this revision.

The study rehearsal confirmed untrusted previews, both expected trusted outcomes and unchanged hashes. Both extracted projects imported with Godot headlessly and kept the same results after import. Timer transitions, repeat event marks, timeout, reset and finish were exercised with a simulated clock in Node. Browser download behavior has not been independently verified.

## Engineering review

The findings below come from code and fixture behavior. They are hypotheses for investigation where user comprehension is concerned.

| Priority | Impact / effort | Finding and proposed next check |
|---|---|---|
| 1 | High / low | A green dock check can coexist with three blocked lanes. Lane detail lives in a tooltip. Observe the Inlet decision first. If missed, expose the lane reason inline and retest without changing the fixture. |
| 2 | High / medium | Folder trust persists and scripts run with user permissions. Editor plugins can execute on import. Show the trusted path and revocation steps before repeat execution. Exercise changed scripts in an isolated trusted fixture. |
| 3 | High / medium | The A09 quick scene missed the pacing budget in both variants. Profile the full matched workload on target hardware before attributing cost to a change. Keep dock timings separate. |
| 4 | Medium / medium | panel.gd recursively hashes project files every second while showing evidence and rebuilds result labels even for identical scans. Measure bytes and refresh cost on a larger trusted project. Skip identical redraws first. Retain complete checks before trust. |
| 5 | Medium / medium | Discard hides results while OS.execute continues. Editor shutdown waits for worker completion. Measure delay on a timed-out run before adding cancellation and bounded cleanup. |
| 6 | Medium / high | The route assumes a rectangular deck, fixed mask and capsule. A successful walk cannot establish parity with a developer's controller. State these limits in any recommendation. Defer engine expansion. |

Already fixed in the panel are stale evidence on proposal path edits, unclear discard and trust messages, and malformed result fields reaching display code. Saved-input confirmation is suppressed on stale evidence. Tests cover these behaviors. The viewer remains isolated in the staged autoload with an optional spawn callback in the common route.

## Handoff

See the [private protocol and proposed gate](../../study/facilitator/PROTOCOL.md). Keep the report and answer key out of participant materials. A11 requires a separate decision to begin real sessions. The preparation cannot demonstrate comprehension or speed gains.

The work is on the review branch. To roll back the entire branch, return to main with a clean working tree. For the initial local checkpoint only, preserve any later edits, restore only this checkpoint's hunks in README.md, docs/04-testing.md, docs/07-roadmap.md, export_probe.gd, game/dock_route.gd, game/addons/aether_review/panel.gd and panel_test.gd from 6931de2, then set aside the new preparation scripts, test_preparation.py, study and docs/validation. Generated local-results folders are disposable after evidence retention. No saved scene restoration is needed.
