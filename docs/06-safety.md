# Protect the project

The starter assumes trusted files. A temporary folder protects the original scene from the demo edit, but cannot contain arbitrary scripts.

## Local data boundary

Keep credentials outside the repository. Exclude secrets, private paths, project content and raw prompts from default reports. Treat imported asset text as data. Require explicit per-project approval for any future external processing.

## Execution boundary

Before supporting third-party projects, isolate execution under restricted OS permissions with network disabled, read-only inputs, a disposable output directory and resource limits. Test containment independently. Until then accept only reviewed fixtures and your own projects.

review.py runs the scripts of the project under test, and Godot's import step can run its editor plugins. It refuses until the developer trusts that project folder once. Trust is a decision, not containment: a trusted script can still read, change or send anything the user account can. The copy protects the project's files from ordinary scripts. Each run also gets an empty user folder, so a game cannot find or overwrite its real saves through user://. Never trust a project you have not reviewed.

## Recovery rehearsal

Simulate a crash before and after replacement. Compare the current file with the journal. Recover only a known state. Retain both versions on conflict. Verify restoration by digest and reload the scene. Document owner and evidence against the relevant risk.

## Distribution review

Log source and permission evidence for assets, software and model outputs. Quarantine unclear inputs. Review the project name, licenses, notices and data handling before public distribution. No public release or commercial rights clearance is implied.
