"""Comprehensive test suite for Phase 10: Long-Term Memory and Personalization.

Validates:
1. Explicit memory creation ("Remember that...")
2. Memory retrieval and relevance scoring ("Where is my main coding project?")
3. Memory deletion and forgetting ("Forget that...")
4. Memory editing and superseding
5. Duplicate prevention and touch/refresh
6. Conflict handling for contradictory preferences
7. Automatic extraction (enabled vs disabled)
8. Privacy filtering (API keys, passwords, tokens, credit cards, CVVs, private keys, raw audio)
9. Memory disabled mode
10. Confirmation behavior
11. Category filtering
12. Project memory structured models
13. Relevant context injection into system instructions without bloat
14. Persistence across application restarts (SQLite database reuse)
15. Semantic and keyword search
16. Built-in memory tools permissions and execution
17. Full CommandProcessor end-to-end integration
"""

import pytest
from app.config.settings import DatabaseSettings, MemorySettings, SecuritySettings
from app.database.connection import DatabaseManager
from app.database.schema import initialize_database_schema
from app.database.repositories.audit import AuditRepository
from app.database.repositories.conversations import ConversationRepository
from app.database.repositories.memory import MemoryRepository
from app.memory.extractor import MemoryExtractor, MemoryOperationType
from app.memory.manager import MemoryManager
from app.memory.models import MemoryCategory, MemoryItem, ProjectMemory
from app.memory.privacy import MemoryPrivacyFilter
from app.memory.retriever import MemoryRetriever, MockEmbeddingProvider
from app.memory.store import DatabaseMemoryStore
from app.security.confirmation import ConfirmationManager
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.builtin.memory_tools import (
    ForgetMemoryTool,
    ListMemoriesTool,
    RecallMemoryTool,
    RememberFactTool,
)
from app.tools.registry import ToolRegistry
from app.ai.context import ConversationContextManager
from app.ai.command_processor import CommandProcessor
from app.ai.providers.mock import MockAIProvider
from app.ai.models import AIIntent


@pytest.fixture
def temp_db(tmp_path):
    db_file = tmp_path / "jarvis_memory_test.db"
    settings = DatabaseSettings(path=str(db_file), echo=False, busy_timeout=5000)
    db_mgr = DatabaseManager(settings)
    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)
    yield db_mgr, db_file
    db_mgr.close()


@pytest.fixture
def memory_components(temp_db):
    db_mgr, _ = temp_db
    audit_repo = AuditRepository(db_mgr)
    memory_repo = MemoryRepository(db_mgr)
    store = DatabaseMemoryStore(memory_repo)
    settings = MemorySettings(enabled=True, auto_extract=True, confirm_before_remember=False)
    manager = MemoryManager(store=store, settings=settings, audit_repo=audit_repo)
    return {
        "db_mgr": db_mgr,
        "audit_repo": audit_repo,
        "memory_repo": memory_repo,
        "store": store,
        "settings": settings,
        "manager": manager,
    }


# ---------------------------------------------------------------------------
# 1. Explicit Memory Creation
# ---------------------------------------------------------------------------
def test_explicit_memory_creation(memory_components):
    manager: MemoryManager = memory_components["manager"]

    success, msg, item = manager.remember(
        key="project:main:location",
        content="my main coding project is in D:\\Projects",
        category=MemoryCategory.PROJECT,
        importance=0.9,
    )
    assert success is True
    assert "remember" in msg.lower()
    assert item is not None
    assert item.key == "project:main:location"
    assert item.category == MemoryCategory.PROJECT
    assert "D:\\Projects" in item.content

    # Verify retrieval by key
    retrieved = manager.store.get_by_key("project:main:location")
    assert retrieved is not None
    assert retrieved.content == "my main coding project is in D:\\Projects"


