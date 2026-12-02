"""
MCP Server Implementation

Complete MCP server with tool, resource, and prompt support.
Supports both stdio and HTTP (Streamable HTTP + REST) transports.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from codomyrmex.logging_monitoring.core.correlation import with_correlation
from codomyrmex.model_context_protocol.schemas.mcp_schemas import (
    MCPToolCall,
    MCPToolRegistry,
)

_TYPE_MAP = {str: "string", int: "integer", float: "number", bool: "boolean"}


@dataclass
class MCPServerConfig:
    """Configuration for MCP server.

    Attributes:
        name: Server identity.
        version: Server version string.
        transport: Transport type ("stdio" or "http").
        log_level: Logging level.
        default_tool_timeout: Default per-tool execution timeout (seconds, 0 = no limit).
        per_tool_timeouts: Per-tool timeout overrides ``{tool_name: seconds}``.
        rate_limit_rate: Global rate limit (requests/second).
        rate_limit_burst: Global rate limit burst ceiling.
        warm_up: Eagerly populate discovery cache at server start.
    """

    name: str = "codomyrmex-mcp-server"
    version: str = "1.0.0"
    transport: str = "stdio"  # "stdio" or "http"
    log_level: str = "INFO"
    default_tool_timeout: float = 60.0
    per_tool_timeouts: dict[str, float] | None = None
    rate_limit_rate: float = 50.0
    rate_limit_burst: int = 100
    warm_up: bool = True


def _validate_output_schema(tool_name: str, output: Any, schema: Any) -> list[str]:
    """Return output-schema violations without publishing invalid content."""
    if not isinstance(schema, dict):
        return [f"{tool_name}: outputSchema must be a JSON object"]
    try:
        import jsonschema
    except ImportError:
        return [f"{tool_name}: output-schema validation dependency is unavailable"]

    try:
        jsonschema.Draft7Validator.check_schema(schema)
    except jsonschema.exceptions.SchemaError as exc:
        return [
            f"{tool_name}: invalid outputSchema: {getattr(exc, 'message', str(exc))}"
        ]

    validator = jsonschema.Draft7Validator(schema)
    errors: list[str] = []
    for error in sorted(
        validator.iter_errors(output),
        key=lambda item: tuple(str(part) for part in item.path),
    ):
        path = ".".join(str(part) for part in error.absolute_path) or "<root>"
        errors.append(f"{path}: {error.message}")
    return errors


class MCPServer:
    """
    Full MCP server implementation.

    Supports:
    - Tool registration and execution
    - Resource management
    - Prompt templates
    - JSON-RPC over stdio or HTTP
    """

    def __init__(
        self,
        config: MCPServerConfig | None = None,
        call_tool_fn: Callable[..., Any] | None = None,
    ):
        self.config = config or MCPServerConfig()
        self._tool_registry: MCPToolRegistry = MCPToolRegistry()
        self._resources: dict[str, dict[str, Any]] = {}
        self._prompts: dict[str, dict[str, Any]] = {}
        self._initialized = False
        self._request_id = 0

        # Allow injection of a custom call_tool handler for testing.
        # When provided, _call_tool dispatches to the injected function
        # instead of the default registry-based execution path.
        if call_tool_fn is not None:
            self._call_tool = call_tool_fn  # type: ignore

        # Rate limiter
        from codomyrmex.model_context_protocol.reliability.rate_limiter import (
            RateLimiter,
            RateLimiterConfig,
        )

        self._rate_limiter = RateLimiter(
            RateLimiterConfig(
                rate=self.config.rate_limit_rate,
                burst=self.config.rate_limit_burst,
            )
        )

    # =========================================================================
    # Public count properties
    # =========================================================================

    @property
    def tool_count(self) -> int:
        """Number of registered tools."""
        return len(self._tool_registry.list_tools())

    @property
    def resource_count(self) -> int:
        """Number of registered resources."""
        return len(self._resources)

    @property
    def prompt_count(self) -> int:
        """Number of registered prompts."""
        return len(self._prompts)

    # =========================================================================
    # Tool Management
    # =========================================================================

    def tool(
        self,
        name: str | None = None,
        description: str | None = None,
        title: str | None = None,
        output_schema: dict[str, Any] | None = None,
        annotations: dict[str, Any] | None = None,
    ) -> Callable[..., Any]:
        """Decorator to register a tool.

        Args:
            name: Programmatic tool name (used in tool calls).
            description: Tool description for the model.
            title: Human-friendly display name (MCP 2025-06-18).
            output_schema: JSON Schema for structured output (MCP 2025-06-18).
            annotations: MCP behavior hints, independent of authorization.
        """

        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            """Decorator."""
            tool_name = name or func.__name__
            tool_desc = description or func.__doc__ or ""

            # Build schema from function
            import inspect
            from typing import get_type_hints

            sig = inspect.signature(func)
            hints = get_type_hints(func) if hasattr(func, "__annotations__") else {}

            properties = {}
            required = []

            for pname, param in sig.parameters.items():
                if pname in ("self", "cls"):
                    continue

                ptype = hints.get(pname, str)
                properties[pname] = {
                    "type": _TYPE_MAP.get(ptype, "string"),
                    "description": f"{pname} parameter",
                }
                if param.default == inspect.Parameter.empty:
                    required.append(pname)

            schema: dict[str, Any] = {
                "name": tool_name,
                "description": tool_desc,
                "inputSchema": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            }
            if annotations is not None:
                schema["annotations"] = annotations

            # MCP 2025-06-18: human-friendly display name
            if title:
                schema["title"] = title

            # MCP 2025-06-18: structured output schema
            if output_schema:
                schema["outputSchema"] = output_schema

            self._tool_registry.register(tool_name, schema, func)
            return func

        return decorator

    def register_tool(
        self,
        name: str,
        schema: dict[str, Any],
        handler: Callable[..., Any],
        title: str | None = None,
        output_schema: dict[str, Any] | None = None,
        annotations: dict[str, Any] | None = None,
    ) -> None:
        """Register a tool manually.

        Args:
            name: Programmatic tool name.
            schema: Tool schema dict with name, description, inputSchema.
            handler: Callable that implements the tool.
            title: Human-friendly display name (MCP 2025-06-18).
            output_schema: JSON Schema for structured output (MCP 2025-06-18).
            annotations: MCP behavior hints, independent of authorization.
        """
        if title:
            schema["title"] = title
        if output_schema:
            schema["outputSchema"] = output_schema
        if annotations is not None:
            schema = {**schema, "annotations": annotations}
        self._tool_registry.register(name, schema, handler)

    # =========================================================================
    # Resource Management
    # =========================================================================

    def register_resource(
        self,
        uri: str,
        name: str,
        description: str | None = None,
        mime_type: str = "text/plain",
        content_provider: Callable[[], str] | None = None,
    ) -> None:
        """Register a resource."""
        self._resources[uri] = {
            "uri": uri,
            "name": name,
            "description": description,
            "mimeType": mime_type,
            "provider": content_provider,
        }

    def register_file_resource(self, path: str) -> None:
        """Register a file as a resource."""
        p = Path(path)

        def read_file():
            return p.read_text()

        mime_types = {
            ".txt": "text/plain",
            ".json": "application/json",
            ".md": "text/markdown",
            ".py": "text/x-python",
        }

        self.register_resource(
            uri=f"file://{p.absolute()}",
            name=p.name,
            description=f"File: {p.name}",
            mime_type=mime_types.get(p.suffix, "text/plain"),
            content_provider=read_file,
        )

    # =========================================================================
    # Prompt Management
    # =========================================================================

    def register_prompt(
        self,
        name: str,
        description: str | None = None,
        arguments: list[dict[str, Any]] | None = None,
        template: str | None = None,
    ) -> None:
        """Register a prompt template."""
        self._prompts[name] = {
            "name": name,
            "description": description,
            "arguments": arguments or [],
            "template": template,
        }

    # =========================================================================
    # Request Handling
    # =========================================================================

    async def handle_request(
        self, message: Any, correlation_id: str | None = None
    ) -> dict[str, Any] | None:
        """Handle one JSON-RPC message with strict boundary validation."""
        if not isinstance(message, dict):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request"},
            }
        if message.get("jsonrpc") != "2.0":
            return {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "error": {"code": -32600, "message": "Invalid Request"},
            }
        request_id = message.get("id")
        if "id" in message and (
            isinstance(request_id, bool)
            or (
                request_id is not None and not isinstance(request_id, (str, int, float))
            )
        ):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request"},
            }
        method = message.get("method")
        if not isinstance(method, str) or not method.strip():
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32600, "message": "Invalid Request"},
            }
        if "params" in message and not isinstance(message["params"], dict):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32602, "message": "Invalid params"},
            }

        params = message.get("params", {})

        with with_correlation(correlation_id):
            # Notifications have no id
            if request_id is None:
                await self._handle_notification(method, params)
                return None

            try:
                result = await self._dispatch(method, params)
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": result,
                }
            except Exception as e:
                # CWE-209: Do not expose internal exception details to clients.
                # Log the full error server-side for debugging.
                import logging

                # request_id is client-supplied; neutralise CR/LF before logging.
                safe_request_id = (
                    str(request_id).replace("\r", "\\r").replace("\n", "\\n")
                )
                logging.getLogger(__name__).error(
                    "Internal error processing request %s: %s",
                    safe_request_id,
                    e,
                    exc_info=True,
                )
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32603,
                        "message": "Internal server error",
                    },
                }

    async def _handle_notification(self, method: str, params: dict[str, Any]) -> None:
        """Handle notifications."""
        if method == "notifications/initialized":
            self._initialized = True

    async def _dispatch(self, method: str, params: dict[str, Any]) -> Any:
        """Dispatch method call."""
        handlers = {
            "initialize": self._initialize,
            "tools/list": self._list_tools,
            "tools/call": self._call_tool,
            "resources/list": self._list_resources,
            "resources/read": self._read_resource,
            "prompts/list": self._list_prompts,
            "prompts/get": self._get_prompt,
        }

        handler = handlers.get(method)
        if not handler:
            raise ValueError(f"Unknown method: {method}")

        return await handler(params)  # type: ignore

    async def _initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        """Handle initialize."""
        capabilities: dict[str, Any] = {}
        if self._tool_registry.list_tools():
            capabilities["tools"] = {}
        if self._resources:
            capabilities["resources"] = {}
        if self._prompts:
            capabilities["prompts"] = {}

        return {
            "protocolVersion": "2025-06-18",
            "capabilities": capabilities,
            "serverInfo": {
                "name": self.config.name,
                "version": self.config.version,
            },
        }

    async def _list_tools(self, params: dict[str, Any]) -> dict[str, Any]:
        """list available tools."""
        tools = []
        for name in self._tool_registry.list_tools():
            tool = self._tool_registry.get(name)
            if tool:
                tools.append(tool["schema"])
        return {"tools": tools}

    async def _call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        """Execute a tool.

        Validates arguments against the tool's ``inputSchema`` before dispatch.
        Returns a structured ``MCPToolError`` on validation failure.

        MCP 2025-06-18: When a tool defines an outputSchema, the response
        includes a 'structuredContent' field with the typed return value
        alongside the standard 'content' array.
        """
        from codomyrmex.model_context_protocol.errors import (
            FieldError,
            MCPErrorCode,
            MCPToolError,
            execution_error,
            not_found_error,
            validation_error,
        )
        from codomyrmex.model_context_protocol.quality.validation import (
            validate_tool_arguments,
        )

        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        if not isinstance(tool_name, str) or not tool_name.strip():
            return validation_error(
                tool_name=str(tool_name),
                message="Tool name must be a non-empty string",
                field_errors=[
                    FieldError(field="name", constraint="must be a non-empty string")
                ],
            ).to_mcp_response()

        # ── Look up the tool ──────────────────────────────────────────
        tool_entry = self._tool_registry.get(tool_name) if tool_name else None
        if not tool_entry:
            return not_found_error(tool_name).to_mcp_response()

        if not isinstance(arguments, dict):
            return validation_error(
                tool_name=tool_name,
                message=(
                    f"Validation failed for tool {tool_name!r}: "
                    "arguments must be an object"
                ),
                field_errors=[
                    FieldError(
                        field="arguments",
                        constraint="must be an object",
                    )
                ],
            ).to_mcp_response()

        # ── Rate-limit check ──────────────────────────────────────────
        if not self._rate_limiter.allow(tool_name):
            return MCPToolError(
                code=MCPErrorCode.RATE_LIMITED,
                message=f"Rate limit exceeded for tool {tool_name!r}",
                tool_name=tool_name,
            ).to_mcp_response()

        # ── Validate arguments against inputSchema ────────────────────
        tool_schema = tool_entry.get("schema", {})
        vr = validate_tool_arguments(tool_name, arguments, tool_schema)

        if not vr.valid:
            field_errors = [
                FieldError(field=e.split(":")[0].strip(), constraint=e)
                for e in vr.errors
            ]
            return validation_error(
                tool_name=tool_name,
                message=f"Validation failed for tool {tool_name!r}: {'; '.join(vr.errors)}",
                field_errors=field_errors,
            ).to_mcp_response()

        # ── Compute per-tool timeout ──────────────────────────────────
        tool_timeout = self.config.default_tool_timeout
        if self.config.per_tool_timeouts and tool_name in self.config.per_tool_timeouts:
            tool_timeout = self.config.per_tool_timeouts[tool_name]

        # ── Execute with validated (and possibly coerced) arguments ───
        tool_call = MCPToolCall(
            tool_name=tool_name,
            arguments=vr.coerced_args,
        )

        try:
            if tool_timeout > 0:
                result = await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(
                        None, self._tool_registry.execute, tool_call
                    ),
                    timeout=tool_timeout,
                )
            else:
                result = self._tool_registry.execute(tool_call)
        except TimeoutError:
            return MCPToolError(
                code=MCPErrorCode.TIMEOUT,
                message=f"Tool {tool_name!r} timed out after {tool_timeout}s",
                tool_name=tool_name,
            ).to_mcp_response()
        except Exception as exc:
            return execution_error(tool_name, exc).to_mcp_response()

        if result.status == "success":
            if "outputSchema" in tool_schema:
                output_errors = _validate_output_schema(
                    tool_name, result.data, tool_schema["outputSchema"]
                )
                if output_errors:
                    return MCPToolError(
                        code=MCPErrorCode.VALIDATION_ERROR,
                        message=(
                            f"Tool {tool_name!r} returned invalid structured output: "
                            "; ".join(output_errors)
                        ),
                        tool_name=tool_name,
                        module="OutputSchema",
                    ).to_mcp_response()
            content = [{"type": "text", "text": json.dumps(result.data)}]
            response: dict[str, Any] = {"content": content}

            # MCP 2025-06-18: Include structuredContent when outputSchema exists
            if "outputSchema" in tool_schema:
                response["structuredContent"] = result.data

            return response
        # MCPToolResult error wrapping.
        err_msg = result.error.error_message if result.error else "Unknown error"
        err_type = result.error.error_type if result.error else "Unknown"
        error_code = (
            MCPErrorCode.ACCESS_DENIED
            if err_type in {"SecurityError", "AccessDeniedError", "TrustError"}
            else MCPErrorCode.EXECUTION_ERROR
        )
        # Only reviewed delegated-URL denials receive policy classification.
        # Never forward arbitrary tool error_details into the wire response.
        from codomyrmex.model_context_protocol.delegated_url_policy import (
            DELEGATED_URL_TOOLS,
        )

        error_module = err_type
        details = result.error.error_details if result.error else None
        if (
            tool_name in DELEGATED_URL_TOOLS
            and err_type == "ToolResultError"
            and isinstance(details, dict)
        ):
            policy_code = details.get("error_code")
            if isinstance(policy_code, str) and policy_code in {
                "DELEGATED_URL_DISABLED",
                "DELEGATED_URL_POLICY_INVALID",
            }:
                error_code = MCPErrorCode.ACCESS_DENIED
                error_module = policy_code
        elif (
            tool_name
            in {
                "codomyrmex.pipeline_run",
                "codomyrmex.pipeline_list",
                "codomyrmex.build_status",
            }
            and err_type == "ToolResultError"
            and isinstance(details, dict)
        ):
            policy_code = details.get("error_code")
            if isinstance(policy_code, str) and policy_code in {
                "PIPELINE_EXECUTION_DISABLED",
                "PIPELINE_REGISTRY_DISABLED",
                "PIPELINE_POLICY_INVALID",
                "PIPELINE_NOT_REGISTERED",
            }:
                error_code = MCPErrorCode.ACCESS_DENIED
                error_module = policy_code
        return MCPToolError(
            code=error_code,
            message=err_msg,
            tool_name=tool_name,
            module=error_module,
        ).to_mcp_response()

    async def _list_resources(self, params: dict[str, Any]) -> dict[str, Any]:
        """list available resources."""
        resources = []
        for r in self._resources.values():
            resources.append(
                {
                    "uri": r["uri"],
                    "name": r["name"],
                    "description": r.get("description"),
                    "mimeType": r.get("mimeType", "text/plain"),
                }
            )
        return {"resources": resources}

    async def _read_resource(self, params: dict[str, Any]) -> dict[str, Any]:
        """Read a resource."""
        uri = params.get("uri")

        if uri not in self._resources:
            raise ValueError(f"Resource not found: {uri}")

        resource = self._resources[uri]
        provider = resource.get("provider")

        content = provider() if provider else ""

        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": resource.get("mimeType", "text/plain"),
                    "text": content,
                }
            ]
        }

    async def _list_prompts(self, params: dict[str, Any]) -> dict[str, Any]:
        """list available prompts."""
        prompts = []
        for p in self._prompts.values():
            prompts.append(
                {
                    "name": p["name"],
                    "description": p.get("description"),
                    "arguments": p.get("arguments", []),
                }
            )
        return {"prompts": prompts}

    async def _get_prompt(self, params: dict[str, Any]) -> dict[str, Any]:
        """Get a prompt."""
        name = params.get("name")
        args = params.get("arguments", {})

        if name not in self._prompts:
            raise ValueError(f"Prompt not found: {name}")

        prompt = self._prompts[name]
        template = prompt.get("template", "")

        # Simple template substitution
        content = template
        for key, value in args.items():
            content = content.replace(f"{{{key}}}", str(value))

        return {
            "description": prompt.get("description"),
            "messages": [
                {"role": "user", "content": {"type": "text", "text": content}}
            ],
        }

    # =========================================================================
    # Server Running
    # =========================================================================

    async def run_stdio(self) -> None:
        """Run server over stdio transport."""
        import sys

        while True:
            try:
                line = await asyncio.get_event_loop().run_in_executor(
                    None, sys.stdin.readline
                )
                if not line:
                    break

                message = json.loads(line.strip())

                # stdio transport does not have HTTP headers, but we could parse top-level if we wanted
                response = await self.handle_request(message)

                if response:
                    output = json.dumps(response)
                    print(output, flush=True)

            except json.JSONDecodeError:
                # JSON-RPC parse failures are protocol errors, not silent
                # success. Stdio has no request ID to correlate, so use null.
                print(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": "Parse error"},
                        }
                    ),
                    flush=True,
                )
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Error: {e}", file=sys.stderr)

    def _create_http_app(
        self,
        *,
        allowed_origins: list[str] | None = None,
        auth_token: str | None = None,
    ) -> Any:
        """Build the HTTP application used by :meth:`run_http`.

        Authentication is intentionally opt-in for loopback-only use, but a
        token supplied here protects every HTTP endpoint, including health and
        tool-discovery routes.  Non-loopback binding is rejected by
        :meth:`run_http` unless a token is configured.
        """
        from fastapi import FastAPI, Request
        from fastapi.middleware.cors import CORSMiddleware
        from fastapi.responses import HTMLResponse, JSONResponse

        from .web_ui import get_web_ui_html

        app = FastAPI(
            title=self.config.name,
            version=self.config.version,
            docs_url=None,
            redoc_url=None,
        )

        origins = [origin.rstrip("/") for origin in (allowed_origins or [])]
        if any(not origin or origin == "*" for origin in origins):
            raise ValueError(
                "allowed_origins must contain explicit origins; wildcard CORS is unsafe"
            )
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=bool(origins),
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Correlation-ID"],
        )

        if auth_token:

            @app.middleware("http")
            async def require_auth(request: Request, call_next):
                # CORS preflight requests do not carry the bearer token. Let
                # CORSMiddleware answer them; actual data requests remain
                # authenticated below.
                if request.method == "OPTIONS":
                    return await call_next(request)
                authorization = request.headers.get("authorization", "")
                if authorization != f"Bearer {auth_token}":
                    return JSONResponse(
                        content={"detail": "Authentication required"},
                        status_code=401,
                        headers={"WWW-Authenticate": "Bearer"},
                    )
                return await call_next(request)

        server = self  # capture for closures

        # --- Web UI ---
        @app.get("/", response_class=HTMLResponse)
        async def web_ui():
            return get_web_ui_html()

        # --- Health check ---
        @app.get("/health")
        async def health():
            return {
                "status": "ok",
                "server_name": server.config.name,
                "server_version": server.config.version,
                "protocol_version": "2025-06-18",
                "transport": "http",
                "tool_count": len(server._tool_registry.list_tools()),
                "resource_count": len(server._resources),
                "prompt_count": len(server._prompts),
            }

        # --- MCP JSON-RPC endpoint (Streamable HTTP) ---
        @app.post("/mcp")
        async def mcp_endpoint(request: Request) -> JSONResponse:
            try:
                body = await request.json()
            except (json.JSONDecodeError, ValueError):
                return JSONResponse(
                    content={
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": "Parse error"},
                    },
                    status_code=400,
                )
            cid = request.headers.get("x-correlation-id") or request.headers.get(
                "X-Correlation-ID"
            )
            response = await server.handle_request(body, correlation_id=cid)

            headers = {}
            if cid:
                headers["X-Correlation-ID"] = cid

            if response is None:
                return JSONResponse(
                    content={"status": "accepted"}, status_code=202, headers=headers
                )
            return JSONResponse(content=response, headers=headers)

        # --- Convenience REST endpoints ---
        @app.get("/tools")
        async def list_tools():
            result = await server._list_tools({})
            return JSONResponse(content=result)

        @app.get("/tools/{tool_name}")
        async def get_tool(tool_name: str) -> JSONResponse:
            tool = server._tool_registry.get(tool_name)
            if not tool:
                return JSONResponse(
                    content={"error": f"Tool not found: {tool_name}"},
                    status_code=404,
                )
            return JSONResponse(content=tool["schema"])

        @app.post("/tools/{tool_name}/call")
        async def call_tool(tool_name: str, request: Request) -> JSONResponse:
            try:
                body = await request.json()
            except (json.JSONDecodeError, ValueError):
                return JSONResponse(
                    content={"error": "Malformed JSON request body"},
                    status_code=400,
                )
            if not isinstance(body, dict):
                return JSONResponse(
                    content={"error": "Tool arguments must be a JSON object"},
                    status_code=400,
                )

            cid = request.headers.get("x-correlation-id") or request.headers.get(
                "X-Correlation-ID"
            )
            result = await server._dispatch(
                "tools/call",
                {
                    "name": tool_name,
                    "arguments": body,
                },
            )

            headers = {}
            if cid:
                headers["X-Correlation-ID"] = cid
            return JSONResponse(content=result, headers=headers)

        @app.get("/resources")
        async def list_resources():
            result = await server._list_resources({})
            return JSONResponse(content=result)

        @app.get("/prompts")
        async def list_prompts():
            result = await server._list_prompts({})
            return JSONResponse(content=result)

        return app

    async def run_http(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        *,
        allowed_origins: list[str] | None = None,
        auth_token: str | None = None,
    ) -> None:
        """Run HTTP transport with safe network defaults.

        Args:
            host: Bind address. Non-loopback hosts require ``auth_token``.
            port: Port number.
            allowed_origins: Explicit browser origins allowed by CORS.
            auth_token: Bearer token required on every HTTP request when set.
        """
        normalized_host = host.strip("[]").lower()
        loopback_hosts = {"localhost", "127.0.0.1", "::1"}
        if normalized_host not in loopback_hosts and not auth_token:
            raise ValueError(
                "auth_token is required when binding MCP HTTP transport "
                f"to non-loopback host {host!r}"
            )

        import uvicorn

        app = self._create_http_app(
            allowed_origins=allowed_origins,
            auth_token=auth_token,
        )

        config = uvicorn.Config(
            app,
            host=host,
            port=port,
            log_level=self.config.log_level.lower(),
        )
        uv_server = uvicorn.Server(config)
        await uv_server.serve()

    def run(self) -> None:
        """Run the server."""
        asyncio.run(self.run_stdio())


__all__ = [
    "MCPServer",
    "MCPServerConfig",
]
