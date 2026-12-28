"""Launch ATHER Studio outside the Godot editor, with optional local Agent_Orch tools."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orch", type=Path, help="trusted Agent_Orch CLI with local-ask")
    parser.add_argument("--server", type=Path, help="trusted llama-server executable")
    parser.add_argument("--model", type=Path, help="Qwen ChatML GGUF beside its tokenizer files")
    args = parser.parse_args()
    env = dict(os.environ, AETHER_PYTHON=sys.executable)
    paths = [args.orch, args.server, args.model]
    if any(paths):
        if not all(path and path.is_file() for path in paths):
            parser.error("Provide --orch, --server and --model together as existing files.")
        for name, path in zip(("AETHER_ORCH", "AETHER_LLAMA_SERVER", "AETHER_GGUF"), paths):
            env[name] = str(path.resolve())
    return subprocess.call([env.get("GODOT", "godot"), "--path", verify.GAME,
                            "--resolution", "1120x640", "--audio-driver", "Dummy",
                            "--script", "res://addons/aether_review/lab_window.gd"], env=env)


if __name__ == "__main__":
    sys.exit(main())
