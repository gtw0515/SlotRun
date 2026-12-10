import pytest

from slotrun.config import frozen_config, load_config


def test_defaults_and_paths(tmp_path):
    path = tmp_path / "experiment.yaml"
    path.write_text("command: [python, main.py]\nparams: {a: [null, true, 0]}\n")
    result = load_config(path, cwd=tmp_path)
    assert result["project_root"] == tmp_path
    assert result["runs_dir"] == tmp_path / "runs"
    assert result["slots_dir"] == tmp_path / "src" / "slots"
    assert result["checkpoints_dir"] == tmp_path / "resource" / "checkpoints"
    assert result["env"] == {}
    assert result["process"]["grace_seconds"] == 10
    assert frozen_config(result)["params"] == {"a": [None, True, 0]}


def test_single_parent_default_inheritance_and_chain(tmp_path):
    exp_dir = tmp_path / "experiments"
    ablation = exp_dir / "ablation"
    ablation.mkdir(parents=True)
    base = exp_dir / "main.yaml"
    base.write_text(
        "command: [python, main.py]\n"
        "env:\n"
        "  CUDA_VISIBLE_DEVICES: '0'\n"
        "  MODE: base\n"
        "params:\n"
        "  lr: 0.001\n"
        "  epochs: 50\n"
        "  layers: [64, 128]\n"
    )
    mid = ablation / "mid.yaml"
    mid.write_text(
        "default: ../main.yaml\n"
        "params:\n"
        "  lr: 0.0005\n"
    )
    leaf = ablation / "leaf.yaml"
    leaf.write_text(
        "default: mid.yaml\n"
        "command: [torchrun, main.py]\n"
        "env:\n"
        "  MODE: leaf\n"
        "params:\n"
        "  layers: [256]\n"
    )
    result = load_config(leaf, cwd=tmp_path)
    assert result["command"] == ["torchrun", "main.py"]
    assert result["env"] == {"CUDA_VISIBLE_DEVICES": "0", "MODE": "leaf"}
    assert result["params"] == {"lr": 0.0005, "epochs": 50, "layers": [256]}
    assert [item["path"] for item in result["config_chain"]] == [base, mid, leaf]
    assert "default" not in result["resolved_data"]


def test_default_rejects_cycles_and_incomplete_parents(tmp_path):
    a = tmp_path / "a.yaml"
    b = tmp_path / "b.yaml"
    a.write_text("default: b.yaml\ncommand: [python, main.py]\n")
    b.write_text("default: a.yaml\ncommand: [python, main.py]\n")
    with pytest.raises(ValueError, match="Cyclic"):
        load_config(a, cwd=tmp_path)

    incomplete = tmp_path / "incomplete.yaml"
    incomplete.write_text("params: {lr: 0.001}\n")
    child = tmp_path / "child.yaml"
    child.write_text("default: incomplete.yaml\ncommand: [python, main.py]\n")
    with pytest.raises(ValueError, match="command"):
        load_config(child, cwd=tmp_path)


@pytest.mark.parametrize(("suffix", "body"), [
    (".yaml", "command: [x]\ncommand: [y]"),
    (".json", '{"command":["x"],"command":["y"]}'),
    (".yaml", "version: 1\ncommand: [x]"),
    (".yaml", "command: [x]\nparams: {foo: .nan}"),
    (".json", '{"command":["x"],"params":{"x":1e999}}'),
    (".yaml", "command: [x]\nparams: &loop {foo: *loop}"),
    (".yaml", "command: [x]\nparams: {? [a, b] : x}"),
    (".yaml", "command: [x]\nparams: {a: 2026-01-01}"),
    (".yaml", "command: [x]\nslotrun:\n  unknown: true"),
    (".yaml", "command: [x]\nruns_dir: runs"),
    (".yaml", "command: [x]\nunknown: true"),
    (".yaml", "command: [x]\ncapture_env: [FOO]"),
    (".yaml", "command: [x]\nsource: {path: data.bin}"),
    (".yaml", "command: [x]\nenv: {SLOTRUN_CONFIG: bad}"),
    (".yaml", "command: [x]\nenv: {BAD: 123}"),
    (".yaml", "slots: {launcher: {variant: local}}"),
    (".yaml", "{}"),
])
def test_reject_invalid_static_config(tmp_path, suffix, body):
    path = tmp_path / ("experiment" + suffix)
    path.write_text(body)
    with pytest.raises((ValueError, TypeError)):
        load_config(path, cwd=tmp_path)
