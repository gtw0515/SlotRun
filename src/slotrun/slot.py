"""Load real Python entries from a directory-scoped module namespace."""
import copy
import hashlib
import importlib.machinery
import importlib.util
import os
import sys
from functools import lru_cache
from pathlib import Path
from threading import RLock

from .config import identifier, mapping, read_json


_import_lock = RLock()


@lru_cache
def _context(path):
    data = mapping(read_json(path, filesystem_strings=True), "SlotRun context")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Unsupported SlotRun context schema")
    return data


def _selection(category):
    identifier(category, "slot category")
    config = os.environ.get("SLOTRUN_CONFIG")
    if not config:
        raise ValueError("SLOTRUN_CONFIG must point to a static SlotRun config.json")
    context = _context(Path(config).absolute())
    slots = mapping(context.get("slots"), "slots")
    if category not in slots:
        raise ValueError(f"No slot selected for {category!r}")
    return Path(context["slots_dir"]), mapping(slots[category], "slot selection")


def slot_file(root, category, variant):
    identifier(category, "slot category")
    identifier(variant, "slot variant")
    root = root.resolve()
    path = root / category / (variant + ".py")
    if not path.resolve().is_relative_to(root):
        raise ValueError(f"Slot file escapes slots_dir: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Slot file does not exist: {path}")
    return path


def _namespace(name, path):
    if name in sys.modules:
        return
    spec = importlib.machinery.ModuleSpec(name, loader=None, is_package=True)
    spec.submodule_search_locations = [str(path)]
    sys.modules[name] = importlib.util.module_from_spec(spec)


def load_entry(slots_dir, category, variant):
    root = slots_dir.resolve()
    path = slot_file(root, category, variant)
    package = "_slotrun_" + hashlib.sha256(os.fsencode(root)).hexdigest()
    category_name = f"{package}.{category}"
    name = f"{category_name}.{variant}"
    with _import_lock:
        _namespace(package, root)
        _namespace(category_name, path.parent)
        module = sys.modules.get(name)
        if module is None:
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            try:
                exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
            except BaseException:
                del sys.modules[name]
                raise
    entry = getattr(module, "entry", None)
    if not callable(entry):
        raise ValueError(f"Slot requires a callable entry: {path}")
    return entry


def use_slot(category):
    """Return the callable entry selected for a category."""
    root, selection = _selection(category)
    return load_entry(root, category, selection.get("variant"))


def slot_params(category):
    """Return an independent copy of the parameters selected for a category."""
    _, selection = _selection(category)
    return copy.deepcopy(mapping(selection.get("params", {}), "slot params"))