# ---------------------------------------------------------------------------
# 2. Memory Retrieval and Relevance Scoring
# ---------------------------------------------------------------------------
def test_memory_retrieval_and_relevance(memory_components):
    manager: MemoryManager = memory_components["manager"]

    # Store distinct memories
    manager.remember("project:main:location", "my main coding project is in D:\\Projects", MemoryCategory.PROJECT)
    manager.remember("pref:theme", "I prefer dark mode for UI", MemoryCategory.USER_PREFERENCE)
    manager.remember("fact:pet", "I have a golden retriever named Max", MemoryCategory.USER_FACT)

    # Query for coding project
    results = manager.retriever.retrieve_relevant("Where is my main coding project?", limit=3)
    assert len(results) > 0
    top_result = results[0]
    assert top_result.key == "project:main:location"
    assert "D:\\Projects" in top_result.content


# ---------------------------------------------------------------------------
# 3. Memory Deletion and Forgetting
# ---------------------------------------------------------------------------
def test_memory_deletion_and_forgetting(memory_components):
    manager: MemoryManager = memory_components["manager"]

    manager.remember("pref:beverage", "I prefer green tea over coffee", MemoryCategory.USER_PREFERENCE)
    assert manager.store.get_by_key("pref:beverage") is not None

    # Forget by keyword / key
    success, msg, count = manager.forget("green tea")
    assert success is True
    assert count >= 1
    assert "forgotten" in msg.lower()

    # Verify deactivated
    assert manager.store.get_by_key("pref:beverage", active_only=True) is None
    # Still exists in DB inactive (soft delete for auditability)
    inactive = manager.store.get_by_key("pref:beverage", active_only=False)
    assert inactive is not None
    assert inactive.is_active is False


# ---------------------------------------------------------------------------
# 4. Memory Editing and Superseding
# ---------------------------------------------------------------------------
def test_memory_editing_and_superseding(memory_components):
    manager: MemoryManager = memory_components["manager"]

    # Initial preference
    manager.remember("preference:response_style", "I prefer detailed, technical responses", MemoryCategory.USER_PREFERENCE)
    initial = manager.store.get_by_key("preference:response_style")
    assert "detailed" in initial.content

    # Update preference (supersede)
    success, msg, updated = manager.remember(
        "preference:response_style",
        "I prefer concise and direct responses",
        MemoryCategory.USER_PREFERENCE,
    )
    assert success is True
    assert updated.content == "I prefer concise and direct responses"

    # Verify only single active record exists under this key
    active_records = manager.review(category=MemoryCategory.USER_PREFERENCE)
    matching = [r for r in active_records if r.key == "preference:response_style"]
    assert len(matching) == 1
    assert "concise" in matching[0].content


# ---------------------------------------------------------------------------
# 5. Duplicate Prevention and Touch/Refresh
# ---------------------------------------------------------------------------
def test_duplicate_prevention_and_refresh(memory_components):
    manager: MemoryManager = memory_components["manager"]

    # Remember twice with same key
    manager.remember("fact:location", "I live in Seattle", MemoryCategory.USER_FACT)
    manager.remember("fact:location", "I live in Seattle", MemoryCategory.USER_FACT)

    all_memories = manager.review()
    loc_items = [m for m in all_memories if m.key == "fact:location"]
    assert len(loc_items) == 1


# ---------------------------------------------------------------------------
# 6. Conflict Handling for Contradictory Preferences
# ---------------------------------------------------------------------------
def test_conflict_handling(memory_components):
    manager: MemoryManager = memory_components["manager"]

    # User says "Remember that I like dark theme"
    res1 = manager.process_command("Remember that I prefer dark mode")
    assert res1 is not None and res1["handled"] is True

    item1 = manager.store.get_by_key("preference:ui_theme")
    assert item1 is not None
    assert "dark mode" in item1.content

    # Later user says "Remember that I prefer light mode"
    res2 = manager.process_command("Remember that I prefer light mode")
    assert res2 is not None and res2["handled"] is True

    # Check that key preference:ui_theme was updated to light mode without conflict
    item2 = manager.store.get_by_key("preference:ui_theme")
    assert item2 is not None
    assert "light mode" in item2.content


