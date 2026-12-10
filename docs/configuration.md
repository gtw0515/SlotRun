# Experiment configuration

English | [简体中文](configuration.zh-CN.md)

Experiment files are static YAML or JSON. Duplicate keys, unknown tool fields, cyclic YAML, and values outside JSON are rejected. `params` and slot parameters accept JSON objects with application-defined fields. All strings sent as argv are literal, including empty arguments and shell metacharacters. To use shell features, provide a shell explicitly in argv.

| Field | Default or rule |
| --- | --- |
| `version` | Required integer `1`. |
| `project_root` | Invocation directory. An override resolves relative to where you ran SlotRun. A Git work tree is required; a commit is not. |
| `runs_dir` | `runs`, relative to project root. One independent collection of runs. |
| `slots_dir` | `slots`, relative to and confined within project root. |
| `command` | A nonempty argv list, with a nonempty executable. Supply exactly one of this field and `slots.launcher`. |
| `slots` | Each category has a `variant` and an optional `params` object. Names are simple Python identifiers. |
| `params` | `{}`. Accessible from static `config.json` and the launcher context. |
| `inputs.configs` | `[]`. File paths relative to project root. SlotRun freezes the original bytes and records where the copies were written. |
| `inputs.assets` | `[]`. Each item has a project-relative or absolute `path` and optional `fingerprint`. |
| `metrics` | `metrics.json`, a path within the run. The application writes a JSON object here. |
| `capture_env` | `[]`. Names of inherited environment variables to record and replay, including whether they were unset. |
| `process.grace_seconds` | `10`. Nonnegative seconds allowed before escalating to SIGKILL. |
| `source` | Omitted for an independent run. Use an explicit `path`, or an upstream `run` in the same collection plus an in-run `artifact`. Both forms accept `fingerprint`. |

Asset fingerprint modes are `none` (the default for `inputs.assets`), `metadata` (path, size, modification time), and `sha256` (the default for `source`). Files and directories are supported. A hashed directory is traversed in stable path order and symbolic links in it are rejected. Start-up checks require explicit input and source paths to exist.

## Launcher

A launcher is a selected slot under `slots/launcher/<variant>.py`. Its real callable is invoked as `entry(context, **slot_params)`. Return `{"argv": [...], "env": {...}}` with an optional `cwd`. A relative cwd resolves against the directory where SlotRun was invoked. An environment value of `null` removes a variable. Write the launcher as a CPU-side function that describes a command and has no write or process-starting side effects.

The context provides project root, invocation cwd, run and checkpoint paths, `config_path`, business parameters, source information, and the `dry_run` flag. Context mappings are read-only. The child inherits its environment, with launcher changes applied before injecting `SLOTRUN_CONFIG`, `SLOTRUN_RUN_DIR`, and `SLOTRUN_CKPT_DIR`. These three names are reserved. Launcher environment changes and explicitly captured inherited values are written to disk, so keep secrets in inherited variables outside these declarations.

## Source hash

Every run records one hash over the project-relative path and content of all files Git would track in the project directory:

- Tracked files and untracked files that are not ignored by `.gitignore`.
- The run collection and `.git` are excluded, so records never feed back into their own identity.
- Paths are relative to the project root. Two identical trees at different absolute locations hash the same.
- Files larger than 10 MiB are skipped and reported as a warning. They do not stop the run and are not recorded in the hash.
- Symbolic links are skipped and reported as a warning. Neither the link nor its target is hashed.
- Submodule directories are skipped and reported as a warning. Their contents are not hashed.
- The experiment file is excluded. Its parsed content is part of the configuration identity, so a formatting-only edit does not look like a source change.

The hash is computed before launch and checked again after the child exits. `record.json` stores the hash, the relative paths that entered it (`source_files`), and every skipped path with its reason (`source_skipped`). It stores no contents, archive, or patch.

## Experiment identity

One configuration file owns one experiment output. The file's project-relative location is part of the configuration identity, so two different configuration files are two different experiments even when their content is identical. Duplicate checks compare only records that belong to the same configuration file.

An experiment's effective configuration also includes business and slot parameters, command or launcher selection, normalized locations, input identities, the source, and captured environment values. Configuration identity omits the run collection path, the metrics path, and process timing.

Within one configuration file:

| Change since the existing record | Result |
| --- | --- |
| nothing changed | refused as duplicate; `--force` reruns |
| source changed | refused; if the change is a bug fix, `--overwrite RUN_ID` replaces the wrong result, otherwise `--force` starts a new run |
| configuration changed | refused; create a new configuration file instead of editing this one, or use `--force` deliberately |
| both changed | refused; create a new configuration file, or use `--force`; `--overwrite` requires an unchanged configuration |
