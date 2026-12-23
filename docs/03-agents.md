# Bound the planner

Start with one deterministic planner. Add a model only when it improves a measured task.

## Inputs and memory

Store file path, content digest, node path, type, relations and manual locks in a local SQLite index. Rebuild after a schema mismatch. Invalidate reverse dependencies on changes. Mark dynamic references unknown. Confirm every target against disk before staging.

## Model boundary

The planner sees the task and selected node metadata. It returns a proposed operation and rationale. It cannot run code or grade itself. A separate validator owns permissions. A separate checker owns pass criteria. Reuse the same path for manual proposals.

## Offline and cost policy

Default to zero network requests and zero paid inference. If cloud planning is later enabled, show outbound fields and estimated cost before submission. Track input and output usage per run. Stop when pricing is unknown or the project cap is reached.

## Evaluation before expansion

Keep a private set of broken, healthy and ambiguous scenes. Compare a rule, a local model and an optional remote model on correct repairs, correct abstentions, time and cost. A planner that fixes more docks but edits healthy ones fails the pilot.
