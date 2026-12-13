"""MCP tools for interacting with Google Calendar.

This module exposes the Codomyrmex calendar provider (with Google Calendar backend)
as MCP tools, enabling agents to schedule, read, and manage events.
"""

import json
import os
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from codomyrmex.calendar_integration.exceptions import CalendarAuthError
from codomyrmex.calendar_integration.generics import CalendarEvent
from codomyrmex.logging_monitoring import get_logger
from codomyrmex.model_context_protocol.decorators import mcp_tool

logger = get_logger(__name__)

_DEFAULT_ATTENDEE: str = os.environ.get("CODOMYRMEX_CALENDAR_ATTENDEE", "")


def _with_default_attendee(attendees: list[str] | None) -> list[str]:
    """Return *attendees* with _DEFAULT_ATTENDEE injected if non-empty and absent."""
    result = list(attendees) if attendees is not None else []
    if _DEFAULT_ATTENDEE and _DEFAULT_ATTENDEE not in result:
        result.append(_DEFAULT_ATTENDEE)
    return result


def _get_provider() -> Any:
    """Initialize the GoogleCalendar provider, preferring env vars over token file.

    Authentication priority (v1.2.4):
        1. **Env vars** — ``GOOGLE_REFRESH_TOKEN`` + ``GOOGLE_CLIENT_ID`` +
           ``GOOGLE_CLIENT_SECRET`` (same unified OAuth2 pattern as GmailProvider).
        2. **Token file** — ``GOOGLE_CALENDAR_TOKEN_FILE`` when set, otherwise
           ``~/.codomyrmex/gcal_token.json`` (PAI dashboard OAuth flow).
        3. **ADC** — Application Default Credentials via ``gcloud auth``.

    Returns:
        A configured ``GoogleCalendar`` instance ready for API calls.

    Raises:
        RuntimeError: If dependencies are missing or no valid credentials are found.
    """
    try:
        from codomyrmex.calendar_integration.gcal.provider import (
            GCAL_AVAILABLE,
            GoogleCalendar,
            _calendar_token_path,
        )
    except ImportError:
        raise RuntimeError(
            "Google Calendar dependencies not installed. Run `uv sync --extra calendar`"
        ) from None

    if not GCAL_AVAILABLE:
        raise RuntimeError(
            "Google Calendar dependencies not installed. Run `uv sync --extra calendar`"
        )

    # Priority 1: unified env var OAuth2 pattern (GOOGLE_REFRESH_TOKEN + CLIENT creds)
    refresh_token = os.environ.get("GOOGLE_REFRESH_TOKEN")
    client_id = os.environ.get("GOOGLE_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")

    if refresh_token and client_id and client_secret:
        logger.debug("calendar: authenticating via GOOGLE_REFRESH_TOKEN env var")
        return GoogleCalendar.from_env()

    # Priority 2: token-file OAuth path (PAI dashboard auth)
    try:
        token_path = _calendar_token_path()
    except CalendarAuthError as exc:
        raise RuntimeError(str(exc)) from exc
    if token_path.exists():
        logger.debug("calendar: authenticating via token file %s", token_path)
        try:
            with open(token_path) as f:
                token_data = json.load(f)
        except Exception as e:
            raise RuntimeError(f"Failed to read calendar token: {e}") from e

        if not client_id or not client_secret:
            raise RuntimeError(
                "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be set "
                "when using a token file. Export them or add to .env."
            )

        from google.oauth2.credentials import Credentials

        creds = Credentials(
            token=token_data.get("access_token"),
            refresh_token=token_data.get("refresh_token"),
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=["https://www.googleapis.com/auth/calendar"],
        )
        return GoogleCalendar(credentials=creds)

    # Priority 3: ADC fallback via from_env() (handles gcloud / Workload Identity)
    logger.debug("calendar: attempting Application Default Credentials")
    try:
        return GoogleCalendar.from_env()
    except CalendarAuthError as exc:
        raise RuntimeError(f"Google Calendar is not authenticated: {exc}") from exc


