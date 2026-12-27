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

Reason codes. File: unreadable_proposal, invalid_json, duplicate_key. Fields: unknown_field, missing_field, wrong_type, unsupported_schema, unsupported_op, unsupported_scene, unsupported_node. Scene: unreadable_scene, stale_base, unsupported_scene_text, node_not_found, ambiguous_node, wrong_node_type, shape_missing, unsupported_property, no_change. Locks: locked, invalid_locks.

Manual locks live in an optional locks.json at the project root. A lock also covers child nodes. A linked file, a malformed file or a lock on an unknown node rejects every proposal.

    {"schema":1,"locked":{"game/dock.tscn":["Dock/Collision"]}}

## Developer-owned checks (B03)

The optional checks.json beside review.py selects one saved scene for proposals.py and review.py. Without it the defaults are game/dock.tscn, width 4, length 10 and deck_top 0.2. The standalone fixture runners always use the original dock.

    {"schema":1,"scene":"game/levels/pier.tscn","width":6,"length":16,"deck_top":0.5}

All fields are required. Dimensions are metres. Width is 3 to 100, length is 4 to 24 and deck_top is 0 to 10. These limits keep the three lanes separated and the walk within its time budget. Use ASCII letters, digits, underscores and hyphens for path components under game/ and a .tscn extension. Invalid files are rejected with invalid_checks. The proposal and any scene key in locks.json must match the selected scene. Proposals cannot override the geometry or select check scripts.

The rectangular deck is centred at x = z = 0 with its length along z. It needs a Dock body, Dock/Collision shape and Water node below the deck. The player mask stays 1. The outer lanes run 0.5 metres inside the sides. Stations are at the centre and one metre inside each end. Review records the dimensions in geometry and detects edits to checks.json.

## Editor proposals (B04)

Choose Enable shape or Add player layer and press Check. The equivalent commands are `python review.py --suggest enable` and `python review.py --suggest layer`. Both use the saved scene chosen by checks.json. They generate one in-memory proposal, show its diff and use the same trust, lock and evidence checks as file review. Recheck regenerates from the current saved bytes. No proposal file is created. The external JSON format is unchanged.

Enable shape changes an explicit disabled = true on Dock/Collision. Add player layer sets the lowest bit (Godot layer 1) on the Dock StaticBody3D, preserving other layers and the collision mask. The layer must be a single decimal unsigned 32-bit property. Missing collision_layer defaults to 1. An already enabled shape or present player layer yields no_change. Each action tests one property, so a second defect can still fail the candidate.

## Review panel
Show task, revision and target above the single-property diff. Display separate baseline and candidate outcomes with the number of checks. Use explicit labels for skipped, stale and timed out. Offer recheck, discard and a one-time trust step. Add apply only after A05 passes recovery tests.

review.py supplies the evidence as one JSON line. It runs the dock check and the player walk on the saved scene (baseline) and on the change (candidate). Each check is passed, failed, timed_out, error or skipped. Only a candidate that passes both, with the scene unchanged, is passed and exits zero.

Status and reason. passed: null. failed: candidate_failed, source_changed. rejected: an A02 reason code or untrusted_project, with every check skipped. error: engine_unavailable, engine_timeout, engine_error, scene_not_loaded, project_has_links, project_copy_failed, import_timeout, import_failed, staged_scene_changed, runner_error. With --report the same record is saved below local-results without the diff.

Each stage gets its own copy of the game folder without .godot and .git. Links are refused because they could pull in other folders. Godot's import step runs on the first copy when a file may need it, such as an image or a named class. The tested scene is written after that step. Each physics check compares the staged scene digest to its expected version before and after running. Any mismatch stops the review.

Trust lives in local-trust.json, which Git ignores. It names one game folder. Moving or copying the project needs new trust. A damaged, duplicate-key or linked record grants no trust. Trust writes replace the record atomically and refuse linked destinations. The panel shows a diff before asking for trust and checks the preview inputs again when Trust is pressed. Rejected proposals do not record trust. A failed trust write returns trust_write_failed.

    {"schema":1,"trusted":"C:\\Games\\Lab\\game"}

Each review check writes one result to a fresh temporary file. The runner validates the format and exit code. Console output cannot supply a result. On Godot 4.8, diagnostics identified by the push_error call site are allowed. Script and resource errors still stop the review. Trusted code has access to the result file, so this does not protect against malicious scripts.

Review compares saved project files, the proposal and lock bytes before and after testing. A detected change yields source_changed. These comparisons can miss transient changes that are undone between samples.

The panel marks a result stale when any project file, proposal, checks.json or locks.json changes on disk. A background thread checks files at one-second intervals while showing evidence, excluding .godot and .git directories. Large scans can delay stale warnings. Unsaved editor changes are not tested. It shows nothing from evidence that is damaged or contradicts itself. The panel is tested only on Godot 4.8 and uses its EditorDock class, which older versions may lack.
