# From lab to pilot

Use the backlog as the working plan. Each milestone ends in a demonstration that can fail.

## Checkpoint after A10

The [windowed diagnostic and engineering review](validation/README.md) cover the Windows prototype based on 6931de2. A05 remains on hold, including interrupted-write tests. A11 has [study materials](../study/facilitator/PROTOCOL.md) ready for review. Sessions conducted so far are zero. Keep A11 queued pending authorization. The milestone descriptions below are planning history.

The [A09 performance follow-up](05-hardware.md#windows-laptop-checkpoint-28-december-2026) passed the full 33.33 ms frame budget on the laptop display adapter. The discrete adapter remains a separate performance limitation. This does not change the usability or editing gates.

## M0 and first session

Run the dock check twice and the unit tests. Read the diff. Start A01 by recording the same evidence as JSON. Mock a timeout and confirm that failure remains visible. Commit only after reviewing the changes.

## M1 • Review only

Review A06, the traversal check, then complete A01 to A04. Validate structured proposals against saved scenes. Show the target, exact diff, before and after results and a discard action in a read-only Godot panel. Demo a wrong proposal that the checker rejects.

## M2 • Controlled editing

Complete A05 and A07 to A09. Demonstrate apply, interruption and restore. Add dependency invalidation. Compare the deterministic rule with a mock planner. Benchmark the rendered route. Keep each capability behind its own switch.

## M3 • Private pilot

Complete A10 and A11. Export a clean offline build. Observe five developers. Decide whether to extend the workflow to missing triggers or navigation gaps. Re-estimate effort after each milestone using time recorded per accepted ticket.
