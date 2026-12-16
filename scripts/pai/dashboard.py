#!/usr/bin/env python3
"""Launch PAI Project Manager and Codomyrmex Admin; neither opens a tab by default."""

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from contextlib import ExitStack, contextmanager, suppress
from functools import partial
from pathlib import Path
from types import FrameType

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))

from codomyrmex.utils.cli_helpers import (
    print_error,
    print_info,
    print_warning,
    setup_logging,
)
from codomyrmex.website.launch import (
    DEFAULT_ADMIN_HOST,
    add_admin_arguments,
    bind_admin,
    is_port_in_use,
    parse_port,
    prepare_dashboard,
    serve_admin,
    wait_for_html,
    wait_for_http,
)

_PAI_PM_SERVER = _PROJECT_ROOT / "src/codomyrmex/agents/pai/pm/server.ts"
_ADMIN_LAUNCHERS = (
    Path(__file__).resolve(),
    _PROJECT_ROOT / "scripts/website/launch_dashboard.py",
)
_PAI_PM_PORT = 8888
_PM_READY_TIMEOUT = 15.0
_RESTART_TIMEOUT = 3.0


def _restart_refused(port: int, reason: str) -> RuntimeError:
    return RuntimeError(
        f"--restart could not clear port {port}: {reason}. "
        "Stop the dashboard from its original terminal (Ctrl+C), or choose "
        "another port with --port or --pm-port."
    )


