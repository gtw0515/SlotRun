import pytest

from slotrun.config import frozen_config, load_config


def test_defaults_and_paths(tmp_path):
    path = tmp_path / "experiment.yaml"
    path.write_text("version: 1\ncommand: [python, main.py]\nparams: {a: [null, true, 0]}\n")
    result = load_config(path, cwd=tmp_path)
    assert result["project_root"] == tmp_path
    assert result["runs_dir"] == tmp_path / "runs"
    assert result["slots_dir"] == tmp_path / "src" / "slots"
    assert result["checkpoints_dir"] == tmp_path / "resource" / "model" / "runs" / "checkpoints"
    assert result["env"] == {}
    assert result["process"]["grace_seconds"] == 10
    assert frozen_config(result)["params"] == {"a": [None, True, 0]}


def test_single_parent_default_inheritance_and_chain(tmp_path):
    exp_dir = tmp_path / "experiments"
    ablation = exp_dir / "ablation"
    ablation.mkdir(parents=True)
    base = exp_dir / "main.yaml"
    base.write_text(
        "version: 1\n"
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
    a.write_text("version: 1\ndefault: b.yaml\ncommand: [python, main.py]\n")
    b.write_text("version: 1\ndefault: a.yaml\ncommand: [python, main.py]\n")
    with pytest.raises(ValueError, match="Cyclic"):
        load_config(a, cwd=tmp_path)

    incomplete = tmp_path / "incomplete.yaml"
    incomplete.write_text("version: 1\nparams: {lr: 0.001}\n")
    child = tmp_path / "child.yaml"
    child.write_text("version: 1\ndefault: incomplete.yaml\ncommand: [python, main.py]\n")
    with pytest.raises(ValueError, match="command"):
        load_config(child, cwd=tmp_path)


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
    (".yaml", "version: 1\ncommand: [x]\ncapture_env: [FOO]"),
    (".yaml", "version: 1\ncommand: [x]\nsource: {path: data.bin}"),
    (".yaml", "version: 1\ncommand: [x]\nenv: {SLOTRUN_CONFIG: bad}"),
    (".yaml", "version: 1\ncommand: [x]\nenv: {BAD: 123}"),
    (".yaml", "version: 1\nslots: {launcher: {variant: local}}"),
    (".yaml", "version: 1"),
])
def test_reject_invalid_static_config(tmp_path, suffix, body):
    path = tmp_path / ("experiment" + suffix)
    path.write_text(body)
    with pytest.raises((ValueError, TypeError)):
        load_config(path, cwd=tmp_path)
