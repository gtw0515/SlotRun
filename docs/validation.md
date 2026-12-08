# SlotRun 0.2.0 verification

Verified in Ubuntu under WSL with Python 3.14.4, Git 2.53.0, and a virtual environment at `.venv` inside the project.

```bash
python -m pip install -e '.[dev]'
python -m pytest -p no:cacheprovider -q tests
python -m build --no-isolation --outdir dist
```

The final suite passes 59 tests. It exercises both standalone examples with a wheel in a fresh environment, without torch or any training-project source on the import path; duplicate prevention by configuration identity and source hash; force and overwrite; process-tree shutdown; reconciliation after SIGKILL; non-UTF-8 output and paths; source drift; large-file skipping and warnings; and all three comparison formats.

This version removes source archiving, restore, and the `snapshot:` configuration. A record stores one hash over the files Git would track, with `.gitignore` applied and files above 10 MiB skipped and reported. Source recovery is Git's job.

Distribution artifacts are `dist/slotrun-0.2.0-py3-none-any.whl` and `dist/slotrun-0.2.0.tar.gz`. These checks used Linux only. Python 3.11–3.13 and distributed filesystems had no separate test run.
