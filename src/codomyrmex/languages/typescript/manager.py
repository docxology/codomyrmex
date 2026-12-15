"""
TypeScript Language Manager.
"""

import logging
import os
import subprocess
import tempfile

from codomyrmex.languages.base import BaseLanguageManager

logger = logging.getLogger(__name__)

_TIMEOUT_FAST = 10  # seconds for version checks
_TIMEOUT_SLOW = 300  # seconds for script/build execution


class TypeScriptManager(BaseLanguageManager):
    """Manager for the TypeScript language toolchain."""

    def _runtime(self) -> tuple[str, ...]:
        """Only select local runtimes. Never install packages to execute a script."""
        if self._has_cmd("bun"):
            return ("bun", "run")
        if self._has_cmd("tsx"):
            return ("tsx",)
        if self._has_cmd(
            "node", "-e", "process.exit(process.features.typescript ? 0 : 1)"
        ):
            return ("node",)
        return ()

    def is_installed(self) -> bool:
        """Whether a locally installed runtime can execute TypeScript."""
        return bool(self._runtime())

    def install_instructions(self) -> str:
        """Return markdown instructions for installing TypeScript execution tools."""
        return (
            "### Installing TypeScript Runtime\n\n"
            "TypeScript needs a compiler or runtime. Codomyrmex recommends `bun` or `tsx`.\n\n"
            "**Installing Bun (Recommended):**\n"
            "```bash\n"
            "curl -fsSL https://bun.sh/install | bash\n"
            "```\n\n"
            "**Installing tsx (via npm):**\n"
            "Requires Node.js installed.\n"
            "```bash\n"
            "npm install -g tsx typescript\n"
            "```\n"
        )

    def setup_project(self, path: str) -> bool:
        """Initialize a new TypeScript project."""
        try:
            os.makedirs(path, exist_ok=True)

            if self._has_cmd("bun"):
                subprocess.run(
                    ["bun", "init", "-y"],
                    cwd=path,
                    check=True,
                    capture_output=True,
                    timeout=_TIMEOUT_SLOW,
                )
                return True

            if not self._has_cmd("tsc") or not self._has_cmd("npm"):
                return False
            subprocess.run(
                ["npm", "init", "-y"],
                cwd=path,
                check=True,
                capture_output=True,
                timeout=_TIMEOUT_SLOW,
            )
            subprocess.run(
                ["tsc", "--init"],
                cwd=path,
                check=True,
                capture_output=True,
                timeout=_TIMEOUT_SLOW,
            )
            return True
        except (OSError, subprocess.SubprocessError) as e:
            logger.warning("Failed to setup TS project: %s", e)
            return False

    def use_script(self, script_content: str, dir_path: str | None = None) -> str:
        """Write and execute a TypeScript script."""

        cmd = self._runtime()
        if not cmd:
            raise FileNotFoundError("Install Bun, tsx, or Node with TypeScript support")
        if dir_path is not None:
            os.makedirs(dir_path, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                suffix=".ts", mode="w", encoding="utf-8", dir=dir_path, delete=False
            ) as temp:
                temp_path = temp.name
                temp.write(script_content)
            result = subprocess.run(
                [*cmd, temp_path],
                cwd=dir_path,
                capture_output=True,
                text=True,
                timeout=_TIMEOUT_SLOW,
            )
            return result.stdout + result.stderr
        finally:
            if temp_path is not None:
                os.remove(temp_path)

    def _has_cmd(self, cmd: str, *args: str) -> bool:
        try:
            result = subprocess.run(
                [cmd, *(args or ("--version",))],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=_TIMEOUT_FAST,
            )
            return result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False
