"""Resolve one static command."""


def resolve_launch(config):
    return {
        "argv": config["command"].copy(),
        "cwd": str(config["invocation_cwd"]),
        "env": dict(config["env"]),
    }
