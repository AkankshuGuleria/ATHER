# Proposed M1 interfaces

A01 report example (illustrative values, hashes abbreviated). Use UTC timestamps and complete SHA-256 values in real reports.

    {"schema":1,"task":"dock","started_utc":"2026-12-23T12:00:00Z",
     "engine":"4.8.stable","fixture":"game/dock.tscn",
     "source_hash":"abc","candidate_hash":"def","source_unchanged":true,
     "checks":[{"stage":"baseline","hits":0,"exit":1},
               {"stage":"candidate","hits":3,"exit":0}],
     "status":"passed","reason":null}

Status is passed, failed or error. Failed means an observed mismatch. Error means missing prerequisites, timeout or runner failure. Use null for unavailable fields and a stable reason code. Do not record raw stderr. Only passed returns exit zero. If report creation fails return nonzero. Create exclusively below local-results. Never follow links outside it.

Reason codes. Failed: baseline_mismatch, candidate_mismatch, source_changed. Error: engine_unavailable, engine_timeout, engine_error, unexpected_fixture, runner_error. A rejected report path exits 2 before the engine starts and writes nothing.

A02 proposal example

    {"schema":1,"op":"set_collision_enabled","scene":"game/dock.tscn",
     "node":"Dock/Collision","enabled":true,"base_hash":"abc"}

For M1 allow only this scene, node, operation and an actual boolean. Map enabled to the inverse of Godot disabled. Reject duplicate keys, unknown fields, mismatched hash, locked targets and ambiguous paths. A proposal cannot specify its own verifier. M1 never writes the source.

proposals.py implements this check. VALID means the proposal is allowed, not that the repair works. The runners judge that separately.

Reason codes. File: unreadable_proposal, invalid_json, duplicate_key. Fields: unknown_field, missing_field, wrong_type, unsupported_schema, unsupported_op, unsupported_scene, unsupported_node. Scene: stale_base, unsupported_scene_text, node_not_found, ambiguous_node, wrong_node_type, shape_missing, unsupported_property, no_change. Locks: locked, invalid_locks.

Manual locks live in an optional locks.json at the project root. A lock also covers child nodes. A malformed file or a lock on an unknown node rejects every proposal.

    {"schema":1,"locked":{"game/dock.tscn":["Dock/Collision"]}}

## Review panel
Show task, revision and target above the single-property diff. Display separate baseline and candidate outcomes with the number of checks. Use explicit labels for skipped, stale and timed out. Offer recheck, discard and a one-time trust step. Add apply only after A05 passes recovery tests.

review.py supplies the evidence as one JSON line. It runs the dock check and the player walk on the saved scene (baseline) and on the change (candidate). Each check is passed, failed, timed_out, error or skipped. Only a candidate that passes both, with the scene unchanged, is passed and exits zero.

Status and reason. passed: null. failed: candidate_failed, source_changed. rejected: an A02 reason code or untrusted_project, with every check skipped. error: engine_unavailable, engine_timeout, engine_error, scene_not_loaded, project_has_links, project_copy_failed, import_timeout, runner_error. With --report the same record is saved below local-results without the diff.

Each stage gets its own copy of the game folder without .godot and .git. Links are refused because they could pull in other folders. Godot's import step runs on the first copy when a file may need it, such as an image or a named class. The tested scene is written after that step.

Trust lives in local-trust.json, which Git ignores. It names one game folder. Moving or copying the project needs new trust. A damaged file counts as no trust. The proposal is checked and its diff shown before trust is asked for.

    {"schema":1,"trusted":"C:\\Games\\Lab\\game"}

The panel does not yet notice changes to other project files, such as a script or sub-scene. Recheck after editing them. B02 covers this.

The panel marks a result stale when the scene, proposal or locks.json changes on disk. Unsaved editor changes are not tested. It shows nothing from evidence that is damaged or contradicts itself. The panel is tested only on Godot 4.8 and uses its EditorDock class, which older versions may lack.