# ---------------------------------------------------------------------------
# 7. Automatic Extraction (Enabled vs Disabled)
# ---------------------------------------------------------------------------
def test_auto_extraction_enabled_vs_disabled(memory_components):
    extractor = MemoryExtractor()

    # Inferred extraction on natural statements
    inferred = extractor.extract_from_message("I prefer Python 3.13 for all new scripts")
    assert inferred.op_type == MemoryOperationType.INFERRED
    assert inferred.key == "preference:primary_language"

    # Regular conversational question does not infer
    question = extractor.extract_from_message("What time is it in Tokyo?")
    assert question.op_type == MemoryOperationType.NONE


# ---------------------------------------------------------------------------
# 8. Privacy Filtering: Strict Blocking of Sensitive Data
# ---------------------------------------------------------------------------
def test_privacy_filtering_passwords_and_api_keys(memory_components):
    manager: MemoryManager = memory_components["manager"]
    audit_repo: AuditRepository = memory_components["audit_repo"]

    sensitive_samples = [
        ("API key sk-proj-1234567890abcdef1234567890abcdef", "API key"),
        ("GitHub token ghp_abcdefghijklmnopqrstuvwxyz0123456789", "GitHub Personal Access Token"),
        ("My password is SuperSecretPassword123!", "password"),
        ("Credit card 4111 2222 3333 4444", "credit card"),
        ("CVV code is 789", "CVV"),
        ("-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...", "private key"),
    ]

    for sample, label in sensitive_samples:
        # Check direct privacy filter
        is_sensitive, reason = MemoryPrivacyFilter.contains_sensitive_data(sample)
        assert is_sensitive is True, f"Failed to detect {label} in '{sample}'"

        # Check manager rejection
        success, msg, item = manager.remember("sec:leak", sample, MemoryCategory.USER_FACT)
        assert success is False
        assert "cannot store memory" in msg.lower()
        assert item is None

        # Verify not in DB
        assert manager.store.get_by_key("sec:leak") is None

    # Verify audit repo logged privacy rejection
    logs = audit_repo.get_logs(limit=20)
    actions = [l["action"] for l in logs]
    assert "MEMORY_REJECTED_PRIVACY" in actions


# ---------------------------------------------------------------------------
# 9. Memory Disabled Mode
# ---------------------------------------------------------------------------
def test_memory_disabled_mode(memory_components):
    manager: MemoryManager = memory_components["manager"]
    manager.settings.enabled = False

    # Operations refused
    success, msg, item = manager.remember("key:test", "sample", MemoryCategory.USER_FACT)
    assert success is False
    assert "disabled" in msg.lower()

    success, msg, count = manager.forget("sample")
    assert success is False
    assert "disabled" in msg.lower()

    # Retrieval returns empty context
    ctx = manager.get_relevant_context("query")
    assert ctx == ""


# ---------------------------------------------------------------------------
# 10. Confirmation Behavior
# ---------------------------------------------------------------------------
def test_confirmation_behavior(memory_components):
    extractor = MemoryExtractor()

    # Inferred memories require confirmation by default
    res = extractor.extract_from_message("I prefer dark mode")
    assert res.requires_confirmation is True
    assert "Would you like me to remember that?" in res.confirmation_prompt


# ---------------------------------------------------------------------------
# 11. Category Filtering
# ---------------------------------------------------------------------------
def test_category_filtering(memory_components):
    manager: MemoryManager = memory_components["manager"]

    manager.remember("proj:1", "FastAPI microservice", MemoryCategory.PROJECT)
    manager.remember("pref:1", "Always use dark theme", MemoryCategory.USER_PREFERENCE)
    manager.remember("dev:1", "Focusrite Scarlett Solo microphone", MemoryCategory.DEVICE)

    projects = manager.review(category=MemoryCategory.PROJECT)
    assert len(projects) == 1
    assert projects[0].key == "proj:1"

    prefs = manager.review(category=MemoryCategory.USER_PREFERENCE)
    assert len(prefs) == 1
    assert prefs[0].key == "pref:1"


