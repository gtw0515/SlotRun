# SlotRun 0.3.1 verification

Verified in Ubuntu under WSL with Python 3.14.4, Git 2.53.0, and a virtual environment at `.venv` inside the project.

```bash
python -m pip install -e '.[dev]'
python -m pytest -p no:cacheprovider -q tests
python -m build --no-isolation --outdir dist
```

The final suite passes 63 tests. It exercises both standalone examples with a wheel in a fresh environment, without torch or any training-project source on the import path; refusal of a duplicate, a changed source, an edited configuration, and both at once, all scoped to one configuration file; a second configuration file starting as a new experiment; force and overwrite; process-tree shutdown; reconciliation after SIGKILL; non-UTF-8 output and paths; source drift; large-file, symbolic-link, and submodule skipping with warnings; project-relative hash paths; and all three comparison formats.

This version removes source archiving, restore, and the `snapshot:` configuration. A record stores one hash over the files Git would track, the relative paths that entered it, every skipped path with its reason, and the configuration file it belongs to. Source recovery is Git's job.

Distribution artifacts are `dist/slotrun-0.3.1-py3-none-any.whl` and `dist/slotrun-0.3.1.tar.gz`. These checks used Linux only. Python 3.11–3.13 and distributed filesystems had no separate test run.
