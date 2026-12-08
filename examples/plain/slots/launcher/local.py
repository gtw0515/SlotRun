import sys


def entry(context):
    return {"argv": [sys.executable, "train.py", "--output", context["run_dir"],
                     "--value", str(context["params"]["value"])], "env": {}}