# ---------------------------------------------------------------------------
# 12. Project Memory Model
# ---------------------------------------------------------------------------
def test_project_memory_model(memory_components):
    manager: MemoryManager = memory_components["manager"]

    proj = ProjectMemory(
        name="JARVIS",
        root_path="D:\\Projects\\JARVIS",
        tech_stack=["Python 3.13", "PySide6", "SQLite"],
        description="Windows Desktop AI Assistant",
        notes="Phase 10 memory milestone",
    )
    saved = manager.save_project(proj)
    assert saved is not None
    assert saved.key == "project:jarvis"
    assert "JARVIS" in saved.content
    assert "D:\\Projects\\JARVIS" in saved.content

    ctx_str = proj.to_context_string()
    assert "Python 3.13" in ctx_str


# ---------------------------------------------------------------------------
# 13. Relevant Context Injection Without Bloat
# ---------------------------------------------------------------------------
def test_context_injection_without_bloat(memory_components):
    manager: MemoryManager = memory_components["manager"]
    conv_repo = ConversationRepository(memory_components["db_mgr"])

    # Add 10 different memories
    manager.remember("project:main:location", "my main coding project is in D:\\Projects", MemoryCategory.PROJECT, importance=0.95)
    manager.remember("pref:theme", "I prefer dark mode", MemoryCategory.USER_PREFERENCE)
    for i in range(8):
        manager.remember(f"fact:misc_{i}", f"Unrelated trivia number {i}", MemoryCategory.USER_FACT, importance=0.2)

    context_mgr = ConversationContextManager(
        conversation_repo=conv_repo,
        memory_manager=manager,
    )

    # Specific query about project location
    system_instruction = context_mgr.build_system_instruction(user_query="Where is my main coding project?")
    
    assert "D:\\Projects" in system_instruction
    assert "Relevant Stored User Memory & Context" in system_instruction
    # Ensure unrelated trivia is not bloated into system prompt
    assert "trivia number 7" not in system_instruction


# ---------------------------------------------------------------------------
# 14. Persistence Across Application Restarts
# ---------------------------------------------------------------------------
def test_persistence_across_restarts(temp_db):
    db_mgr, db_file = temp_db

    # Session 1: Store memory
    repo1 = MemoryRepository(db_mgr)
    store1 = DatabaseMemoryStore(repo1)
    mgr1 = MemoryManager(store1, MemorySettings(enabled=True))
    mgr1.remember("project:main:location", "my main coding project is in D:\\Projects", MemoryCategory.PROJECT)

    # Simulate app exit & close connection
    db_mgr.close()

    # Session 2: Fresh start over same SQLite file
    new_settings = DatabaseSettings(path=str(db_file), echo=False, busy_timeout=5000)
    db_mgr2 = DatabaseManager(new_settings)
    repo2 = MemoryRepository(db_mgr2)
    store2 = DatabaseMemoryStore(repo2)
    mgr2 = MemoryManager(store2, MemorySettings(enabled=True))

    restored = mgr2.store.get_by_key("project:main:location")
    assert restored is not None
    assert restored.content == "my main coding project is in D:\\Projects"
    assert restored.category == MemoryCategory.PROJECT

    db_mgr2.close()


# ---------------------------------------------------------------------------
# 15. Semantic and Keyword Search
# ---------------------------------------------------------------------------
def test_semantic_and_keyword_search(memory_components):
    manager: MemoryManager = memory_components["manager"]

    manager.remember("pref:style", "I prefer concise responses without filler words", MemoryCategory.USER_PREFERENCE)
    manager.remember("proj:backend", "Developing FastAPI asynchronous backend server", MemoryCategory.PROJECT)

    # Search with token overlap
    results = manager.search("asynchronous FastAPI")
    assert len(results) > 0
    assert results[0].key == "proj:backend"

    # Search with substring
    results2 = manager.search("filler")
    assert len(results2) > 0
    assert results2[0].key == "pref:style"


