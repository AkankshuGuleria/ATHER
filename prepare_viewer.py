"""Build standalone graphical dock diagnostics in a fresh local-results directory."""
from pathlib import Path
import tempfile

import check_export
import export_template
import verify


def prepare():
    verify.RESULTS.mkdir(exist_ok=True)
    if verify.RESULTS.resolve() != verify.RESULTS:
        raise ValueError("Linked results directory")
    files = check_export.inputs()
    original = files["dock.tscn"]
    fixed = verify.proposal(original)
    with tempfile.TemporaryDirectory() as tmp:
        template = export_template.verified(Path(tmp))
        folder = Path(tempfile.mkdtemp(prefix="viewer-", dir=verify.RESULTS))
        for name, source in (("repaired", fixed), ("disabled", original)):
            destination = folder / name
            destination.mkdir()
            check_export.build(destination, files, source, template)
        editor = folder / "editor"
        editor.mkdir()
        check_export.stage(editor, files, fixed, template)
        (editor / "export_presets.cfg").unlink()
    if check_export.inputs() != files:
        raise RuntimeError("Source changed during build")
    print(folder)
    return folder


if __name__ == "__main__":
    prepare()
