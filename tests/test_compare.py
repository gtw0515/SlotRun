import csv
import io

import pytest

from slotrun.compare import collect_comparison, render_comparison
from slotrun.disk import write_json_atomic
from slotrun.store import collection_lock, create_preparing, update_record
from test_store import IDENTITY


def _run(root, params, *, metrics=None):
    with collection_lock(root):
        run = create_preparing({"runs_dir": root}, IDENTITY, None, {"pid": 1})
    write_json_atomic(run / "config_frozen.json",
                      {"schema_version": 1, "params": params,
                       "slots": {"algo": {"variant": "one", "params": {"a": 3}}}})
    if metrics is not None:
        write_json_atomic(run / "metrics.json", metrics)
    update_record(run, status="failed" if metrics is None else "completed")
    return run


def test_only_equal_present_parameters_are_hidden(tmp_path):
    a = _run(tmp_path, {"same": [1, 2], "a/b": None, "same\x1b": "x", "x": {"~": 1}},
             metrics={"score": -3, "extra": "  =1+1", "pipe": "a|b\nc"})
    b = _run(tmp_path, {"same": [1, 2], "x": {"~": 2}})
    files = {path: (path.read_bytes(), path.stat().st_mtime_ns)
             for path in tmp_path.rglob("*") if path.is_file()}
    data = collect_comparison([a, b])
    terminal = render_comparison(data, "terminal")
    markdown = render_comparison(data, "markdown")
    values = list(csv.reader(io.StringIO(render_comparison(data, "csv"))))
    assert "params/same " not in terminal
    assert "params/a~1b" in terminal and "null" in terminal and "<missing>" in terminal
    assert "params/x/~0" in terminal and "failed" in terminal and "slots/algo/variant" in terminal
    assert "\x1b" not in terminal
    assert r"a\|b" in markdown and "<br>" in markdown
    assert ["metrics/score", "-3", ""] in values
    assert ["metrics/extra", "'  =1+1", ""] in values
    assert files == {path: (path.read_bytes(), path.stat().st_mtime_ns)
                     for path in tmp_path.rglob("*") if path.is_file()}


def test_corrupt_metrics_is_not_missing(tmp_path):
    run = _run(tmp_path, {})
    (run / "metrics.json").write_text("{invalid")
    with pytest.raises(ValueError, match="metrics"):
        collect_comparison([run])

