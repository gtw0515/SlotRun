import json
import os
from pathlib import Path

from slotrun import slot_params, use_slot

build = use_slot("prompt")
prompt = build("hello", **slot_params("prompt"))
print(prompt)
(Path(os.environ["SLOTRUN_RUN_DIR"]) / "metrics.json").write_text(
    json.dumps({"characters": len(prompt)}), encoding="utf-8"
)

