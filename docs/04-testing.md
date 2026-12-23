# Prove the repair

A collision ray answers a narrow question. Player traversal needs a separate experiment.

## Verified baseline

On Godot 4.8 stable, the bundled dock returned zero of three hits before the patch and three after. Rays cross the centerline at z = -4, 0 and 4. Each hit must identify Dock at y = 0.2 within 0.01 units. The original bytes remained unchanged.

## Prevent false positives

Add a second body under the dock, an off-edge query and a shifted deck. A hit on the wrong body must fail. Test an already repaired scene, duplicate targets, disabled permissions and an edited file between preview and approval. Expect no unauthorized write.

## Prove gameplay

Spawn a character at one end and move toward the far marker at a fixed physics step. Fail on falling below the water, missing the finish within ten seconds or skipping checkpoints. Repeat ten times in both editor and packaged builds. Record failures separately.

## Traversal check

walk.py runs this route headlessly in lanes at x = -1.5, 0 and 1.5. A lane must stand on Dock at z = 4, 0 and -4 and finish within ten seconds. The fix must cross in every lane. Seven faulty docks must each fail in the expected lanes. Five of them pass the three-ray check: a wrong collision layer, three small pads, a 10 cm strip, a shifted collider and a wall across the deck. Ten headless runs on Godot 4.8 stable gave identical results. Packaged builds are untested. The player is a capsule with mask 1 until a real player scene exists.

## Release gate

Require a passing positive case, all deliberate defects detected, a successful offline export smoke test and a restored preimage after interrupted apply. Fail closed on missing evidence, engine errors and timeouts. Never count a skipped test as passing.
