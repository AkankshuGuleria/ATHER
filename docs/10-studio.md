# ATHER Studio | V01 working preview

## Start the visual editor

From the repository root, use Python 3.12 and Godot 4.8. Set GODOT to the executable as in the [setup guide](../README.md). Run `python open_code.py`. The Live scene tab opens a disposable lighthouse scene. The separate dock verification workflow still uses the original fixture.

For offline generation use an existing trusted Agent_Orch installation with the local-ask command, llama-server and a compatible Qwen ChatML GGUF. Place tokenizer.json and tokenizer_config.json alongside the GGUF. Supply actual paths for all three arguments.

```text
python open_code.py --orch "path/to/agent-orch" --server "path/to/llama-server" --model "path/to/model.gguf"
```

The launcher does not install models or sign into services. Without these tools, use manual editing or clipboard exchange. Studio uses Python at design time. The existing exported dock game remains independent.

## First edit

1. Click the lighthouse or choose Beacon in the object list. Drag with the left button to move it on the ground plane. Right-drag to orbit, scroll to zoom and use Frame all to recover the view.
2. Try the position, size, yaw and color controls. Use + Object, Duplicate or Remove for manual composition.
3. Choose **Edit selection**, type "Change the color to blue #2060ff." and click **Ask offline**. A valid reply updates the visible draft immediately. Use Undo and Redo to compare. Check the result yourself. Valid properties alone cannot establish artistic intent.
4. Try **Add objects** to extend the scene or **New scene** to replace the draft. Start small with "Make two trees and a small red boat." A small model may return malformed data or select the wrong ID. Simplify the request and retry.
5. Use **Export draft** before closing. Each export creates a new scene JSON file under local-results. **Open scene** reloads a snapshot. Closing loses unsaved edits. These snapshots contain object properties, without scripts, cameras or imported assets.

![Godot viewport after a real local Qwen edit](validation/studio-v01.png)

## Use another agent

**Copy asset** copies the selected object's JSON properties for reference. For an editable round trip, enter the instruction and use **Copy request**. Review the clipboard before sharing with an external agent. Ask for a single JSON object. Copy the answer and click **Paste reply** without changing the draft, selected object, mode or instruction. The agent must echo the exact revision from the prompt. If rejected, copy a fresh request.

An edit reply looks like `{"id":"Beacon","color":"#2060ff","revision":"<exact revision>"}`. Only position, scale, yaw and color may change. For adding or replacing objects, include the revision beside the objects array. A standalone JSON file for Open scene looks like this.

```json
{"objects":[{"id":"Pine","kind":"tree","position":[0,0,0],"color":"#338855","scale":1,"yaw":0}]}
```

Use 1 to 48 unique IDs, each starting with an ASCII letter followed by up to 31 letters, digits, underscores or hyphens. Choose box, sphere, cylinder, cone, tree, lighthouse, boat, rock, island or pier. Keep coordinates within -20 to 20, scale within 0.1 to 5 and yaw within -360 to 360 degrees. Use six-digit hex colors.

## V02 preview of a saved scene

In Live scene choose **Open scene** and select a trusted Godot text scene such as `game/dock.tscn`. A separate read-only window shows the deck and water. Pick a mesh or use the list to focus on it. Right-drag to orbit and scroll to zoom. Hover over clipped details for the full text.

**Copy reference** copies the filename, file revision, node path, mesh and material IDs and preview geometry to the clipboard. Review before sharing. If the source changes or disappears, reopen it to refresh the reference. Closing the window returns to the unchanged live draft.

![Read-only dock preview on Windows](validation/studio-v02.png)

The first importer accepts small scenes up to 64 KiB with up to 48 embedded BoxMesh or horizontal PlaneMesh objects, simple translations and solid StandardMaterial3D colors. Planes use a thin box for picking. Lighting and the camera come from Studio. This view omits physics and scripts. External resources, other shapes, arbitrary transforms and editing imported assets remain pending.

## Code lab

Load a trusted game-relative script or use the scratch example. Paste a draft or ask the configured local model. Review the differences and confirm the exact code before running. The scratch example uses a SceneTree script. Main scene and Dock walk exercise the fixture on temporary copies. Read the headless output separately from the visual draft.

**Run only code you trust.** The temporary copy is not a security sandbox. A script can read or change files and use the network with your permissions. Copy prompt can include source code. Keep private material local.

## Checkpoint and limits

Windows smoke test with Qwen2.5-Coder 1.5B Instruct Q4_K_M via Agent_Orch changed Beacon to blue. The captured request used 147 input tokens and 60 output tokens in 4.2 seconds. This single observation measures the request, not frame pacing or model accuracy.

Run `python verify.py`, `python -m unittest` and `python check_studio.py` with GODOT configured. Automated Studio checks run without an installed model. Repeat the first edit manually to check actual local inference.

V01 covers built-in shapes. Importing arbitrary projects, mapping runtime instances to source files, direct cloud adapters and interactive game testing remain on the [roadmap](07-roadmap.md). A05 stays on hold. A11 sessions have not begun. For the earlier workflow, use the original README commands or a separate checkout of 32d5672. Keep any exported drafts separately.
