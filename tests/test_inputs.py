import os

import pytest

from conftest import config_for
from slotrun.identity import freeze_inputs, inspect_inputs, resolve_source


def test_input_freeze_and_drift(project, tmp_path):
    path = project / "settings.json"
    path.write_bytes(b'{"x": 1}\n')
    config = config_for(project, "inputs: {configs: [settings.json]}\n")
    inputs = inspect_inputs(config)
    dest = tmp_path / "record"
    dest.mkdir()
    frozen = freeze_inputs(inputs, dest)
    assert (dest / frozen["configs"][0]["frozen_path"]).read_bytes() == path.read_bytes()
    path.write_bytes(b'{"x": 2}\n')
    with pytest.raises(ValueError, match="changed"):
        freeze_inputs(inputs, dest)


def test_asset_modes_and_source_symlinks(project, tmp_path):
    model = project / "asset.bin"
    model.write_bytes(b"before")
    config = config_for(project, "source: {path: asset.bin}\ninputs:\n  assets:\n"
                        "  - {path: asset.bin, fingerprint: metadata}\n"
                        "  - {path: asset.bin, fingerprint: sha256}\n")
    first = inspect_inputs(config)["assets"]
    info = model.stat()
    model.write_bytes(b"after!")
    os.utime(model, ns=(info.st_atime_ns, info.st_mtime_ns))
    second = inspect_inputs(config)["assets"]
    assert first[0] == second[0]
    assert first[1] != second[1]
    source = resolve_source(config)
    assert source["path"] == str(model)
    assert source["source_run_id"] is None
    directory = project / "dir"
    directory.mkdir()
    (directory / "link").symlink_to(tmp_path)
    config = config_for(project, "source: {path: dir}\n")
    with pytest.raises(ValueError, match="link"):
        resolve_source(config)

