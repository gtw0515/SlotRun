import pytest

from slotrun.launch import resolve_launch


def test_launcher_uses_frozen_context_and_does_not_import_algorithm(tmp_path):
    slots = tmp_path / "slots"
    (slots / "launcher").mkdir(parents=True)
    (slots / "algorithm").mkdir()
    (slots / "algorithm" / "bad.py").write_text("raise AssertionError('algorithm imported')")
    launcher = slots / "launcher" / "local.py"
    launcher.write_text("""
def entry(context, **kwargs):
    assert context["dry_run"] and context["source"] is None
    try:
        context["params"]["x"] = 2
    except TypeError:
        pass
    else:
        raise AssertionError("mutable params")
    return {"argv": ["python", kwargs["file"]], "env": {"DELETE_ME": None}}
""")
    config = {"slots_dir": slots, "command": None, "invocation_cwd": tmp_path,
              "slots": {"launcher": {"variant": "local", "params": {"file": "file.py"}},
                        "algorithm": {"variant": "bad", "params": {}}}}
    context = {"dry_run": True, "source": None, "params": {"x": 1}}
    assert resolve_launch(config, context) == {
        "argv": ["python", "file.py"], "env": {"DELETE_ME": None}, "cwd": str(tmp_path)
    }
    launcher.rename(launcher.with_name("reserved.py"))
    (launcher.with_name("reserved.py")).write_text(
        'def entry(context, **kwargs): return {"argv": ["x"], "env": {"SLOTRUN_CONFIG": None}}'
    )
    config["slots"]["launcher"]["variant"] = "reserved"
    with pytest.raises(ValueError, match="reserved"):
        resolve_launch(config, context)

