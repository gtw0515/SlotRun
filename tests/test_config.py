import pytest

from slotrun.config import frozen_config, load_config


def test_defaults_and_paths(tmp_path):
    path = tmp_path / "experiment.yaml"
    path.write_text("version: 1\ncommand: [python, main.py]\nparams: {a: [null, true, 0]}\n")
    result = load_config(path, cwd=tmp_path)
    assert result["project_root"] == tmp_path
    assert result["runs_dir"] == tmp_path / "runs"
    assert result["slots_dir"] == tmp_path / "slots"
    assert result["process"]["grace_seconds"] == 10
    assert frozen_config(result)["params"] == {"a": [None, True, 0]}


@pytest.mark.parametrize(("suffix", "body"), [
    (".yaml", "version: 1\nversion: 1\ncommand: [x]"),
    (".json", '{"version":1,"version":1,"command":["x"]}'),
    (".yaml", "version: true\ncommand: [x]"),
    (".yaml", "version: 1\ncommand: [x]\nparams: {foo: .nan}"),
    (".json", '{"version":1,"command":["x"],"params":{"x":1e999}}'),
    (".yaml", "version: 1\ncommand: [x]\nparams: &loop {foo: *loop}"),
    (".yaml", "version: 1\ncommand: [x]\nparams: {? [a, b] : x}"),
    (".yaml", "version: 1\ncommand: [x]\nparams: {a: 2026-01-01}"),
    (".yaml", "version: 1\ncommand: [x]\nunknown: true"),
    (".yaml", "version: 1\ncommand: [x]\ncapture_env: [true]"),
    (".yaml", "version: 1\ncommand: [x]\nsnapshot: {fingerprint: [main.py]}"),
    (".yaml", "version: 1\ncommand: [x]\nslots: {launcher: {variant: local}}"),
    (".yaml", "version: 1"),
])
def test_reject_invalid_static_config(tmp_path, suffix, body):
    path = tmp_path / ("experiment" + suffix)
    path.write_text(body)
    with pytest.raises((ValueError, TypeError)):
        load_config(path, cwd=tmp_path)
