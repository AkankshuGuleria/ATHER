# ATHER Studio architecture

The developer works in ATHER. Godot renders the draft and runs tests. Agent_Orch connects local inference today and is the intended home for project context, task routing and model comparison. ATHER owns the scene and decides whether a reply can change it. A model never supplies executable instructions to the visual editor.

## V03 project context and comparisons

agent_context.py builds a bounded, in-memory index of project text files. studio_agent.py binds clipboard requests to the selection, task, draft, scene and project revision. The worker checks freshness again after inference. The UI separately rejects replies to superseded requests. No agent chooses the source path or gains an apply operation.

compare_edits.py scores the entire resulting draft against fixed expected changes. edit_agents.py supplies a two-pass strategy and a trusted local adapter protocol. Each adapter receives a fresh request ID. The local CLI supports several named GGUF models. See [agent handoffs and comparisons](11-agents.md) for limits and report semantics.

## Editable imports (V02)

Open scene passes the selected .tscn through studio_agent.py to scene_preview.py. The parser reads bounded text, composes world transforms and resolves supported solid material files beneath the project root. The editor constructs fresh mesh and material instances. It never loads the source scene into the engine.

The snapshot keeps node paths, mesh IDs, material IDs and dependency hashes. A separate array stores absolute world positions, relative yaw and uniform scale, and color per instance. Editing one shared material user leaves the other instances intact. Scene and material changes invalidate clipboard export, saves, loads and model replies. The worker validates the current file fingerprint and node order for each operation. Saved drafts contain only the fingerprint and per-node values. The original .tscn and .tres files are never write targets.

## Live editing path (V01)

    Developer selection + task
                |
    ATHER Studio (Godot) ----------> copy request for another agent
                |                              |
    studio_agent.py -> Agent_Orch local-ask    | paste JSON
                |             |                |
                |      local Qwen model        |
                v             v                v
              validate identity, revision, fields and bounds
                                |
                   replace one in-memory draft
                                |
                  Godot viewport + undo history
                                |
                   optional new JSON snapshot

| Owner | Current responsibility | Boundary |
|---|---|---|
| open_code.py and lab_window.gd | Launch the standalone desktop and switch between Live scene and Code lab | No model is required to launch |
| studio.gd | Selection, inspector, history, file picker, clipboard and asynchronous request lifecycle | Active selection, task or draft changes invalidate pending work |
| studio_world.gd | Mesh construction, ray picking, movement, orbit and framing | Only built-in geometry and materials |
| studio_agent.py | Build compact tasks, parse one JSON reply, enforce operation scope and export snapshots | No script loading, network calls or model-chosen file paths |
| code_lab.infer | Invoke a configured Agent_Orch CLI using local-ask and report token counts | Executable and GGUF paths come from the operator |
| code_panel.gd and code_lab.py | Edit a script buffer, preview the diff and compare console output on separate copies | Each execution requires a reviewed revision and explicit confirmation |
| Existing review.py pipeline | Evaluate the supported collision proposal with independent Godot checks | Unchanged proposal validation, locks, trust, evidence and stale checks |

### State and handoff

One draft contains 1 to 48 objects. An ID is unique within the draft. A selected edit can change only its position, color, uniform scale or yaw. The inspector and mesh picker refer to the same ID. Adds require new IDs. A new scene replaces the draft in a single undoable operation. The scene is separate from the on-disk Godot project and its dependency graph. Visual undo keeps up to 60 preceding snapshots. Closing the app drops session state unless the user exports a JSON snapshot.

The local path sends one task and bounded metadata to a separate process. An edit includes the selected object. An add includes occupied IDs. The reply is untrusted, even from a local model. The UI checks the request version before updating. Clipboard requests include a content fingerprint covering the scene, selection, mode and task. The responder must echo that revision. This detects stale data and does not authenticate a provider. The clipboard is user-controlled. No cloud API or repository credentials are configured here.

The code path has different permissions. The user may deliberately copy a prompt containing code or send it to the local tool. The editor never runs a returned script automatically. Only trusted scripts should be executed. Disposable copies protect against ordinary project edits but do not contain arbitrary filesystem or network access. Script output is a diagnostic, never independent acceptance evidence.

## Preserved repair and verification architecture

The original review dock remains a separate workflow. Read the selected body, collider, scene path, dependencies and source digest from saved data. A file proposal accepts the existing typed collision operation. The generated editor proposals also support the constrained layer repair. Lock and digest checks precede testing. The runner imports copies when required, checks baseline and candidate separately and records station and traversal results. A stale or malformed result cannot establish a pass. See the [existing contract](09-contract.md).

The dependency index, offline planners, benchmark and native exports keep their command-line entry points. The export builds from a narrow fixture allowlist. No studio, model or Python dependency is added to the exported game. A05 remains on hold. Journaled writes, concurrent-edit protection and interrupted restore remain prerequisites for a future apply feature.

## Planned integration boundaries

V02 will map draft IDs onto imported assets and saved node identities. V03 will let Agent_Orch supply verified, budgeted project context, with explicit adapter selection, usage accounting and a task journal. The studio should pass revision-bound requests and receive data, regardless of provider. V04 will connect trusted play sessions to the existing independent evidence workflow. Selection in a running game needs an explicit mapping back to editable source objects. V05 depends on recovery and authorized human usability evidence.

Current exclusions include arbitrary scene import, native cloud provider calls, autonomous code execution, live patching of a running game and writing back to the source project. See the [roadmap](07-roadmap.md) and [studio instructions](10-studio.md).
