import os
import queue
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from codomyrmex.agents.core import AgentRequest, AgentResponse, BaseAgent
from codomyrmex.agents.core.exceptions import AgentError, AgentTimeoutError
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


def retry_on_failure(max_retries: int = 3, backoff_factor: float = 1.0):
    """
    Decorator for retrying failed operations with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts
        backoff_factor: Base delay multiplier (delay = factor * 2^attempt)
    """
    import functools
    import time as time_module

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except (AgentError, AgentTimeoutError) as e:
                    last_exception = e
                    if attempt < max_retries:
                        delay = backoff_factor * (2**attempt)
                        time_module.sleep(delay)
            if last_exception is not None:
                raise last_exception
            raise RuntimeError("Retry exhausted without capturing an exception")

        return wrapper

    return decorator


class CLIAgentBase(BaseAgent):
    """Base class for CLI-based agents with common subprocess execution patterns."""

    def __init__(
        self,
        name: str,
        command: str,
        capabilities: list,
        config: dict[str, Any] | None = None,
        timeout: int | None = None,
        working_dir: Path | None = None,
        env_vars: dict[str, str] | None = None,
    ):
        """
        Initialize CLI agent base.

        Args:
            name: Agent name
            command: CLI command name
            capabilities: list of capabilities
            config: Optional configuration override
            timeout: Command timeout in seconds
            working_dir: Working directory for commands
            env_vars: Environment variables to set
        """
        super().__init__(name, capabilities, config)
        self.command = command
        self.timeout = timeout or self.get_config_value("timeout", 30)
        self.working_dir = working_dir or self.get_config_value(
            "working_dir", Path.cwd()
        )
        self.env_vars = env_vars or {}
        self._command_available = None

    def setup(self) -> None:
        """
        Setup CLI Agent configuration.

        Prompts user for command path if check fails.
        """
        if not self.is_available():
            print(f"Configuring {self.name}...")
            print(f"Command '{self.command}' not found in PATH.")
            path = input(
                f"Enter absolute path to '{self.command}' executable (or leave empty to skip): "
            )
            if path:
                self.config[f"{self.name}_command"] = path.strip()
                self.command = path.strip()
                self.logger.info("User provided command path: %s", path)
            else:
                self.logger.warning("No command path provided during setup")

    def test_connection(self) -> bool:
        """
        Test CLI command availability.
        """
        available = self.is_available()
        if available:
            self.logger.info(
                "Connection test passed for %s (Command available)", self.name
            )
        else:
            self.logger.warning(
                "Connection test failed for %s: Command not found", self.name
            )
        return available

    def health_check(self) -> dict[str, Any]:
        """
        Perform comprehensive health check.

        Returns:
            dict with status, available, version, and response_time
        """
        start_time = time.time()
        available = self.is_available()
        response_time = time.time() - start_time

        version = None
        if available:
            try:
                result = subprocess.run(
                    [self.command, "--version"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                version = result.stdout.strip() or result.stderr.strip()
            except (ValueError, RuntimeError, AttributeError, OSError, TypeError) as e:
                logger.debug("Version check for %r failed: %s", self.command, e)

        status = "healthy" if available else "unavailable"

        return {
            "status": status,
            "available": available,
            "command": self.command,
            "version": version,
            "response_time_ms": round(response_time * 1000, 2),
            "agent": self.name,
        }

    def _check_command_available(
        self, command: str | None = None, check_args: list[str] | None = None
    ) -> bool:
        """
        Check if command is available.

        Args:
            command: Command to check (uses self.command if None)
            check_args: Arguments for availability check (default: ["--help"])

        Returns:
            True if command is available
        """
        if self._command_available is not None:
            return self._command_available

        cmd = command or self.command
        check_args = check_args or ["--help"]

        try:
            result = subprocess.run(
                [cmd, *check_args],
                capture_output=True,
                text=True,
                timeout=5,
            )
            available = (
                result.returncode == 0
                or any(arg in (result.stdout or "") for arg in check_args)
                or any(arg in (result.stderr or "") for arg in check_args)
            )
            self._command_available = available
            if not available:
                self.logger.warning(
                    "Command '%s' not found or not responding correctly",
                    cmd,
                    extra={"command": cmd, "exit_code": result.returncode},
                )
            return available
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            self._command_available = False
            self.logger.debug(
                "Command '%s' availability check failed: %s",
                cmd,
                e,
                extra={"command": cmd, "error": str(e)},
            )
            return False
        except Exception as e:
            self._command_available = False
            self.logger.warning(
                "Error checking command '%s' availability: %s",
                cmd,
                e,
                extra={"command": cmd, "error": str(e)},
            )
            return False

    def is_available(self) -> bool:
        """Return ``True`` if the CLI command is available on this machine."""
        return self._check_command_available()

    def _build_env(self) -> dict[str, str]:
        """
        Build environment variables for subprocess.

        Returns:
            Environment dictionary
        """
        env = os.environ.copy()
        env.update(self.env_vars)
        return env

    def _execute_command(
        self,
        args: list[str] | None = None,
        input_text: str | None = None,
        timeout: int | None = None,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """
        Execute CLI command and return result.

        Args:
            args: Command arguments
            input_text: Optional input text to send via stdin
            timeout: Command timeout (uses self.timeout if None)
            cwd: Working directory (uses self.working_dir if None)
            env: Environment variables (uses _build_env() if None)

        Returns:
            Command result dictionary with keys: output, exit_code, stdout, stderr, success

        Raises:
            AgentTimeoutError: If command times out
            AgentError: If command not found
        """
        cmd = [self.command]
        if args:
            cmd.extend(args)

        timeout = timeout or self.timeout
        cwd = cwd or self.working_dir
        env = env or self._build_env()

        self.logger.debug(
            "Executing command: %s",
            " ".join(cmd),
            extra={
                "command": " ".join(cmd),
                "timeout": timeout,
                "cwd": str(cwd),
                "has_input": input_text is not None,
            },
        )

        start_time = time.time()
        try:
            result = subprocess.run(
                cmd,
                input=input_text,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=cwd,
                env=env,
            )

            execution_time = time.time() - start_time
            output = result.stdout.strip()
            stderr_output = result.stderr.strip()

            # Determine success: exit code 0 OR meaningful output without errors
            success = result.returncode == 0 or (output and not stderr_output)

            self.logger.debug(
                "Command completed in %.2fs",
                execution_time,
                extra={
                    "command": " ".join(cmd),
                    "exit_code": result.returncode,
                    "success": success,
                    "execution_time": execution_time,
                    "output_length": len(output),
                },
            )

            return {
                "output": output,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "success": success,
                "execution_time": execution_time,
            }

        except subprocess.TimeoutExpired:
            execution_time = time.time() - start_time
            self.logger.error(
                "Command timed out after %ss",
                timeout,
                extra={
                    "command": " ".join(cmd),
                    "timeout": timeout,
                    "execution_time": execution_time,
                },
            )
            raise AgentTimeoutError(
                f"Command timed out after {timeout}s",
                timeout=timeout,
                command=" ".join(cmd),
            ) from None
        except FileNotFoundError:
            self.logger.error(
                "Command not found: %s",
                self.command,
                extra={"command": self.command},
            )
            raise AgentError(
                f"Command not found: {self.command}",
                command=self.command,
            ) from None
        except Exception as e:
            execution_time = time.time() - start_time
            self.logger.error(
                "Command execution failed: %s",
                e,
                exc_info=True,
                extra={
                    "command": " ".join(cmd),
                    "error": str(e),
                    "execution_time": execution_time,
                },
            )
            raise AgentError(
                f"Command execution failed: {e!s}", command=" ".join(cmd)
            ) from e

    def _stream_command(
        self,
        args: list[str] | None = None,
        input_text: str | None = None,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> Iterator[str]:
        """
        Stream CLI command output line by line.

        Args:
            args: Command arguments
            input_text: Optional input text to send via stdin
            cwd: Working directory (uses self.working_dir if None)
            env: Environment variables (uses _build_env() if None)

        Yields:
            Lines of output
        """
        cmd = [self.command]
        if args:
            cmd.extend(args)

        cwd = cwd or self.working_dir
        env = env or self._build_env()
        stream_timeout = 120.0 if self.timeout is None else float(self.timeout)

        self.logger.debug(
            "Streaming command: %s",
            " ".join(cmd),
            extra={
                "command": " ".join(cmd),
                "cwd": str(cwd),
                "has_input": input_text is not None,
                "timeout": stream_timeout,
            },
        )

        process: subprocess.Popen[str] | None = None
        reader: threading.Thread | None = None
        stopped = threading.Event()
        try:
            process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE if input_text else None,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=cwd,
                env=env,
                bufsize=1,  # Line buffered
            )

            # Send input if provided
            if input_text:
                process.stdin.write(input_text)
                process.stdin.close()

            # One reader owns stdout until EOF. A bounded queue preserves line
            # order and backpressure even if a read spans a long pause.
            if process.stdout is None:
                raise RuntimeError("CLI stdout unavailable")
            stdout = process.stdout
            lines: queue.Queue[str | Exception | None] = queue.Queue(maxsize=64)

            def enqueue(item: str | Exception | None) -> None:
                while not stopped.is_set():
                    try:
                        lines.put(item, timeout=0.1)
                        return
                    except queue.Full:
                        continue

            def read_lines() -> None:
                try:
                    with stdout:
                        for line in stdout:
                            if stopped.is_set():
                                return
                            enqueue(line)
                except Exception as exc:
                    enqueue(exc)
                finally:
                    enqueue(None)

            deadline = time.monotonic() + stream_timeout
            reader = threading.Thread(target=read_lines, daemon=True)
            reader.start()
            line_count = 0
            while True:
                remaining = deadline - time.monotonic()
                try:
                    if remaining <= 0:
                        raise queue.Empty
                    line = lines.get(timeout=remaining)
                except queue.Empty:
                    self.logger.warning(
                        "CLI stream exceeded timeout; terminating process",
                        extra={"command": " ".join(cmd), "timeout": stream_timeout},
                    )
                    process.kill()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        pass
                    yield "Error: CLI stream exceeded timeout"
                    return

                if isinstance(line, Exception):
                    raise line
                if line is None:
                    break
                line_count += 1
                yield line.rstrip()

            remaining = max(0.0, deadline - time.monotonic())
            wait_timeout = remaining if remaining > 0 else 1.0
            try:
                process.wait(timeout=wait_timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass
                yield "Error: CLI stream process did not exit after stdout closed"
                return

            if process.returncode != 0:
                stderr = process.stderr.read()
                if stderr:
                    self.logger.warning(
                        "Command returned non-zero exit code: %s",
                        process.returncode,
                        extra={
                            "command": " ".join(cmd),
                            "exit_code": process.returncode,
                            "stderr": stderr[:200],  # Truncate for logging
                        },
                    )
                    yield f"Error: {stderr}"

            self.logger.debug(
                "Stream completed with %s lines",
                line_count,
                extra={
                    "command": " ".join(cmd),
                    "exit_code": process.returncode,
                    "line_count": line_count,
                },
            )

        except Exception as e:
            self.logger.error(
                "Error streaming command output: %s",
                e,
                exc_info=True,
                extra={"command": " ".join(cmd), "error": str(e)},
            )
            yield f"Error: {e!s}"
        finally:
            stopped.set()
            if process is not None:
                if process.poll() is None:
                    process.kill()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self.logger.warning(
                            "CLI stream process did not exit during cleanup",
                            extra={"command": " ".join(cmd)},
                        )
                if reader is not None and reader.ident is not None:
                    reader.join(timeout=1.0)
                elif process.stdout is not None:
                    process.stdout.close()
                for stream in (process.stdin, process.stderr):
                    if stream is not None:
                        stream.close()

    def _build_response_from_result(
        self,
        result: dict[str, Any],
        request: AgentRequest,
        execution_time: float | None = None,
        additional_metadata: dict[str, Any] | None = None,
    ) -> AgentResponse:
        """
        Build AgentResponse from command result.

        Args:
            result: Command result dictionary
            request: Original agent request
            execution_time: Execution time (uses result if available)
            additional_metadata: Additional metadata to include

        Returns:
            AgentResponse
        """
        output = result.get("output", "")
        exit_code = result.get("exit_code", 0)
        stderr_output = result.get("stderr", "")
        success = result.get("success", exit_code == 0)
        exec_time = execution_time or result.get("execution_time", 0.0)

        error = None
        if not success and stderr_output:
            error = stderr_output
        elif not success and not output:
            error = f"Command failed with exit code {exit_code}"

        metadata = {
            "command": self.command,
            "exit_code": exit_code,
            "stdout": result.get("stdout", ""),
            "stderr": stderr_output,
            "success": success,
        }
        if additional_metadata:
            metadata.update(additional_metadata)

        return AgentResponse(
            content=output,
            error=error,
            metadata=metadata,
            execution_time=exec_time,
        )
