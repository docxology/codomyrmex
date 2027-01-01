"""Memory objects isolate transient data and preserve explicitly shared stores."""

from codomyrmex.agentic_memory.core.memory import (
    AgentMemory,
    ConversationMemory,
    KnowledgeMemory,
)
from codomyrmex.agentic_memory.core.sqlite_store import SQLiteStore
from codomyrmex.agentic_memory.mcp_tools import memory_get, memory_put


def test_default_memory_has_no_disk_or_cross_instance_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agent = AgentMemory()
    agent.remember("local only")
    ConversationMemory().add_turn("user", "hello")
    KnowledgeMemory().add_fact("a separate fact")
    assert agent.memory_count == 1
    assert AgentMemory().memory_count == 0
    assert KnowledgeMemory().recall("separate", use_ollama=False) == []
    assert not (tmp_path / "memory.db").exists()


def test_explicit_sqlite_and_tool_calls_share_data(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = str(tmp_path / "chosen.db")
    fact = KnowledgeMemory(SQLiteStore(path)).add_fact("persist me")
    restored = AgentMemory(SQLiteStore(path)).store.get(fact.id)
    assert restored is not None
    assert restored.content == "persist me"

    saved = memory_put("across calls")
    retrieved = memory_get(saved["id"])
    assert retrieved is not None
    assert retrieved["content"] == "across calls"


def test_hermes_knowledge_round_trip_uses_the_local_store(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    session_path = tmp_path / "sessions.db"
    monkeypatch.setenv("CODOMYRMEX_HERMES_SESSION_DB", str(session_path))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "hermes"))
    # A relative URL cannot start an embedding request. Use local token ranking.
    monkeypatch.setenv("OLLAMA_BASE_URL", "")
    from codomyrmex.agents.hermes.mcp_tools_pkg.memory import (
        hermes_extract_ki,
        hermes_search_knowledge_items,
    )
    from codomyrmex.agents.hermes.session import HermesSession, SQLiteSessionStore

    session = HermesSession(name="Orchard")
    session.add_message("assistant", "Pear trees require pruning")
    with SQLiteSessionStore(session_path) as sessions:
        sessions.save(session)

    saved = hermes_extract_ki(session.session_id, tags=["gardening"])
    assert saved["status"] == "success"
    found = hermes_search_knowledge_items("pruning")
    assert found["status"] == "success"
    (item,) = found["results"]
    assert item["memory_id"] == saved["memory_id"]
    assert item["source_session_id"] == session.session_id
    assert item["tags"] == ["gardening"]
    assert "Pear trees" in item["snippet"]
