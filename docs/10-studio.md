# ATHER Studio | V02 editable imports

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
4. Try **Add ready-made objects** to extend the scene or **New ready-made scene** to replace the draft. For anything else, [build an object](#build-an-object). Start small with "Make two trees and a small red boat." A small model may return malformed data or select the wrong ID. Simplify the request and retry.
5. Use **Export draft** before closing. Each export creates a new scene JSON file under local-results. **Open scene** reloads a snapshot. Closing loses unsaved edits. These snapshots contain object properties, without scripts, cameras or imported assets.

![Godot viewport after a real local Qwen edit](validation/studio-v01.png)

## Build an object

Choose **Build an object**, describe one thing such as "A wooden chair", and use **Ask offline** or **Copy request**. The new object joins the scene to the right of the others and is selected. Use Frame all to see everything again.

A custom object has 1 to 32 parts. Each is a box, sphere, cylinder, cone or wedge that can be stretched, tilted and colored. Choose a part in the list, or double-click it in the picture. Then change its position, size (W, H, D), tilt, shape or color. Duplicate and Remove act on the chosen part. Pick **Whole object** to move, turn or scale everything together. **+ Object / Custom** starts one by hand. A draft holds up to 200 parts in all custom objects.

With a part chosen, **Edit selection** changes only that part. The color strip of the whole object repaints the parts that use its main color. Parts with their own color keep it.

There are two ways to ask for an object.

| Route | What the model writes | Suits |
|---|---|---|
| Ask offline | One line per part, such as `roof: wedge 3.4 1 2.8 #4a4a50 on walls`. AETHER calculates the positions. | Basic local models, which know what belongs where but not the coordinates |
| Copy request, then Paste reply | JSON with exact positions, sizes and tilts | Capable agents |

Both go through the same checks. AETHER centers the object, stands it on the ground and corrects sizes that are far too large or small. It cannot tell whether the result looks like what you asked for. Check that yourself.

![Built from exact parts through Paste reply, with the cabin chosen](validation/studio-v06.png)

**Expect rough results from a very small model.** With Qwen2.5-Coder 1.5B on 29 December 2026, a chair and the basic form of a house came out recognizable. A robot and a snowman did not, and the house door stood on the roof. Asked to make a sword blade 3 meters tall, the model changed its depth. The car in the picture was written by a larger model.

Custom objects are simple low-poly drafts. They have no textures, curves or animation.

## Save to Godot

**Save to Godot / Selected object as a new scene** writes a file such as `game/objects/wooden_table.tscn`. In the Godot editor, drag it from the FileSystem dock into your scene. The file needs no scripts or other files, so you can also copy it to another Godot 4.8 project. **Whole draft as a new scene** saves every object in its place.

- **It only creates files.** If the name is taken it adds a number, such as `wooden_table_2.tscn`. Existing scenes are never opened or changed. A linked objects folder is refused.
- **Solid** is on by default. Each part gets a collision shape that matches what you see, so players can stand on it. Switch it off in the same menu for things such as a sword in a hand.
- The object starts at the origin, at its current size and without its yaw. The sea in the picture is not saved.
- After writing, Studio loads the file again and compares its parts, colors and collision with the original. A file that differs is removed and you see an error.

The collision has no physics of its own. Saved objects stay where you put them and do not fall or roll. Saving again after a change makes another file, so placed copies of the first one do not update. Keep the exported JSON draft if you want to edit the object later. **Open scene** can show a saved object of up to 48 parts and 64 KiB, but as separate meshes.

A new file is a project change, so earlier review results in the panel turn stale. Delete unwanted files yourself.

## Use another agent

**Copy asset** copies the selected object's JSON properties for reference. For an editable round trip, enter the instruction and use **Copy request**. Review the clipboard before sharing with an external agent. Ask for a single JSON object. Copy the answer and click **Paste reply** without changing the draft, selected object, mode or instruction. The agent must echo the exact revision from the prompt. If rejected, copy a fresh request.

An edit reply looks like `{"id":"Beacon","color":"#2060ff","revision":"<exact revision>"}`. Only position, scale, yaw and color may change. With a part chosen, the reply names the part instead, such as `{"part":2,"color":"#2060ff","revision":"<exact revision>"}`. For adding or replacing objects, include the revision beside the objects array. A standalone JSON file for Open scene looks like this.

```json
{"objects":[{"id":"Pine","kind":"tree","position":[0,0,0],"color":"#338855","scale":1,"yaw":0}]}
```

Use 1 to 48 unique IDs, each starting with an ASCII letter followed by up to 31 letters, digits, underscores or hyphens. Choose box, sphere, cylinder, cone, tree, lighthouse, boat, rock, island, pier, or custom with a list of parts. Keep coordinates within -20 to 20, scale within 0.1 to 5 and yaw within -360 to 360 degrees. Use six-digit hex colors.

## V02 editable Godot imports

1. Choose **Open scene** and select a trusted .tscn such as game/dock.tscn. A separate draft opens. Select by clicking a mesh or using the list. Use Focus to center it, right-drag to orbit and scroll to zoom.
2. Drag on the ground plane or edit world X, Y and Z. Scale and yaw are relative to the imported transform. Click the color strip to recolor one instance. Undo and Redo operate inside this draft.
3. Try "Change the color to blue #2060ff." with **Ask offline**. Only the selected node can change. Use [Copy request and Paste reply](11-agents.md) for revision-checked external edits. **Copy reference** copies the selection, revision and current edit for an external agent. Check the clipboard before sharing.
4. **Save draft** writes a new import-*.json under local-results. Reopen the original scene and use **Load draft** inside its window to restore edits. Closing discards unsaved changes. If the scene or material changes, reopen the scene. Older drafts are rejected when the fingerprint differs.

![Actual Windows import after Agent_Orch recolored the deck](validation/studio-v02-edit.png)

Supported scenes use up to 48 embedded BoxMesh, PrismMesh, horizontal PlaneMesh, QuadMesh, SphereMesh, CapsuleMesh or CylinderMesh instances. Position and nested Transform3D are supported. Use opaque StandardMaterial3D colors, roughness and metallic values embedded or in simple project-local res:// .tres files. Each file is limited to 64 KiB. Use Godot's serialized Transform3D for rotation and scale.

This is a static mesh draft with independent instance edits. Planes and quads use thin boxes, tessellation uses Studio defaults and lighting comes from Studio. Editing a parent mesh does not move its children. Scripts, connections, physics simulation, textures, arbitrary models and instanced subscenes are outside the supported set. Save never modifies the original scene.

## Playtest

1. Open the **Playtest** tab. Choose **Enable shape**, **Add player layer** or a proposal file. Press **Run both versions**.
2. The first run shows the exact change and asks you to trust the project, as the review panel does. Trust is shared with that panel.
3. Watch the saved scene and the changed one side by side. Use Play, Pause and the slider. Right-drag or scroll on either picture moves both cameras. Green marks active collision and red marks disabled collision.
4. Click an object or use the list to compare its running values. Objects that differ are marked as changed, and the first of them is selected.

**The checks decide, not the picture.** The dock check and player walk run first, exactly as in review.py. Then a separate run on the same copies records the same route. The recording cannot change the verdict. If the two disagree, the caption says so. Results turn stale when a project file changes.

The game never runs inside Studio. This is a replay of a finished run on the configured dock scene, so you cannot steer a character. Objects are drawn from their recorded shapes and plain colors. Textures and scripted animation are not shown, and unusual meshes appear as boxes. A recording covers up to 200 objects. The project's scripts share the recording process, so they could distort it. Colors and positions come from the start of the run, apart from the three players.

From a terminal, `python playtest.py --suggest enable` prints the same evidence and recording as JSON.

## Code lab

Load a trusted game-relative script or use the scratch example. Paste a draft or ask the configured local model. Review the differences and confirm the exact code before running. The scratch example uses a SceneTree script. Main scene and Dock walk exercise the fixture on temporary copies. Read the headless output separately from the visual draft.

**Run only code you trust.** The temporary copy is not a security sandbox. A script can read or change files and use the network with your permissions. Copy prompt can include source code. Keep private material local.

## Checkpoint and limits

Windows smoke test with Qwen2.5-Coder 1.5B Instruct Q4_K_M via Agent_Orch changed Beacon to blue. The captured request used 147 input tokens and 60 output tokens in 4.2 seconds. This single observation measures the request, not frame pacing or model accuracy.

Run `python verify.py`, `python -m unittest` and `python check_studio.py` with GODOT configured. Automated Studio checks run without an installed model. Repeat the first edit manually to check actual local inference.

V01 covers built-in shapes, V06 adds objects made of parts and V07 saves them as Godot scenes. Importing arbitrary projects, mapping runtime instances to source files, direct cloud adapters and interactive game testing remain on the [roadmap](07-roadmap.md). A05 stays on hold. A11 sessions have not begun. For the earlier workflow, use the original README commands or a separate checkout of 32d5672. Keep any exported drafts separately.
