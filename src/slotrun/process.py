"""Run a Linux process group with a bounded shutdown and raw byte logging."""
import os
import io
import selectors
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager, nullcontext
from functools import lru_cache
from pathlib import Path


@lru_cache
def _machine():
    machine = Path("/etc/machine-id")
    host = machine.read_text().strip() if machine.is_file() else socket.gethostname()
    return host, Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def _stat(pid):
    text = Path(f"/proc/{pid}/stat").read_bytes()
    fields = text[text.rfind(b")") + 2:].split()
    return fields[0], int(fields[2]), int(fields[3]), int(fields[19])


def process_identity(pid):
    _, pgid, session_id, start_ticks = _stat(pid)
    host, boot = _machine()
    return {"host_id": host, "boot_id": boot, "pid": pid,
            "start_ticks": start_ticks, "pgid": pgid, "session_id": session_id}


def probe_identity(identity):
    if not isinstance(identity, dict):
        return "unknown"
    host, boot = _machine()
    if not identity.get("host_id") or identity["host_id"] != host or not identity.get("boot_id"):
        return "unknown"
    if identity["boot_id"] != boot:
        return "dead"
    pid = identity.get("pid")
    start = identity.get("start_ticks")
    if type(pid) is not int or pid < 1 or type(start) is not int:
        return "unknown"
    try:
        state, _, _, ticks = _stat(pid)
    except (FileNotFoundError, ProcessLookupError):
        return "dead"
    except PermissionError:
        return "unknown"
    return "dead" if ticks != start or state in (b"Z", b"X") else "alive"


def group_members(child):
    if not isinstance(child, dict):
        return []
    host, boot = _machine()
    leader = child.get("pid")
    if (child.get("host_id") != host or child.get("boot_id") != boot
            or type(leader) is not int or leader < 1
            or child.get("pgid") != leader or child.get("session_id") != leader
            or type(child.get("start_ticks")) is not int):
        return []
    try:
        _, group, session, start_ticks = _stat(leader)
    except (FileNotFoundError, ProcessLookupError):
        pass
    else:
        if (group, session, start_ticks) != (leader, leader, child["start_ticks"]):
            return []
    live = []
    for item in Path("/proc").iterdir():
        if not item.name.isascii() or not item.name.isdecimal():
            continue
        pid = int(item.name)
        try:
            state, group, session, start = _stat(pid)
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if state not in (b"Z", b"X") and group == session == leader and start >= child["start_ticks"]:
            live.append({"host_id": host, "boot_id": boot, "pid": pid, "pgid": group,
                         "session_id": session, "start_ticks": start})
    return sorted(live, key=lambda item: item["pid"])


@contextmanager
def capture_signals():
    received = []
    handlers = {}

    def receive(number, _frame):
        if not received:
            received.append(number)

    try:
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            handlers[number] = signal.signal(number, receive)
        yield received
    finally:
        for number, handler in handlers.items():
            signal.signal(number, handler)


def _kill_group(pid, number):
    # The caller deliberately keeps the direct child unreaped while using its
    # PID as the group ID. An unreaped PID cannot be given to another process.
    try:
        _, group, session, _ = _stat(pid)
        if group == session == pid:
            os.killpg(pid, number)
    except (FileNotFoundError, ProcessLookupError):
        return


@contextmanager
def _output_fd(output):
    try:
        fd = output.fileno()
    except (AttributeError, io.UnsupportedOperation):
        yield None
        return
    blocking = os.get_blocking(fd)
    os.set_blocking(fd, False)
    try:
        yield fd
    finally:
        os.set_blocking(fd, blocking)


def run_process(launch, *, runtime_env, log_path, grace_seconds, on_start, output=None,
                interruptions=None):
    if output is None:
        output = sys.stdout.buffer
    env = dict(os.environ)
    for name, value in launch["env"].items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    env.update(runtime_env)
    signals = capture_signals() if interruptions is None else nullcontext(interruptions)
    with signals as received, log_path.open("xb+", buffering=0) as log, _output_fd(output) as fd:
        if received:
            return {"returncode": None, "signal": received[0], "interrupted": True,
                    "cleanup": "not_started", "error": None}
        proc = subprocess.Popen(launch["argv"], cwd=launch["cwd"], env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, start_new_session=True)
        result = None
        try:
            child = process_identity(proc.pid)
            on_start(child)
            result = _supervise(proc, child, log, output, fd, received, grace_seconds)
        finally:
            if result is None:
                _kill_group(proc.pid, signal.SIGKILL)
                proc.stdout.close()
                proc.wait(timeout=5)
        proc.stdout.close()
        result["returncode"] = proc.wait(timeout=5)
        if received:
            result.update(signal=received[0], interrupted=True)
        return result


def _supervise(proc, child, log, output, fd, received, grace):
    written_total = forwarded_total = 0
    drain_limit = None
    escalation = None
    cleanup = "none"
    error = None
    exit_seen = False
    forwarded = False
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if received and not forwarded:
                _kill_group(proc.pid, received[0])
                forwarded = True
                escalation = now + min(grace, sys.float_info.max)
                cleanup = "forwarded"
            if not exit_seen:
                status = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
                if status is not None:
                    exit_seen = True
                    if escalation is None and group_members(child):
                        _kill_group(proc.pid, signal.SIGTERM)
                        escalation = now + min(grace, sys.float_info.max)
                        cleanup = "terminated_descendants"
                    drain_limit = now + 1.0
            if escalation is not None:
                if exit_seen and not group_members(child):
                    escalation = None
                elif now >= escalation:
                    _kill_group(proc.pid, signal.SIGKILL)
                    escalation = None
                    cleanup = "killed_group"
                    drain_limit = now + 1.0
            if exit_seen and escalation is None:
                has_pending_output = fd is not None and written_total != forwarded_total and error is None
                if not selector.get_map() and not has_pending_output:
                    break
                if drain_limit is not None and now >= drain_limit:
                    if selector.get_map():
                        error = error or "A process outside the supervised group kept the log pipe open"
                    elif not received:
                        error = "Console output did not drain before the deadline"
                    break
            try:
                for key, _ in selector.select(timeout=.03):
                    data = os.read(key.fd, 65536)
                    if not data:
                        selector.unregister(key.fileobj)
                        continue
                    if error is not None:
                        continue
                    view = memoryview(data)
                    while view:
                        written = log.write(view)
                        if not written:
                            raise OSError("Could not write console log")
                        view = view[written:]
                    written_total += len(data)
                    if fd is None:
                        output.write(data)
                        output.flush()
                if fd is not None and error is None and written_total > forwarded_total:
                    pending = os.pread(log.fileno(), 65536, forwarded_total)
                    try:
                        forwarded_total += os.write(fd, pending)
                    except BlockingIOError:
                        pass
            except OSError as exc:
                error = f"{type(exc).__name__}: {exc}"
                _kill_group(proc.pid, signal.SIGKILL)
                cleanup = "killed_group"
                drain_limit = now + 1.0
        os.fsync(log.fileno())
    return {"returncode": None, "signal": received[0] if received else None,
            "interrupted": bool(received), "cleanup": cleanup, "error": error}

