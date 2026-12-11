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


def test_default_rejects_cycles_and_allows_incomplete_parents(tmp_path):
    a = tmp_path / "a.yaml"
    b = tmp_path / "b.yaml"
    a.write_text("default: b.yaml\ncommand: [python, main.py]\n")
    b.write_text("default: a.yaml\ncommand: [python, main.py]\n")
    with pytest.raises(ValueError, match="Cyclic"):
        load_config(a, cwd=tmp_path)

    incomplete = tmp_path / "incomplete.yaml"
    incomplete.write_text(
        "env:\n"
        "  CUDA_VISIBLE_DEVICES: '0'\n"
        "params:\n"
        "  lr: 0.001\n"
        "  training:\n"
        "    bf16: true\n"
    )
    with pytest.raises(ValueError, match="command"):
        load_config(incomplete, cwd=tmp_path)

    child = tmp_path / "child.yaml"
    child.write_text("default: incomplete.yaml\ncommand: [python, main.py]\nparams: {frames: 32}\n")
    result = load_config(child, cwd=tmp_path)
    assert result["command"] == ["python", "main.py"]
    assert result["env"] == {"CUDA_VISIBLE_DEVICES": "0"}
    assert result["params"] == {"lr": 0.001, "frames": 32, "training": {"bf16": True}}
    assert [item["path"] for item in result["config_chain"]] == [incomplete, child]

    still_incomplete = tmp_path / "still_incomplete.yaml"
    still_incomplete.write_text("default: incomplete.yaml\nparams: {frames: 16}\n")
    with pytest.raises(ValueError, match="command"):
        load_config(still_incomplete, cwd=tmp_path)


def test_multiple_defaults_earlier_overrides_later(tmp_path):
    shared = tmp_path / "shared.yaml"
    shared.write_text(
        "env:\n"
        "  SHARED: '1'\n"
        "  ORDER: shared\n"
        "params:\n"
        "  a: 0\n"
        "  shared_only: true\n"
    )
    later = tmp_path / "later.yaml"
    later.write_text(
        "default: shared.yaml\n"
        "command: [python, later.py]\n"
        "env:\n"
        "  ORDER: later\n"
        "  LATER_ONLY: 'yes'\n"
        "slots:\n"
        "  model:\n"
        "    variant: mlp\n"
        "    params:\n"
        "      hidden: 128\n"
        "      dropout: 0.2\n"
        "params:\n"
        "  a: 1\n"
        "  b: 2\n"
    )
    earlier = tmp_path / "earlier.yaml"
    earlier.write_text(
        "default: shared.yaml\n"
        "env:\n"
        "  ORDER: earlier\n"
        "slots:\n"
        "  model:\n"
        "    variant: linear\n"
        "params:\n"
        "  a: 10\n"
        "  c: 3\n"
    )
    child = tmp_path / "child.yaml"
    child.write_text(
        "default:\n"
        "  - earlier.yaml\n"
        "  - later.yaml\n"
        "params:\n"
        "  d: 4\n"
    )

    result = load_config(child, cwd=tmp_path)
    assert result["command"] == ["python", "later.py"]
    assert result["env"] == {"SHARED": "1", "ORDER": "earlier", "LATER_ONLY": "yes"}
    assert result["slots"]["model"] == {"variant": "linear", "params": {}}
    assert result["params"] == {"a": 10, "b": 2, "c": 3, "d": 4, "shared_only": True}
    assert [item["path"] for item in result["config_chain"]] == [shared, later, earlier, child]

    empty_default = tmp_path / "empty_default.yaml"
    empty_default.write_text("default: []\ncommand: [python, main.py]\n")
    with pytest.raises(ValueError, match="empty"):
        load_config(empty_default, cwd=tmp_path)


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


def test_slot_variant_switch_clears_parent_params(tmp_path):
    base = tmp_path / "main.yaml"
    base.write_text(
        "command: [python, main.py]\n"
        "slots:\n"
        "  model:\n"
        "    variant: mlp\n"
        "    params:\n"
        "      hidden: 128\n"
        "      dropout: 0.2\n"
        "  optimizer:\n"
        "    variant: adam\n"
        "    params:\n"
        "      lr: 0.001\n"
    )

    no_params = tmp_path / "linear_no_params.yaml"
    no_params.write_text(
        "default: main.yaml\n"
        "slots:\n"
        "  model:\n"
        "    variant: linear\n"
    )
    res_no_params = load_config(no_params, cwd=tmp_path)
    assert res_no_params["slots"]["model"] == {"variant": "linear", "params": {}}
    assert res_no_params["resolved_data"]["slots"]["model"] == {"variant": "linear"}
    assert frozen_config(res_no_params)["slots"]["model"] == {"variant": "linear", "params": {}}
    assert res_no_params["slots"]["optimizer"] == {"variant": "adam", "params": {"lr": 0.001}}

    empty_params = tmp_path / "linear_empty_params.yaml"
    empty_params.write_text(
        "default: main.yaml\n"
        "slots:\n"
        "  model:\n"
        "    variant: linear\n"
        "    params: {}\n"
    )
    res_empty_params = load_config(empty_params, cwd=tmp_path)
    assert res_empty_params["slots"]["model"] == {"variant": "linear", "params": {}}
    assert res_empty_params["resolved_data"]["slots"]["model"] == {"variant": "linear", "params": {}}
    assert frozen_config(res_empty_params)["slots"]["model"] == {"variant": "linear", "params": {}}


