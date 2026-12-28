"""Local AETHER Code worker. One JSON input line, one JSON result. Never applies edits."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import engine
import project
import verify

LIMIT = 65536
SCRATCH = "scratch.gd"
START = 'extends SceneTree\n\nfunc _initialize():\n    print("Hello from ATHER")\n    quit()\n'


def text(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value or len(value.encode()) > LIMIT:
        raise ValueError("Use one non-empty UTF-8 script of at most 64 KiB.")
    return value.replace("\r\n", "\n").replace("\r", "\n")


def unpack(value):
    value = text(value)
    fence = chr(96) * 3
    if fence not in value:
        return value
    blocks = re.findall("^" + fence + r"(?:gdscript|gd|godot)?[ \t]*\n(.*?)^" + fence + r"[ \t]*$",
                        value, re.M | re.S | re.I)
    if len(blocks) != 1 or value.count(fence) != 2:
        raise ValueError("Paste a single GDScript file or one fenced code block.")
    return text(blocks[0])


def snapshot(root):
    return {p.relative_to(root).as_posix(): project.digest(p).hex() for p in project.files(root)}


def inputs(target, mode):
    if mode not in ("script", "scene", "walk"):
        raise ValueError("Unknown run mode.")
    if target == SCRATCH:
        if mode != "script":
            raise ValueError("Scratch runs as a standalone SceneTree script.")
        return START, {}
    if not isinstance(target, str) or not re.fullmatch(r"(?:[\w-]+/)*[\w-]+\.gd", target):
        raise ValueError("Choose a project-relative .gd file.")
    files = snapshot(verify.GAME)
    if target not in files or target.startswith("addons/"):
        raise ValueError("Select an existing game script outside addons.")
    source = (verify.GAME / target).read_bytes()
    if hashlib.sha256(source).hexdigest() != files[target]:
        raise ValueError("Saved file changed. Reload it.")
    return text(source.decode("utf-8-sig")), files


def revision(target, mode, files, draft):
    payload = json.dumps([target, mode, files, draft], sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()


def diff(target, original, draft):
    def lines(code):
        return [line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                for line in code.splitlines(True)]
    return "".join(difflib.unified_diff(lines(original), lines(draft),
                                        "base/" + target, "draft/" + target))


def prompt(task, draft):
    if not isinstance(task, str) or not task.strip() or len(task) > 1000:
        raise ValueError("Enter a task of up to 1000 characters.")
    return ("Rewrite the complete Godot 4 GDScript below. Return one gdscript code block only. "
            "Keep its base class. Do not use files, networking, shell commands or editor tools.\n"
            "Task: " + task + "\nCurrent script:\n" + draft)


def infer(message, model_path=None):
    """Only the operator's environment selects tools. The reply is always an untrusted draft."""
    paths = [Path(os.environ.get(k, "")) for k in ("AETHER_ORCH", "AETHER_LLAMA_SERVER", "AETHER_GGUF")]
    if model_path is not None:
        paths[2] = Path(model_path)
    if not all(p.is_absolute() and p.is_file() for p in paths):
        raise ValueError("Start with the Agent_Orch launcher or use Paste / Load.")
    cli, server, model = paths
    if len(message.encode()) > 12000:
        raise ValueError("Draft too large for local-ask. Use Copy prompt and an external agent.")
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, AGENT_ORCH_HOME=tmp, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        result = subprocess.run([cli, "local-ask", message, "--server", server, "--model", model,
                                 "--tokenizer-dir", model.parent, "--window", "4096", "--output", "768"],
                                cwd=tmp, env=env, capture_output=True, timeout=180)
    if result.returncode:
        raise ValueError("Agent_Orch local-ask failed. Check model, tokenizer, output limit and task size.")
    reply = json.loads(result.stdout)
    if not isinstance(reply, dict) or reply.get("status") != "ok":
        raise ValueError("No completed response from Agent_Orch.")
    return text(reply.get("untrusted_model_output")), {
        k: reply.get(k) for k in ("model", "prompt_tokens", "completion_tokens")}