def _listening_pids(lsof: str, port: int, timeout: float) -> set[int]:
    try:
        result = subprocess.run(
            [lsof, "-nP", "-t", "-a", f"-iTCP:{port}", "-sTCP:LISTEN"],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise _restart_refused(port, "listener inspection failed") from None
    pids = result.stdout.split()
    if (
        result.returncode not in (0, 1)
        or result.stderr.strip()
        or any(not pid.isdigit() for pid in pids)
    ):
        raise _restart_refused(port, "listener inspection failed")
    return {int(pid) for pid in pids}


def _dashboard_stop_signal(pid: int) -> signal.Signals | None:
    proc = Path("/proc") / str(pid)
    try:
        if proc.stat().st_uid != os.geteuid():
            return None
        args = (proc / "cmdline").read_bytes().split(b"\0", 3)
        index = 2 if args[1:2] == [b"--no-install"] else 1
        if len(args) <= index + 1 or not args[index]:
            return None
        entry = Path(os.fsdecode(args[index]))
        if not entry.is_absolute():
            entry = proc / "cwd" / entry
        entry = entry.resolve(strict=True)
        exe = proc / "exe"
        if entry in _ADMIN_LAUNCHERS and exe.samefile(sys.executable):
            # Let a combined launcher unwind its own PM subprocess, too.
            return signal.SIGINT
        if entry == _PAI_PM_SERVER and (bun := shutil.which("bun")):
            if exe.samefile(bun):
                return signal.SIGTERM
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def _restart_port(port: int) -> None:
    if not port:
        return
    lsof = shutil.which("lsof")
    if lsof is None:
        raise _restart_refused(port, "lsof is unavailable")
    pids = _listening_pids(lsof, port, timeout=_RESTART_TIMEOUT)
    if not pids:
        return
    if not (hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")):
        raise _restart_refused(port, "safe process handles are unavailable")
    try:
        proc_pid = os.readlink("/proc/self")
    except OSError:
        raise _restart_refused(port, "process identity is unavailable") from None
    if proc_pid != str(os.getpid()):
        raise _restart_refused(port, "process identities are not verifiable")
    with ExitStack() as handles:
        targets = []
        for pid in pids:
            if pid <= 1 or pid == os.getpid():
                raise _restart_refused(port, "a listener is not a verified dashboard")
            try:
                handle = os.pidfd_open(pid)
            except OSError:
                raise _restart_refused(
                    port, "a listener could not be verified"
                ) from None
            handles.callback(os.close, handle)
            stop = _dashboard_stop_signal(pid)
            if stop is None:
                raise _restart_refused(port, "a listener is not a verified dashboard")
            targets.append((handle, stop))

        if _listening_pids(lsof, port, timeout=_RESTART_TIMEOUT) != pids:
            raise _restart_refused(port, "the listeners changed during verification")
        # Signal through pinned handles so PID reuse cannot target another process.
        for handle, stop in targets:
            try:
                signal.pidfd_send_signal(handle, stop)
            except ProcessLookupError:
                continue
            except OSError:
                raise _restart_refused(
                    port, "a verified dashboard could not be stopped"
                ) from None

    deadline = time.monotonic() + _RESTART_TIMEOUT
    while (remaining := deadline - time.monotonic()) > 0:
        if not _listening_pids(lsof, port, timeout=remaining):
            return
        if (remaining := deadline - time.monotonic()) > 0:
            time.sleep(min(0.1, remaining))
    raise _restart_refused(port, "the port remains occupied")


def _pm_health_matches(body: bytes, port: int) -> bool:
    try:
        health = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    return (
        isinstance(health, dict)
        and health.get("status") == "ok"
        and health.get("port") == port
    )


def _wait_for_pm(
    url: str,
    port: int,
    *,
    timeout: float,
    is_running: Callable[[], bool] | None = None,
) -> bool:
    deadline = time.monotonic() + timeout
    if not wait_for_http(
        f"{url}/api/health",
        media_type="application/json",
        accepts=lambda body: _pm_health_matches(body, port),
        timeout=timeout,
        is_running=is_running,
    ):
        return False
    return wait_for_html(f"{url}/", timeout=deadline - time.monotonic()) and (
        is_running is None or is_running()
    )


@contextmanager
def _defer_cli_interrupts() -> Generator[None]:
    """Defer CLI interrupts during spawn without blocking signals in Bun."""
    if __name__ != "__main__":
        yield
        return

    interrupted = False

    def remember_interrupt(_signum: int, _frame: FrameType | None) -> None:
        nonlocal interrupted
        interrupted = True

    try:
        with ExitStack() as handlers:
            for signum in (signal.SIGTERM, signal.SIGINT):
                if signal.getsignal(signum) is signal.default_int_handler:
                    handlers.callback(signal.signal, signum, signal.default_int_handler)
                    signal.signal(signum, remember_interrupt)
            yield
    finally:
        if interrupted:
            raise KeyboardInterrupt


@contextmanager
def _run_pai_pm(port: int, *, restart: bool = False) -> Generator[None]:
    bun = shutil.which("bun")
    if bun is None:
        raise RuntimeError("Bun was not found; install Bun and retry.")
    if not _PAI_PM_SERVER.is_file():
        raise FileNotFoundError(
            f"PAI Project Manager server not found: {_PAI_PM_SERVER}"
        )
    if restart:
        _restart_port(port)

    # An existing service on this port must not be mistaken for the new child.
    with socket.socket() as probe:
        if os.name != "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((DEFAULT_ADMIN_HOST, port))
            probe.listen(1)
        except OSError as exc:
            if is_port_in_use(exc):
                raise OSError(
                    f"Port {port} is busy. Stop the existing dashboard yourself "
                    "or use --pm-port to choose another port."
                ) from exc
            raise

    url = f"http://{DEFAULT_ADMIN_HOST}:{port}"
    process = None
    try:
        # Release deferred signals only once cleanup owns the child.
        with _defer_cli_interrupts():
            # Hide Bun's unverified listening address, but leave stderr visible.
            process = subprocess.Popen(
                [bun, "--no-install", str(_PAI_PM_SERVER), f"--port={port}"],
                stdout=subprocess.DEVNULL,
            )
        if not _wait_for_pm(
            url,
            port,
            timeout=_PM_READY_TIMEOUT,
            is_running=lambda: process.poll() is None,
        ):
            if (status := process.poll()) is not None:
                raise RuntimeError(
                    f"Bun exited with status {status}; check its errors. "
                    "Install PM dependencies in src/codomyrmex/agents/pai/pm "
                    "with bun install --frozen-lockfile."
                )
            raise RuntimeError(
                f"Port {port} did not serve valid PM health and dashboard HTML "
                f"within {_PM_READY_TIMEOUT:g} seconds. Check Bun's errors and retry."
            )
        print(f"PAI Project Manager: {url}/", flush=True)
        yield
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Launch PAI Project Manager and Codomyrmex Admin"
    )
    add_admin_arguments(parser)
    parser.add_argument(
        "--pm-port",
        type=partial(parse_port, minimum=1),
        default=_PAI_PM_PORT,
        help=f"PAI Project Manager port (default: {_PAI_PM_PORT})",
    )
    parser.add_argument(
        "--restart",
        action="store_true",
        help="Restart only verified dashboards on the selected ports (Linux with pidfds)",
    )
    setup = parser.add_mutually_exclusive_group()
    setup.add_argument(
        "--setup-only",
        action="store_true",
        help="Generate Admin files without serving them",
    )
    setup.add_argument(
        "--no-setup", action="store_true", help="Reuse the existing generated dashboard"
    )
    parser.add_argument(
        "--no-pai-pm", action="store_true", help="Run only Codomyrmex Admin"
    )
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args()
    setup_logging(level="INFO")
    try:
        prepare_dashboard(_PROJECT_ROOT, generate=not args.no_setup)
        if args.setup_only:
            return 0
        if args.restart:
            _restart_port(args.port)

        with ExitStack() as services:
            if not args.no_pai_pm:
                try:
                    services.enter_context(
                        _run_pai_pm(
                            args.pm_port,
                            restart=args.restart and args.pm_port != args.port,
                        )
                    )
                except (OSError, RuntimeError) as exc:
                    print_warning(
                        f"PAI Project Manager unavailable: {exc} "
                        "Continuing with Admin only; use --no-pai-pm to skip PM."
                    )
            server = services.enter_context(
                bind_admin(_PROJECT_ROOT, args.host, args.port)
            )
            return serve_admin(server, open_browser=args.open)
    except KeyboardInterrupt:
        print_info("\nDashboard stopped.")
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print_error(f"Could not launch PAI dashboard: {exc}")
        return 1


if __name__ == "__main__":
    # A supervisor can stop just this process. Unwind the PM context as for Ctrl+C.
    if os.name == "posix" and signal.getsignal(signal.SIGTERM) == signal.SIG_DFL:
        signal.signal(signal.SIGTERM, signal.default_int_handler)
    sys.exit(main())
