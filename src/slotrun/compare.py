"""Compare immutable run data without changing the collection."""
import csv
import html
import io
import json

from .config import canonical_bytes, mapping, read_json, relative_path
from .store import read_record, run_path, versioned_json


_MISSING = object()


def _pointer(key):
    return key.replace("~", "~0").replace("/", "~1")


def _flatten(value, path):
    result = {}
    if isinstance(value, dict) and value:
        for key, item in value.items():
            result.update(_flatten(item, f"{path}/{_pointer(key)}"))
    else:
        result[path] = value
    return result


def _collect(directory):
    path = run_path(directory.parent, directory.name)
    record = read_record(path)
    fixed = {"run_id": record["run_id"], "status": record["status"],
             "source_sha256": record["identity"]["source_sha256"]}
    config_file = path / "config_frozen.json"
    if config_file.exists() or config_file.is_symlink() or record["status"] == "completed":
        config = versioned_json(config_file)
    else:
        config = {}
    params = mapping(config.get("params", {}), "frozen params")
    variable = _flatten(params, "params") if params else {}
    for category, data in mapping(config.get("slots", {}), "frozen slots").items():
        selection = mapping(data, "frozen slot selection")
        name = f"slots/{_pointer(category)}"
        fixed[f"{name}/variant"] = selection["variant"]
        if selection.get("params"):
            variable.update(_flatten(mapping(selection["params"], "frozen slot params"), f"{name}/params"))
    metric_path = path / relative_path(record.get("metrics", "metrics.json"), "metrics")
    if not metric_path.resolve().is_relative_to(path) or metric_path.is_symlink():
        raise ValueError(f"Unsafe metrics path: {metric_path}")
    if metric_path.exists():
        try:
            metrics = mapping(read_json(metric_path), "metrics")
        except (ValueError, OSError) as exc:
            raise ValueError(f"Invalid metrics file {metric_path}: {exc}") from exc
        if metrics:
            fixed.update(_flatten(metrics, "metrics"))
    return fixed, variable


def collect_comparison(run_dirs):
    if not run_dirs:
        raise ValueError("Specify at least one run directory")
    records = [_collect(directory) for directory in run_dirs]
    fixed_keys = set().union(*(record[0].keys() for record in records))
    variable_keys = set().union(*(record[1].keys() for record in records))
    first = ["run_id", "status", "source_sha256"]
    rows = []
    for key in first + sorted(fixed_keys - set(first)):
        rows.append((key, [fixed.get(key, _MISSING) for fixed, _ in records]))
    for key in sorted(variable_keys):
        values = [variable.get(key, _MISSING) for _, variable in records]
        if (len(values) > 1 and all(value is not _MISSING for value in values)
                and len({canonical_bytes(value) for value in values}) == 1):
            continue
        rows.append((key, values))
    return {"columns": ["Field", *(fixed["run_id"] for fixed, _ in records)], "rows": rows}


def _value(value, missing):
    if value is _MISSING:
        return missing
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _escape_terminal(value):
    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in value)


def _markdown(value):
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return "<br>".join(html.escape(_escape_terminal(line), quote=False)
                       .replace("\\", "\\\\").replace("|", "\\|") for line in value.split("\n"))


def _csv(value):
    display = _value(value, "")
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n"))
                                   or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + display
    return display


def render_comparison(table, format):
    columns = table["columns"]
    rows = table["rows"]
    if format == "csv":
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(map(_csv, columns))
        for name, values in rows:
            writer.writerow([_csv(name), *map(_csv, values)])
        return stream.getvalue()
    entries = [columns, *([name, *(_value(value, "<missing>") for value in values)]
                         for name, values in rows)]
    if format == "markdown":
        entries.insert(1, ["---"] * len(columns))
        return "".join("| " + " | ".join(map(_markdown, row)) + " |\n" for row in entries)
    if format == "terminal":
        entries = [list(map(_escape_terminal, row)) for row in entries]
        sizes = [max(map(len, column)) for column in zip(*entries)]
        return "".join("  ".join(cell.ljust(size) for cell, size in zip(row, sizes)).rstrip() + "\n"
                       for row in entries)
    raise ValueError(f"Unknown comparison format: {format}")

