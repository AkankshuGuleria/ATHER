# AETHER • Start here
23 December 2026 | Working name | Prototype 0.0.1

**Open ATHER Studio** with `python open_code.py` after setting GODOT as shown below. Choose **Open scene** to edit a supported Godot .tscn as a separate draft. Start in Live scene to pick and edit objects, ask a local Agent_Orch model, or exchange scene JSON with another agent. Build an object makes simple custom objects from parts, with a local model, another agent or by hand, and saves them as new Godot scenes. Playtest runs the saved dock and a proposed repair on copies and replays both side by side. Code lab compares trusted script drafts on temporary copies. See [multi-agent comparisons](docs/11-agents.md), [studio setup](docs/10-studio.md), [architecture](docs/02-architecture.md) and [roadmap](docs/07-roadmap.md).

**First win** — prove a repair without changing the developer's scene. No AI account, network service, pip installation or GPU benchmark required. The included scene is deliberately broken. It is a static test fixture, not a playable game.

For the post-A10 checkpoint, see [interactive validation and engineering review](docs/validation/README.md). Build the graphical diagnostic with `python prepare_viewer.py` after caching the native template. Run `python prepare_study.py --rehearse` to build and check the two private study packets. A11 remains queued and A05 stays on hold.

1. Extract the whole archive. Use Python 3.10+ and Godot 4 standard (tested on 4.8 stable). For installation see [Python](https://www.python.org/downloads/) and [Godot](https://godotengine.org/download/). Open a terminal in the folder containing verify.py.
2. Run the appropriate commands below. GODOT points at the executable, not its folder. Skip setting it if godot is on PATH.

Windows PowerShell (replace the example path)

    $env:GODOT = 'C:\Tools\Godot\Godot.exe'
    py -3 verify.py
    py -3 walk.py
    py -3 negatives.py
    py -3 -m unittest -v

Linux Mint / macOS (adjust for your binary)

    export GODOT="$(command -v godot4 || command -v godot)"
    python3 verify.py
    python3 walk.py
    python3 negatives.py
    python3 -m unittest -v

3. Expect DOCK 0/3, a diff changing disabled from true to false, DOCK 3/3 and PASS. The first failure is intentional. walk.py then walks a player over the fix and seven faulty docks. Expect eight ok lines and PASS. negatives.py runs the dock check on 15 healthy and faulty docks. Expect 15 ok lines and PASS. Re-run to confirm the source is unchanged. To view the scene, import game/project.godot in Godot and press F6 with dock.tscn open. The physics change is invisible. Keep this fixture unchanged for repeat runs.
   To keep a JSON record, add --report local-results/NAME.json to verify.py. The name must be new and inside local-results.
   To check a repair proposal against the saved scene, run proposals.py examples/enable-dock.json. It shows the diff and never writes. VALID means well formed, not tested.
   To test a proposal, run review.py examples/enable-dock.json --trust. It tests a copy of the whole game folder, so scenes may use scripts, sub-scenes, autoloads and images. Those scripts run with your permissions. --trust records that you accept this for the project folder and is needed once. Delete local-trust.json to undo it. In the editor, import game/project.godot and open the AETHER Review tab at the bottom, then select Enable shape or Add player layer and press Check. Both generate a proposal from the saved scene. Select Proposal file to use an existing JSON proposal. It asks for the same trust the first time. The panel needs Python, as above. Set AETHER_PYTHON if it does not start. It never changes the scene. check_panel.py tests the panel and check_projects.py tests sixteen small projects, all in temporary copies.
   To test a different rectangular dock, see the [check file format](docs/09-contract.md#developer-owned-checks-b03). Put checks.json next to review.py and use the same scene path and its saved SHA-256 in the proposal. The editor shows the tested dimensions.
   Run `python scene_index.py` to inspect the saved scene, its dependencies and the files that use it. See [scene indexing](docs/03-agents.md#scene-index-a07) for other queries and limitations.
   To try the optional offline planner, run `python review.py --planner rule` or `python review.py --planner mock`. Both use the same project trust and checks as file review. See [offline planners](docs/03-agents.md#offline-planners-a08).
   For the optional rendered benchmark, run `python benchmark.py` with Godot 4.8 and a graphics device. Allow about ten minutes for six runs. On a hybrid laptop use `--gpu-index N` to pin the same Godot adapter across all trials. See [benchmark modes and results](docs/05-hardware.md#running-the-benchmark-a09).
   For a native release test on Windows or Linux x86-64, run `python export_template.py` once while online, then `python check_export.py` offline. See [export verification](docs/04-testing.md#native-export-a10).
   GitHub Actions runs the [full check suite](docs/04-testing.md#github-actions) on Windows and Linux for each push.
4. Missing executable? Check GODOT and run the binary with --version. Unexpected fixture? Compare against a fresh extraction. Editor resaves or CRLF conversion can change the expected bytes. Never overwrite your own work to reset a test.
5. Optional Git setup in a new extracted folder only. Run git init, then git add . and git commit -m "Baseline dock lab". Use a private working copy. No distribution license has been chosen.
6. Open docs/01-brief.md, then BACKLOG.csv. Continue with the next open item. For a coding assistant use START-PROMPT.md and AGENTS.md. Track risks in RISKS.csv and write evidence using templates.md.

verify.py, walk.py and negatives.py copy only trusted fixture files. review.py copies the whole game folder after you trust it. None of them sandbox scripts, apply fixes or invoke an LLM. A proposal can target the dock or the single scene selected by checks.json. walk.py uses a stand-in capsule player, not a real game character. The byte replacement is intentionally fixture-specific. Do not run unreviewed scenes or scripts with these runners.
