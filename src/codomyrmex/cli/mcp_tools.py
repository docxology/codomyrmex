"""MCP tools for the cli module.

Exposes CLI command listing and execution capabilities as MCP tools.
"""

from __future__ import annotations

from typing import Any

from codomyrmex.model_context_protocol.decorators import mcp_tool

_DASHBOARD_COMMAND = "dashboard"


@mcp_tool(category="cli")
def cli_list_commands() -> dict[str, Any]:
    """List CLI commands available through cli_run_command.

    Introspects the Cli class to return command names and descriptions.
    The foreground dashboard is available only from a terminal.

    Returns:
        Dictionary with the list of available commands.
    """
    try:
        from codomyrmex.cli.core import Cli

        commands: list[dict[str, str]] = []
        for attr_name in sorted(dir(Cli)):
            if attr_name.startswith("_") or attr_name == _DASHBOARD_COMMAND:
                continue
            attr = getattr(Cli, attr_name, None)
            if callable(attr):
                doc = (attr.__doc__ or "").strip().split("\n")[0]
                commands.append({"name": attr_name, "description": doc})

        return {
            "status": "success",
            "command_count": len(commands),
            "commands": commands,
        }
    except NotImplementedError as exc:
        return {"status": "error", "message": f"not yet implemented: {exc}"}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@mcp_tool(category="cli")
def cli_run_command(
    command: str,
    args: str = "",
) -> dict[str, Any]:
    """Execute a CLI command available through MCP by name.

    Instantiates the Cli class and invokes the named method with
    the provided arguments. Arguments are passed as keyword pairs
    parsed from a JSON string. Run the interactive dashboard from
    a terminal with `codomyrmex dashboard` instead.

    Args:
        command: Name of the CLI command to execute (e.g. 'check', 'modules').
        args: JSON string of keyword arguments to pass to the command.

    Returns:
        Dictionary with execution result or error information.
    """
    import json as _json

    try:
        if (
            isinstance(command, str)
            and command.strip().casefold() == _DASHBOARD_COMMAND
        ):
            return {
                "status": "error",
                "message": (
                    "The dashboard runs in the foreground and cannot be launched "
                    "through MCP. Run `codomyrmex dashboard` in a terminal instead."
                ),
            }

        from codomyrmex.cli.core import Cli

        cli_instance = Cli()
        method = getattr(cli_instance, command, None)
        if method is None:
            return {
                "status": "error",
                "message": f"Unknown CLI command: {command}",
            }

        kwargs: dict[str, Any] = {}
        if args:
            parsed = _json.loads(args)
            if isinstance(parsed, dict):
                kwargs = parsed
            else:
                return {
                    "status": "error",
                    "message": "args must be a JSON object (dict), not "
                    + type(parsed).__name__,
                }

        result = method(**kwargs)
        return {
            "status": "success",
            "command": command,
            "result": result,
        }
    except NotImplementedError as exc:
        return {"status": "error", "message": f"not yet implemented: {exc}"}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
