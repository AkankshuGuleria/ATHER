# Bound the planner

Start with one deterministic planner. Add a model only when it improves a measured task.

## Inputs and memory

Store file path, content digest, node path, type, relations and manual locks in a local SQLite index. Rebuild after a schema mismatch. Invalidate reverse dependencies on changes. Mark dynamic references unknown. Confirm every target against disk before staging.

## Scene index (A07)

Run `python scene_index.py` from the repository root. The default scene comes from checks.json or game/dock.tscn. Pass a project file such as `python scene_index.py game/dock.tscn` to inspect that file. The command reads saved files offline and never launches Godot. To repeat the resave experiment with Godot, run `python check_index.py`.

The JSON result lists the SHA-256 digest, node paths relative to the root (`.`), parent paths, types, effective locks and direct resource bindings. A target beginning with # names a local sub-resource. Locks on a parent cover its children. Only the configured scene accepts manual locks. Unknown lock targets stop the scan.

Dependencies and dependents include indirect links through declared res:// resources in .tscn and .tres files. Missing files are listed separately. The unknown list flags opaque scripts, binary resources and unresolved references such as UID-only paths. The scanner reads standard single-line Godot headings and direct resource assignments. It does not execute scripts, resolve runtime loads, expand inherited scenes or interpret project settings. Unused resource declarations can appear as dependencies.

Every query rebuilds the graph from saved bytes, including reverse links, so a timestamp-preserving edit or schema change needs no manual cache reset. This costs two full project reads. The command checks the inputs again before replacing local-results/scene-index.sqlite3. A failed query returns no graph. Any previous database is historical and can be deleted. Always query through scene_index.refresh() or the CLI for fresh results. Unsaved changes and edits undone between scans are invisible. Review still validates the actual saved target and locks independently before staging.

## Model boundary

The planner sees the task and selected node metadata. It returns a proposed operation and rationale. It cannot run code or grade itself. A separate validator owns permissions. A separate checker owns pass criteria. Reuse the same path for manual proposals.

## Offline planners (A08)

Use `python review.py --planner rule` for the deterministic repair or `python review.py --planner mock` to exercise a simulated provider. File review and editor suggestions still work without the planner module. Choose exactly one input per run.

Both built-in adapters are local Python functions. The host refreshes the scene index and reads the saved collision property. It passes only the task, project-relative scene, selected node path and type, scene digest, disabled state and effective lock flag. The only supported task is enabling Dock/Collision. The adapter returns JSON bytes containing a proposal in the [manual format](09-contract.md) and a printable rationale of 1 to 256 characters. A null proposal means abstention. The adapters have no network or model dependency. They run in the same Python process, so only trusted adapter code belongs here.

The host treats replies as data. It rejects duplicate keys, extra fields, attempts to disable a shape, a different scene and a changed revision. The same proposal validator used for manual files rechecks the saved bytes, schema, node, shape and locks. The same Godot review runs both checks on both copies. A rationale never counts as evidence. The console shows it, and saved reports omit it and the diff.

An already enabled shape yields planner_abstained. Ambiguous scene indexing yields index_unavailable. An invalid envelope yields invalid_planner_reply or a JSON validation error. A provider exception yields planner_error. These outcomes exit nonzero, skip all checks and do not record trust. For an accepted proposal the usual trust prompt applies. Only use --trust on projects whose scripts you trust.

## Offline and cost policy

Default to zero network requests and zero paid inference. If cloud planning is later enabled, show outbound fields and estimated cost before submission. Track input and output usage per run. Stop when pricing is unknown or the project cap is reached.

## Evaluation before expansion

Keep a private set of broken, healthy and ambiguous scenes. Compare a rule, a local model and an optional remote model on correct repairs, correct abstentions, time and cost. A planner that fixes more docks but edits healthy ones fails the pilot.