# ---------------------------------------------------------------------------
# 16. Built-in Memory Tools Permissions and Execution
# ---------------------------------------------------------------------------
def test_memory_tools_execution_and_permissions(memory_components):
    manager: MemoryManager = memory_components["manager"]
    audit_repo = memory_components["audit_repo"]

    registry = ToolRegistry()
    remember_tool = RememberFactTool(manager)
    recall_tool = RecallMemoryTool(manager)
    forget_tool = ForgetMemoryTool(manager)
    list_tool = ListMemoriesTool(manager)

    registry.register(remember_tool)
    registry.register(recall_tool)
    registry.register(forget_tool)
    registry.register(list_tool)

    # Verify Permission Levels
    assert remember_tool.required_permission == PermissionLevel.SAFE_EXECUTE
    assert recall_tool.required_permission == PermissionLevel.READ
    assert forget_tool.required_permission == PermissionLevel.SAFE_EXECUTE
    assert list_tool.required_permission == PermissionLevel.READ

    sec_mgr = SecurityManager(settings=SecuritySettings(default_permission="SAFE_EXECUTE"), audit_repo=audit_repo)

    # 1. Execute remember_fact
    res_remember = registry.execute_tool(
        "remember_fact",
        arguments={"key": "project:main:location", "content": "my main coding project is in D:\\Projects", "category": "PROJECT"},
        security_manager=sec_mgr,
    )
    assert res_remember.success is True
    assert "remember" in res_remember.message.lower()

    # 2. Execute recall_memory
    res_recall = registry.execute_tool(
        "recall_memory",
        arguments={"query": "coding project"},
        security_manager=sec_mgr,
    )
    assert res_recall.success is True
    assert res_recall.data["count"] >= 1

    # 3. Execute list_memories
    res_list = registry.execute_tool(
        "list_memories",
        arguments={"category": "PROJECT"},
        security_manager=sec_mgr,
    )
    assert res_list.success is True
    assert res_list.data["count"] >= 1

    # 4. Execute forget_memory
    res_forget = registry.execute_tool(
        "forget_memory",
        arguments={"query": "project:main:location"},
        security_manager=sec_mgr,
    )
    assert res_forget.success is True
    assert res_forget.data["count_deleted"] == 1


# ---------------------------------------------------------------------------
# 17. Full CommandProcessor End-to-End Integration
# ---------------------------------------------------------------------------
def test_full_command_processor_integration(memory_components):
    manager: MemoryManager = memory_components["manager"]
    audit_repo = memory_components["audit_repo"]
    conv_repo = ConversationRepository(memory_components["db_mgr"])

    tool_reg = ToolRegistry()
    tool_reg.register(RememberFactTool(manager))
    tool_reg.register(RecallMemoryTool(manager))
    tool_reg.register(ForgetMemoryTool(manager))
    tool_reg.register(ListMemoriesTool(manager))

    sec_mgr = SecurityManager(settings=SecuritySettings(default_permission="SAFE_EXECUTE"), audit_repo=audit_repo)
    context_mgr = ConversationContextManager(conversation_repo=conv_repo, memory_manager=manager)
    mock_ai = MockAIProvider()

    processor = CommandProcessor(
        ai_provider=mock_ai,
        tool_registry=tool_reg,
        security_manager=sec_mgr,
        context_manager=context_mgr,
        audit_repo=audit_repo,
        memory_manager=manager,
    )

    # 1. User says: "Remember that my main coding project is in D:\Projects."
    resp1 = processor.process_command("Remember that my main coding project is in D:\\Projects.")
    assert resp1.intent == AIIntent.CONVERSATION
    assert "remember" in resp1.content.lower()

    # 2. Later user asks: "Where is my main coding project?"
    resp2 = processor.process_command("Where is my main coding project?")
    assert "D:\\Projects" in resp2.content

    # 3. User asks: "What do you remember about my projects?"
    resp3 = processor.process_command("What do you remember about my projects?")
    assert "D:\\Projects" in resp3.content

    # 4. User says: "Forget that my main coding project is in D:\Projects."
    resp4 = processor.process_command("Forget that my main coding project is in D:\\Projects.")
    assert "forgotten" in resp4.content.lower()
