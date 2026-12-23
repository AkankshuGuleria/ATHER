# One controlled change

Keep the editor, automated planner and physics test independent enough to disagree.

## Read and propose

The editor adapter reads the selected body and its child shapes. Assign a project-relative scene path, node path, property and source digest. Resolve dependencies from the scene on each first read. Cache only after repeated scans become expensive.

## Validate and stage

Accept only set_collision_enabled for the pilot. Require a boolean, an existing matching shape, an unlocked node and an unchanged base. Reject unknown keys. Copy approved inputs to a temporary project. Run one writer at a time.

## Observe and decide

An independent runner loads the candidate and checks the intended body, contact height and route. Return the diff and test evidence to the editor. A rejected proposal expires. Approval applies only to that exact diff and revision.

## Commit and recover

For M2, begin with one saved file and a closed scene. With exclusive ownership, journal the preimage and candidate, recheck disk state and replace on the same filesystem. On restart compare both digests. Preserve any third version and request review. Defer writes if ownership cannot be established.
