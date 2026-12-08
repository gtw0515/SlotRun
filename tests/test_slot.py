import json

import pytest

from slotrun import slot_params, use_slot


def test_real_entry_and_relative_import(tmp_path, monkeypatch):
    for index in (1, 2):
        root = tmp_path / str(index)
        category = root / "slots" / "prompt"
        category.mkdir(parents=True)
        (category / "helper.py").write_text(f"offset = {index}\n")
        variant = category / "plain.py"
        variant.write_text("from .helper import offset\ndef entry(*, value): return offset + value[0]\n")
        context = root / "config.json"
        context.write_text(json.dumps({"schema_version": 1, "slots_dir": str(root / "slots"),
                                       "slots": {"prompt": {"variant": "plain", "params": {"value": [10]}}}}))
        monkeypatch.setenv("SLOTRUN_CONFIG", str(context))
        entry = use_slot("prompt")
        assert entry.__code__.co_filename == str(variant)
        params = slot_params("prompt")
        params["value"][0] = 0
        context.write_text("{}")
        assert entry(**slot_params("prompt")) == index + 10
        with pytest.raises(TypeError):
            entry(wrong=True)
        with pytest.raises(ValueError, match="slot"):
            use_slot("absent")

