# V03 | Agent handoffs and comparisons

## Work with an imported scene

Open a trusted .tscn in Studio. Select a mesh and enter a short request. Choose **Ask offline** to use the installed Agent_Orch model, or **Copy request** to work with an agent you choose. Review the text for private names before sharing it. The latter includes a revision. Copy the agent's JSON response into **Paste reply**. A minimal response looks like this.

```json
{"id":"Dock/Surface","yaw":45,"revision":"<exact value from the request>"}
```

Only id, revision and changed color, position, scale or yaw fields belong in a clipboard reply. Recopy if the project, task, selection or draft changes. Undo reverses an accepted edit. Save draft writes a new JSON file. Nothing applies changes to the source scene.

The project summary uses the existing scene index in memory. It includes the current scene, main scene setting, node counts, selected mesh and material, up to five other draft objects, and at most eight names each for scripts, scenes, dependencies and reverse dependencies. Other objects are listed in scene order. A model sees names and properties, without script bodies or absolute workspace paths supplied by Studio. Treat project metadata as untrusted input.

Studio fingerprints project.godot and non-hidden .gd, .cs, .tscn and .tres files. It skips links, nested projects and hidden directories. Without a project root, only the selected scene is indexed. Limits are 4096 directory entries, 256 relevant files and 8 MiB total. Unsupported related scenes are counted under unindexed. Relationships can be incomplete. Changes outside this scope cannot invalidate a request.

## Compare agents from the repository root

Use Python 3.12. The default command runs the three literal reference tasks without a model. The optional local modes use the same trusted Agent_Orch CLI, llama-server and compatible GGUF setup as Studio. Set environment variables AETHER_ORCH, AETHER_LLAMA_SERVER and AETHER_GGUF to their absolute paths. Each GGUF needs tokenizer files alongside it.

```text
python compare_edits.py
python compare_edits.py --local --review --retries 1
python compare_edits.py --model small=/path/to/small.gguf --model other=/path/to/other.gguf
python compare_edits.py --local --agent custom=/path/to/trusted_adapter.py
```

Repeat --agent or --model with distinct names. --review runs the configured model twice per attempt. It sends its own first suggestion back for review. This measures a strategy using one model. --retries allows zero to two further attempts after rejected or incorrect responses, with a short outcome hint. Each task starts from the unmodified dock. All agents see the same initial instructions. The harness compares every object with the expected draft and aborts on tracked project changes.

Read the JSON totals and per-attempt data together. Correct means the complete expected draft matched. Incorrect means a valid change failed the task. Rejected means Studio rejected the edit. Error means an adapter or execution failure. Missing cost or token totals are null. Costs are supplied by adapters. Elapsed time includes model startup and validation. No measurements represent GPU frame pacing.

## Local Python adapter contract

Use only a trusted, offline script. Python runs it with -I in a temporary working directory, with a 180 second timeout per request. It has your account's file and network permissions. Studio does not provide a sandbox or enforce provider billing limits. No cloud adapter or provider credentials are included.

Read one UTF-8 JSON object from standard input until EOF. It contains request_id and prompt. Print just one JSON object. Echo the unique request_id, return an edit for the selected node and optionally supply usage. For example, an adapter receiving a rotation request could return the following.

```json
{"request_id":"<echo>","edit":{"id":"Dock/Surface","yaw":45},"usage":{"model":"local-name","prompt_tokens":120,"completion_tokens":20}}
```

Optional cost_usd must be a non-negative number. Omit unavailable fields. Adapter output never runs as game code. This protocol applies to comparisons. The clipboard uses revision instead of request_id.

## Windows observation

One offline run of Qwen2.5-Coder 1.5B Instruct Q4_K_M changed the deck color, moved the water and rotated the deck. No correction attempts were needed. The tasks state literal target values and do not establish general model quality.

| Strategy | First pass | Input tokens | Output tokens | Total elapsed |
|---|---|---|---|---|
| Literal rules | 3/3 | 0 | 0 | 0.094 s |
| Agent_Orch direct | 3/3 | 1281 | 78 | 25.577 s |
| Same model with review | 3/3 | 2688 | 156 | 49.688 s |
