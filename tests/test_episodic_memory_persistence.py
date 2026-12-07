"""Regression tests for persisted episodic memories.

The reported bug: after a process restart ``EpisodicMemory.episodes`` is empty,
so ``has_memory()`` returned False even though the row was still in SQLite.
``MemoryManager.remove_memory()`` uses ``has_memory()`` as its gate, therefore
persisted episodic memories could not be removed through ``MemoryTool``.
"""
from datetime import datetime

import pytest

from hello_agents.memory.base import MemoryConfig
from hello_agents.memory.manager import MemoryManager
from hello_agents.tools import MemoryTool


def make_manager(storage_path, user_id="user1"):
    return MemoryManager(
        config=MemoryConfig(storage_path=str(storage_path)),
        user_id=user_id,
        enable_working=False,
        enable_episodic=True,
        enable_semantic=False,
        enable_perceptual=False,
    )


def add_episodic(manager, content="用户今天完成了Agent记忆模块的配置"):
    return manager.add_memory(
        content=content,
        memory_type="episodic",
        importance=0.8,
        auto_classify=False,
    )


def test_has_memory_reads_sqlite_after_restart(tmp_path, vector_store):
    memory_id = add_episodic(make_manager(tmp_path))

    restarted = make_manager(tmp_path)
    episodic = restarted.memory_types["episodic"]

    assert len(episodic.episodes) == 0
    assert episodic.doc_store.get_memory(memory_id) is not None
    assert episodic.has_memory(memory_id) is True


def test_remove_after_restart_deletes_sqlite_and_vector(tmp_path, vector_store):
    memory_id = add_episodic(make_manager(tmp_path))

    restarted = make_manager(tmp_path)
    episodic = restarted.memory_types["episodic"]

    assert restarted.remove_memory(memory_id) is True
    assert episodic.doc_store.get_memory(memory_id) is None
    assert vector_store.deleted == [memory_id]


def test_remove_unknown_memory_id_returns_false(tmp_path, vector_store):
    manager = make_manager(tmp_path)

    assert manager.remove_memory("00000000-0000-0000-0000-000000000000") is False


def test_remove_one_of_two_identical_contents(tmp_path, vector_store):
    manager = make_manager(tmp_path)
    first_id = add_episodic(manager, "同一条内容")
    second_id = add_episodic(manager, "同一条内容")
    assert first_id != second_id

    restarted = make_manager(tmp_path)
    episodic = restarted.memory_types["episodic"]

    assert restarted.remove_memory(first_id) is True
    assert episodic.doc_store.get_memory(first_id) is None
    assert episodic.has_memory(second_id) is True
    assert episodic.doc_store.get_memory(second_id)["content"] == "同一条内容"
    assert vector_store.deleted == [first_id]


def test_has_memory_rejects_other_memory_types(tmp_path, vector_store):
    manager = make_manager(tmp_path)
    episodic = manager.memory_types["episodic"]
    episodic.doc_store.add_memory(
        memory_id="document-1",
        user_id="user1",
        content="not an episode",
        memory_type="document",
        timestamp=int(datetime.now().timestamp()),
        importance=0.5,
    )

    restarted = make_manager(tmp_path)
    restarted_episodic = restarted.memory_types["episodic"]

    assert restarted_episodic.has_memory("document-1") is False
    assert restarted.remove_memory("document-1") is False
    assert restarted_episodic.doc_store.get_memory("document-1") is not None


def test_memory_is_scoped_to_its_user(tmp_path, vector_store):
    user1_memory_id = add_episodic(make_manager(tmp_path, user_id="user1"))

    user2 = make_manager(tmp_path, user_id="user2")
    user2_episodic = user2.memory_types["episodic"]

    assert user2_episodic.has_memory(user1_memory_id) is False
    assert user2.remove_memory(user1_memory_id) is False
    assert user2_episodic.doc_store.get_memory(user1_memory_id) is not None


def test_memory_tool_can_remove_persisted_episodic_memory(tmp_path, vector_store):
    config = MemoryConfig(storage_path=str(tmp_path))
    first_tool = MemoryTool(
        user_id="user1", memory_config=config, memory_types=["episodic"]
    )
    first_tool.run(
        {
            "action": "add",
            "content": "用户今天完成了Agent记忆模块的配置",
            "memory_type": "episodic",
            "importance": 0.8,
        }
    )

    first_episodic = first_tool.memory_manager.memory_types["episodic"]
    rows = first_episodic.doc_store.search_memories(
        user_id="user1", memory_type="episodic", limit=100
    )
    memory_id = rows[0]["memory_id"]

    restarted_tool = MemoryTool(
        user_id="user1", memory_config=config, memory_types=["episodic"]
    )
    restarted_episodic = restarted_tool.memory_manager.memory_types["episodic"]

    result = restarted_tool.run({"action": "remove", "memory_id": memory_id})

    assert "记忆已删除" in result
    assert restarted_episodic.doc_store.get_memory(memory_id) is None
    assert vector_store.deleted == [memory_id]


def test_vector_delete_failure_is_logged(tmp_path, vector_store, caplog):
    memory_id = add_episodic(make_manager(tmp_path))
    vector_store.fail_delete = True

    restarted = make_manager(tmp_path)
    with caplog.at_level("WARNING", logger="hello_agents.memory.types.episodic"):
        assert restarted.remove_memory(memory_id) is True

    assert restarted.memory_types["episodic"].doc_store.get_memory(memory_id) is None
    assert any("删除向量失败" in record.message for record in caplog.records)