def test_slot_same_or_omitted_variant_merges_params(tmp_path):
    base = tmp_path / "main.yaml"
    base.write_text(
        "command: [python, main.py]\n"
        "slots:\n"
        "  model:\n"
        "    variant: mlp\n"
        "    params:\n"
        "      hidden: 128\n"
        "      dropout: 0.2\n"
    )

    same_variant = tmp_path / "same_variant.yaml"
    same_variant.write_text(
        "default: main.yaml\n"
        "slots:\n"
        "  model:\n"
        "    variant: mlp\n"
        "    params:\n"
        "      hidden: 256\n"
    )
    res_same = load_config(same_variant, cwd=tmp_path)
    assert res_same["slots"]["model"] == {
        "variant": "mlp",
        "params": {"hidden": 256, "dropout": 0.2},
    }

    omitted_variant = tmp_path / "omitted_variant.yaml"
    omitted_variant.write_text(
        "default: main.yaml\n"
        "slots:\n"
        "  model:\n"
        "    params:\n"
        "      hidden: 512\n"
    )
    res_omitted = load_config(omitted_variant, cwd=tmp_path)
    assert res_omitted["slots"]["model"] == {
        "variant": "mlp",
        "params": {"hidden": 512, "dropout": 0.2},
    }


def test_slot_inheritance_multilevel_chain(tmp_path):
    base = tmp_path / "base.yaml"
    base.write_text(
        "command: [python, main.py]\n"
        "slots:\n"
        "  model:\n"
        "    variant: mlp\n"
        "    params:\n"
        "      hidden: 128\n"
        "      dropout: 0.2\n"
        "  optimizer:\n"
        "    variant: adam\n"
        "    params:\n"
        "      lr: 0.001\n"
        "      weight_decay: 0.0\n"
    )

    mid = tmp_path / "mid.yaml"
    mid.write_text(
        "default: base.yaml\n"
        "slots:\n"
        "  model:\n"
        "    variant: linear\n"
        "    params:\n"
        "      bias: false\n"
        "  optimizer:\n"
        "    params:\n"
        "      lr: 0.0005\n"
    )
    res_mid = load_config(mid, cwd=tmp_path)
    assert res_mid["slots"]["model"] == {"variant": "linear", "params": {"bias": False}}
    assert res_mid["slots"]["optimizer"] == {
        "variant": "adam",
        "params": {"lr": 0.0005, "weight_decay": 0.0},
    }

    leaf_same = tmp_path / "leaf_same.yaml"
    leaf_same.write_text(
        "default: mid.yaml\n"
        "slots:\n"
        "  model:\n"
        "    params:\n"
        "      bias: true\n"
    )
    res_leaf_same = load_config(leaf_same, cwd=tmp_path)
    assert res_leaf_same["slots"]["model"] == {"variant": "linear", "params": {"bias": True}}

    leaf_switch = tmp_path / "leaf_switch.yaml"
    leaf_switch.write_text(
        "default: mid.yaml\n"
        "slots:\n"
        "  model:\n"
        "    variant: cnn\n"
        "    params:\n"
        "      channels: 32\n"
    )
    res_leaf_switch = load_config(leaf_switch, cwd=tmp_path)
    assert res_leaf_switch["slots"]["model"] == {"variant": "cnn", "params": {"channels": 32}}
    assert res_leaf_switch["resolved_data"]["slots"]["model"] == {
        "variant": "cnn",
        "params": {"channels": 32},
    }
    assert frozen_config(res_leaf_switch)["slots"]["model"] == {
        "variant": "cnn",
        "params": {"channels": 32},
    }


@pytest.mark.parametrize(("slots_body", "match"), [
    ("slots: [bad]\n", "slots must be an object"),
    ("slots:\n  model: bad\n", "slot selection must be an object"),
    ("slots:\n  model:\n    variant: 123\n", "slot variant"),
])
def test_slot_inheritance_preserves_type_validation_errors(tmp_path, slots_body, match):
    base = tmp_path / "main.yaml"
    base.write_text(
        "command: [python, main.py]\n"
        "slots:\n"
        "  model:\n"
        "    variant: mlp\n"
        "    params:\n"
        "      hidden: 128\n"
    )
    child = tmp_path / "child.yaml"
    child.write_text(f"default: main.yaml\n{slots_body}")
    with pytest.raises(ValueError, match=match):
        load_config(child, cwd=tmp_path)