def ask(task, draft):
    answer, usage = infer(prompt(task, draft))
    return {"draft": unpack(answer), "usage": usage}


def launch(folder, args):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile, tempfile.TemporaryFile() as stream:
        env = {k: os.environ[k] for k in ("PATH", "LANG", "WINDIR", "SystemRoot") if k in os.environ}
        env.update(dict.fromkeys((*engine.USER_FOLDERS, "USERPROFILE", "TEMP", "TMP", "TMPDIR"), profile))
        cmd = [os.getenv("GODOT", "godot"), "--headless", "--path", folder, *args]
        start = time.monotonic()
        try:
            result = subprocess.run(cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=25)
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "exit": None, "output": "Godot exceeded 25 seconds."}
        stream.seek(0)
        output = stream.read(LIMIT + 1)
        log = output[:LIMIT].decode("utf-8", "replace")
        status = "error" if result.returncode or "ERROR:" in log else "finished"
        if len(output) > LIMIT:
            log += "\n[Output truncated. Result incomplete.]"
            status = "incomplete"
        return {"status": status, "exit": result.returncode, "output": log,
                "ms": round((time.monotonic() - start) * 1000)}


def run_copy(target, mode, files, code):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        if target == SCRATCH:
            (folder / "project.godot").write_text("config_version=5\n")
        else:
            for name in files:
                dest = folder / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(verify.GAME / name, dest)
            if snapshot(folder) != files:
                raise ValueError("Project changed during copying. Preview again.")
        path = folder / target
        if code is not None:
            path.write_bytes(code.encode())
        digest = project.digest(path)
        if files and project.needs_import(project.files(folder)):
            imported = launch(folder, ["--import"])
            if imported["status"] != "finished":
                return imported
        if mode != "script":
            checked = launch(folder, ["--check-only", "--script", "res://" + target])
            if checked["status"] != "finished":
                return checked
        if project.digest(path) != digest:
            raise ValueError("Staged script changed before execution.")
        args = ["--fixed-fps", "60", "--quit-after", "1200" if mode == "walk" else "180"]
        if mode != "scene":
            args += ["--script", "res://" + ("walk.gd" if mode == "walk" else target)]
        result = launch(folder, args)
        if not path.is_file() or project.digest(path) != digest:
            raise ValueError("Staged script changed during execution.")
        return result


def handle(action, data):
    if action == "ask":
        return ask(data["task"], text(data["draft"]))
    if action == "prompt":
        return {"prompt": prompt(data["task"], text(data["draft"]))}
    if action == "paste":
        return {"draft": unpack(data["draft"])}
    target, mode = data["target"], data["mode"]
    base, files = inputs(target, mode)
    if action == "load":
        return {"draft": base}
    draft = text(data["draft"])
    stamp = revision(target, mode, files, draft)
    if action == "preview":
        return {"diff": diff(target, base, draft), "revision": stamp}
    if action != "run-reviewed" or data.get("revision") != stamp:
        raise ValueError("Review the current diff first. The project, mode or draft changed.")
    before = run_copy(target, mode, files, None if files else base)
    if files and snapshot(verify.GAME) != files:
        raise ValueError("Saved project changed during the baseline. Draft run cancelled.")
    after = run_copy(target, mode, files, draft)
    if files and snapshot(verify.GAME) != files:
        raise ValueError("Saved project changed. Disregard these results.")
    return {"before": before, "after": after, "revision": stamp}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["load", "ask", "prompt", "paste", "preview", "run-reviewed"])
    args = parser.parse_args()
    start = time.monotonic()
    try:
        result = handle(args.action, json.loads(sys.stdin.buffer.readline(512 * 1024)))
    except (ValueError, OSError, subprocess.SubprocessError, project.ProjectError, KeyError, TypeError) as exc:
        result = {"error": str(exc) if type(exc) is ValueError or isinstance(exc, project.ProjectError)
                  else "Cannot complete request. Check input, engine and local tools."}
    result["elapsed_ms"] = round((time.monotonic() - start) * 1000)
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
