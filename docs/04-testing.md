# Prove the repair

A collision ray answers a narrow question. Player traversal needs a separate experiment.

## Verified baseline

On Godot 4.8 stable, the bundled dock returned zero of three hits before the patch and three after. Each of three stations, at z = -4, 0 and 4, casts rays on the centerline and 0.1 units inside both sides. The end stations add one ray 0.1 units inside the end. Every hit must identify Dock at y = 0.2 within 0.01 units. Rays 0.1 units past those edges must not hit Dock. Rays use the player's collision mask. The original bytes remained unchanged.

## Prevent false positives

Add a second body under the dock, an off-edge query and a shifted deck. A hit on the wrong body must fail. Test an already repaired scene, duplicate targets, disabled permissions and an edited file between preview and approval. Expect no unauthorized write.

## Prove gameplay

Spawn a character at one end and move toward the far marker at a fixed physics step. Fail on falling below the water, missing the finish within ten seconds or skipping checkpoints. Repeat ten times in both editor and packaged builds. Record failures separately.

## Negative fixtures

negatives.py runs the dock check on two healthy docks, which must pass, and thirteen faulty ones. Twelve must fail. An engine error or timeout never counts as a detection. The check samples points, so a hole between stations or an obstacle on the deck can still pass. The wall fixture records that limit.

## Traversal check

walk.py runs this route headlessly in lanes at x = -1.5, 0 and 1.5. A lane must stand on Dock at z = 4, 0 and -4 and finish within ten seconds. The fix must cross in every lane. Seven faulty docks must each fail in the expected lanes. One of them, a wall across the deck, passes the dock check and is only caught here. Ten headless runs on Godot 4.8 stable gave identical results. The native export check repeats the same route in release builds. The player is a capsule with mask 1 until a real player scene exists.

## Project check

check_projects.py runs review.py on sixteen small projects built around the dock. The eight original passing cases cover the plain dock, a script file, a sub-scene, an autoload, an autoload stored by uid, an image texture, a named class and a game that saves a file. Two broken projects, one with a missing script and one with a damaged image, must stop with an error. A noisy script prints convincing result lines and logs an unrelated error. Its real measurements must still match the plain dock. A script that prints passing results and quits early must produce an engine error. A script that changes the temporary scene must invalidate the result. Three cases use a separate 6 by 16 metre pier with a deck top at 0.5 metres. Enabling its full collider must pass both checks. Shortening or narrowing the collider must fail both checks. Every source file must keep its bytes. These are small made-up projects. No real third-party game has been tested.

## Native export (A10)

Use the standard Godot 4.8 stable editor and Python 3.10+ on Windows or Linux x86-64. Set GODOT as described in the README. Run these commands at the repository root.

    python export_template.py
    python check_export.py --report local-results/export.json

The first command uses curl once to fetch only the native release template from the [official Godot archive](https://github.com/godotengine/godot-builds/releases/tag/4.8-stable). It verifies both the compressed data and the extracted executable against pinned SHA-256 digests and caches the template in local-results. A mismatched cache stops the check. If range downloads are unavailable, set GODOT_TEMPLATES to the full standard Godot_v4.8-stable_export_templates.tpz file and skip preparation. The check verifies that archive before extracting the native binary. When updating Godot, refresh the archive digest, offsets and both sets of template hashes together.

The second command needs no downloads. The optional report filename must be new. Only run this test on the trusted bundled fixture. It starts ten headless editor-binary walks on the repaired copy and builds two native releases. The original disabled dock must cause all three players to fall. The repaired release must cross every checkpoint in all three lanes in ten fresh launches. Both paths use game/dock_route.gd and a fixed 60 Hz step. A failed attempt stops the test and the report retains the trials attempted so far.

Only the dock, the shared route, a temporary project configuration and the export probe enter the export workspace. The probe replaces the editor plugin in that copy. The workspace is removed before launching the executable with its .pck in a clean directory. No editor, project path, script override, Python planner or account is required by the release. It must load the dock as its main scene, identify itself as a release template and write fresh lane evidence matching the exit code. The game and pack are discarded after testing.

This is a headless traversal smoke test. It does not test interactive graphics, sign a distributable build or enforce an operating-system network block. For benchmarking use the separate rendered route.

## GitHub Actions

The AETHER checks workflow runs on every push and supports manual runs from the Actions tab. Windows Server 2025 and Ubuntu 24.04 each use Python 3.12 and Godot 4.8 stable. The workflow verifies the SHA-256 of each official archive before extraction. When updating Godot, update both filenames, the release URL and both digests from the official godot-builds release.

To reproduce locally, set GODOT as described in the README and set AETHER_PYTHON to the same Python executable used below. Run these commands from the repository root on a trusted checkout.

    python verify.py
    python -m unittest -v
    python walk.py
    python negatives.py
    python check_projects.py
    python check_panel.py
    python check_index.py
    python check_planner.py
    python export_template.py
    python check_export.py
    python benchmark.py --mode smoke

The index check uses Godot to rename a node and remove an instance in a temporary project. Both directions of the dependency must disappear on the next query, and the newly saved scene must keep its bytes.

The planner check compares the fixture, rule and mock on temporary copies. All three must produce the same diff, candidate digest and four Godot outcomes. Healthy and ambiguous scenes must stop before trust or testing.

Both runners exercise the benchmark timing, memory sampling and report path headlessly. Ubuntu also runs `xvfb-run -a python benchmark.py --mode quick` with Mesa software Vulkan. Neither diagnostic makes a performance decision. Run the [full benchmark](05-hardware.md#running-the-benchmark-a09) on the target device.

Each suite has its own step. A failure leaves the job red while the other checks continue. The last step checks tracked files against the checkout. Project and panel tests use temporary copies. A green run covers the prototype and native export checks. Apply recovery remains a separate release gate.

## Graphical checks and A11 preparation

Follow the [windowed reproduction steps](validation/README.md#reproduce) for the exported dock. Headless evidence is separate. Linux CI also uses `xvfb-run -a python check_viewer_x11.py` with xdotool on its own X11 display. The test sends Space, resizes each release window to 480 by 800, validates its lane telemetry and exits with Escape. It checks window behavior without grading the rendered pixels. Run `python prepare_study.py --rehearse` from the root with GODOT set. The printed local-results/study-* directory contains participant.zip and facilitator.zip. Keep the facilitator archive private. It includes the participant checksum, scoring key, five ordered sheets, local timer and empty results, events, feedback and summary tables. The participant archive contains [installation instructions](../study/participant/START.md), a task card, questionnaire, integrity checker and two clean demo projects.

The rehearsal checks the untrusted preview and then explicitly trusts the two bundled fixtures in temporary extractions. It leaves both packaged projects untrusted. Check the [protocol](../study/facilitator/PROTOCOL.md) before any separately authorized session. No participant data belongs in version control.

## Release gate

Require a passing positive case, all deliberate defects detected, a successful offline export smoke test and a restored preimage after interrupted apply. Fail closed on missing evidence, engine errors and timeouts. Never count a skipped test as passing.
