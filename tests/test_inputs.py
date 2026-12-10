import pytest

from conftest import config_for
from slotrun.identity import freeze_inputs, inspect_inputs


def test_input_freeze_and_changed_detection(project, tmp_path):
    path = project / "settings.json"
    path.write_bytes(b'{"x": 1}\n')
    config = config_for(project, "slotrun:\n  inputs: {configs: [settings.json]}\n")
    inputs = inspect_inputs(config)
    dest = tmp_path / "record"
    dest.mkdir()
    frozen = freeze_inputs(inputs, dest)
    assert frozen["configs"][0]["frozen_path"].startswith(".slotrun/inputs/")
    assert (dest / frozen["configs"][0]["frozen_path"]).read_bytes() == path.read_bytes()
    path.write_bytes(b'{"x": 2}\n')
    with pytest.raises(ValueError, match="changed"):
        freeze_inputs(inputs, dest)