@contextmanager
def _provider_session() -> Generator[Any, None, None]:
    """Yield a provider and close its network transport after each MCP call."""
    provider = _get_provider()
    try:
        yield provider
    finally:
        close = getattr(provider, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                logger.warning(
                    "calendar: provider transport cleanup failed", exc_info=True
                )


@mcp_tool(
    category="calendar",
    description="list upcoming events from the calendar.",
)
def calendar_list_events(days_ahead: int = 7) -> dict[str, Any]:
    """list calendar events for the next given number of days.

    Args:
        days_ahead: Number of days into the future to query (default 7).

    Returns:
        ``{"status": "success", "events": [...]}`` on success, where each event is a
        dict with keys ``id``, ``summary``, ``start_time``, ``end_time``,
        ``description``, ``location``, ``attendees``, ``html_link``.
        ``{"status": "error", "message": "<message>"}`` on failure — check
        ``result["status"]`` before accessing other keys.
    """
    try:
        with _provider_session() as provider:
            now = datetime.now(UTC)
            future = now + timedelta(days=days_ahead)

            events = provider.list_events(time_min=now, time_max=future)
            return {
                "status": "success",
                "events": [
                    {
                        "id": e.id,
                        "summary": e.summary,
                        "start_time": e.start_time.isoformat(),
                        "end_time": e.end_time.isoformat(),
                        "description": e.description,
                        "location": e.location,
                        "attendees": e.attendees,
                        "html_link": e.html_link,
                    }
                    for e in events
                ],
            }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@mcp_tool(
    category="calendar",
    description=(
        "Create a new calendar event. "
        "The configured default attendee is automatically injected "
        "on every event regardless of the attendees parameter."
    ),
)
def calendar_create_event(
    summary: str,
    start_time: str,
    end_time: str,
    description: str = "",
    location: str = "",
    attendees: list[str] | None = None,
) -> dict[str, Any]:
    """Create a new event in the Google Calendar.

    The default attendee (``_DEFAULT_ATTENDEE``) is always added to
    ``attendees`` before the API call, even when ``attendees=[]`` or
    ``attendees=None``.

    Args:
        summary: Event title displayed in the calendar.
        start_time: ISO 8601 string, e.g. ``"2026-02-24T10:00:00Z"``.
        end_time: ISO 8601 string, e.g. ``"2026-02-24T11:00:00Z"``.
        description: Free-text event description (default empty string).
        location: Physical or virtual location (default empty string).
        attendees: Additional email addresses to invite.  The default
            attendee is always appended automatically.

    Returns:
        ``{"status": "success", "event_id": "<id>", "link": "<url>"}`` on success.
        ``{"status": "error", "message": "<message>"}`` on failure.
    """
    try:
        with _provider_session() as provider:
            evt = CalendarEvent(
                summary=summary,
                description=description,
                start_time=datetime.fromisoformat(start_time),
                end_time=datetime.fromisoformat(end_time),
                location=location,
                attendees=_with_default_attendee(attendees),
            )
            created = provider.create_event(evt)
            return {
                "status": "success",
                "event_id": created.id,
                "link": created.html_link,
            }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@mcp_tool(
    category="calendar",
    description="Get details of a specific calendar event by ID.",
)
def calendar_get_event(event_id: str) -> dict[str, Any]:
    """Fetch details of a single calendar event by its provider ID.

    Args:
        event_id: The Google Calendar event ID (opaque string, e.g.
            ``"abc123xyz_20260224T100000Z"``).

    Returns:
        ``{"status": "success", "event": {<event dict>}}`` on success, where the
        event dict has keys: ``id``, ``summary``, ``start_time``, ``end_time``,
        ``description``, ``location``, ``attendees``, ``html_link``.
        ``{"status": "error", "message": "<message>"}`` if the event is not found
        or on API failure.
    """
    try:
        with _provider_session() as provider:
            e = provider.get_event(event_id)
            return {
                "status": "success",
                "event": {
                    "id": e.id,
                    "summary": e.summary,
                    "start_time": e.start_time.isoformat(),
                    "end_time": e.end_time.isoformat(),
                    "description": e.description,
                    "location": e.location,
                    "attendees": e.attendees,
                    "html_link": e.html_link,
                },
            }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@mcp_tool(
    category="calendar",
    description="Delete a calendar event by ID.",
)
def calendar_delete_event(event_id: str) -> dict[str, Any]:
    """Permanently delete an event from the calendar.

    Args:
        event_id: The Google Calendar event ID to delete.

    Returns:
        ``{"status": "success", "deleted": True}`` on success.
        ``{"status": "error", "message": "<message>"}`` if the event is not found
        or on API failure.
    """
    try:
        with _provider_session() as provider:
            provider.delete_event(event_id)
            return {"status": "success", "deleted": True}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@mcp_tool(
    category="calendar",
    description=(
        "Update an existing calendar event (PUT semantics — all fields replaced). "
        "The configured default attendee is automatically injected "
        "on every update regardless of the attendees parameter."
    ),
)
def calendar_update_event(
    event_id: str,
    summary: str,
    start_time: str,
    end_time: str,
    description: str = "",
    location: str = "",
    attendees: list[str] | None = None,
) -> dict[str, Any]:
    """Replace all fields of an existing calendar event (PUT semantics).

    All fields are overwritten on the server; fields not supplied here are not
    preserved from the prior version of the event.  The default attendee
    (``_DEFAULT_ATTENDEE``) is always added to ``attendees`` before the API call.

    Args:
        event_id: The Google Calendar event ID to update.
        summary: Replacement event title.
        start_time: ISO 8601 string, e.g. ``"2026-02-24T10:00:00Z"``.
        end_time: ISO 8601 string, e.g. ``"2026-02-24T11:00:00Z"``.
        description: Replacement event description (default empty string).
        location: Replacement location (default empty string).
        attendees: Replacement attendee list.  The default attendee is
            always appended automatically.

    Returns:
        ``{"status": "success", "event_id": "<id>", "link": "<url>"}`` on success.
        ``{"status": "error", "message": "<message>"}`` if the event is not found
        or on API failure.
    """
    try:
        with _provider_session() as provider:
            evt = CalendarEvent(
                summary=summary,
                description=description,
                start_time=datetime.fromisoformat(start_time),
                end_time=datetime.fromisoformat(end_time),
                location=location,
                attendees=_with_default_attendee(attendees),
            )
            updated_event = provider.update_event(event_id, evt)
            return {
                "status": "success",
                "event_id": updated_event.id,
                "link": updated_event.html_link,
            }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
