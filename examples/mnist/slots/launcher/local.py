import sys


def entry(context):
    return {"argv": [sys.executable, "train.py"], "env": {}}
