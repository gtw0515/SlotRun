from conftest import config_for
from slotrun.identity import build_identity, inspect_inputs
from slotrun.source import hash_source


def identified(config, env=None):
    return build_identity(config, hash_source(config), inspect_inputs(config), None, env or {})


def test_identity_ignores_only_management_fields(project):
    first = identified(config_for(project, "params: {seed: 1, flag: true}\n"))
    second = identified(config_for(project, "metrics: custom.json\n"
                                   "params: {flag: true, seed: 1}\nruns_dir: another\n"))
    assert second["config_sha256"] == first["config_sha256"]
    assert second["source_sha256"] == first["source_sha256"]
    variant = config_for(project, "params: {seed: 2, flag: true}\ncapture_env: [MODE]\n")
    assert identified(variant)["config_sha256"] != first["config_sha256"]
    assert identified(variant, {"MODE": ""}) != identified(variant, {"MODE": None})


def test_source_changes_are_distinct_from_configuration(project):
    config = config_for(project)
    baseline = identified(config)
    (project / "main.py").write_text("updated\n")
    changed = identified(config)
    assert changed["config_sha256"] == baseline["config_sha256"]
    assert changed["source_sha256"] != baseline["source_sha256"]
