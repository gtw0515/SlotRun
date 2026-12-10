from slotrun.launch import resolve_launch


def test_resolve_launch_uses_command_and_env(tmp_path):
    config = {
        "command": ["python", "main.py"],
        "invocation_cwd": tmp_path,
        "env": {"CUDA_VISIBLE_DEVICES": "0"},
    }
    assert resolve_launch(config) == {
        "argv": ["python", "main.py"],
        "cwd": str(tmp_path),
        "env": {"CUDA_VISIBLE_DEVICES": "0"},
    }
