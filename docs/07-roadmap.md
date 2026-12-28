# From the verification lab to ATHER Studio

Use the backlog as the working plan. Each milestone ends in a demonstration that can fail.

## Checkpoint after A10

The [windowed diagnostic and engineering review](validation/README.md) cover the Windows prototype based on 6931de2. A05 remains on hold, including interrupted-write tests. A11 has [study materials](../study/facilitator/PROTOCOL.md) ready for review. Sessions conducted so far are zero. Keep A11 queued pending authorization. The milestone descriptions below are planning history.

The [A09 performance follow-up](05-hardware.md#windows-laptop-checkpoint-28-december-2026) passed the full 33.33 ms frame budget on the laptop display adapter. The discrete adapter remains a separate performance limitation. This does not change the usability or editing gates.

## Studio checkpoint

[V01 passed Windows and Ubuntu CI](https://github.com/AkankshuGuleria/ATHER/actions/runs/52335579986) at e1bdebf, including the low-angle drag regression. CI exercises Studio without inference. See the [Studio guide](10-studio.md) for the local model check and the V02 editable import workflow. V02 supports six mesh families and solid materials, including project-local .tres references. Full project loading, textured models and cross-project identity remain outside this milestone.

[V02 passed Windows and Ubuntu CI](https://github.com/AkankshuGuleria/ATHER/actions/runs/52338622343) at 94d724f. The Windows runner exposed a path alias issue with material files, fixed by resolving the project root before checking individual path components.

V03 adds [project-aware handoffs and repeatable multi-agent comparisons](11-agents.md). The reference, local model, self-review and trusted adapter paths share one edit validator. The comparison measures fixed edits only. Cloud access remains unconfigured.

V04 adds a [Playtest tab](10-studio.md#playtest) that records the same route on the saved scene and on a proposed change, then replays both beside the independent checks. It covers the configured dock scene. Steering a character and playing arbitrary scenes remain open.

V06 lets a model or a person [build an object](10-studio.md#build-an-object) from stretched and tilted parts, beyond the ten ready-made shapes. V07 [saves them as new Godot scenes](10-studio.md#save-to-godot) with matching collision. It never changes an existing file, so A05 stays on hold.

## Active direction

Keep each milestone independently testable. The following proposed demonstrations complement the reviewed backlog. They do not relax any earlier gate.

| Stage | Work | Demonstration |
|---|---|---|
| V01 / M4 | Live 3D draft, inspector, manual changes, local Agent_Orch inference and external JSON handoff | Pick a lighthouse, request a new color, see the change, undo it and reject a stale or misdirected reply. Generate a small scene, export JSON and reopen it. |
| V02 / M4 | Import trusted Godot scenes and assets into a separate preview | Map selection to source identity. Preserve unaffected material references and detect a rename or external edit. |
| V03 / M4 | Agent_Orch project context, interchangeable adapters and evaluation | Compare a deterministic baseline, small local model and user-selected agent on the same tasks. Measure correctness, rejection, correction count, elapsed time, tokens and known cost. Require explicit consent and cost limits before any cloud integration. |
| V04 / M5 | Interactive play, runtime selection and evidence in one workspace | Run an isolated trusted prototype, select an instance, inspect a proposed change and replay the same route against both versions. Separate observable output from independent checks. |
| V05 / M5 | Controlled persistence and release readiness | Block until A05 is explicitly resumed and recovery proven, A11 has authorized independent results and the candidate exports offline. |

V01 currently targets built-in shapes and a separate script draft tool. It does not yet turn any arbitrary model-generated repository into an editable game. Keep the original five-developer packet scoped to the original review workflow. Changes to human testing or acceptance criteria require separate review.

## Earlier milestone plan

### M0 and first session

Run the dock check twice and the unit tests. Read the diff. Start A01 by recording the same evidence as JSON. Mock a timeout and confirm that failure remains visible. Commit only after reviewing the changes.

### M1 • Review only

Review A06, the traversal check, then complete A01 to A04. Validate structured proposals against saved scenes. Show the target, exact diff, before and after results and a discard action in a read-only Godot panel. Demo a wrong proposal that the checker rejects.

### M2 • Controlled editing

Complete A05 and A07 to A09. Demonstrate apply, interruption and restore. Add dependency invalidation. Compare the deterministic rule with a mock planner. Benchmark the rendered route. Keep each capability behind its own switch.

### M3 • Private pilot

Complete A10 and A11. Export a clean offline build. Observe five developers. Decide whether to extend the workflow to missing triggers or navigation gaps. Re-estimate effort after each milestone using time recorded per accepted ticket.
