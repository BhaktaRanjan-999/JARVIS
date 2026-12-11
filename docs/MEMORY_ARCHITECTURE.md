# JARVIS Long-Term Memory & Personalization Architecture

## Overview

Phase 10 introduces a dedicated, privacy-first, persistent **Long-Term Memory and Personalization Subsystem** for JARVIS. This architecture enables JARVIS to retain useful preferences, project locations, user facts, hardware profiles, and workflow context across conversations and application restarts.

The design strictly separates:
- **Conversation History**: Immediate ephemeral and session message turns (`conversations` and `messages` tables).
- **Working / Temporary Context**: Volatile entities active in the current session (active window, last tool, last search).
- **Long-Term Memory**: Curated, privacy-filtered, persistent semantic knowledge (`memory` table).

---

## Architecture Diagram

```
+-----------------------------------------------------------------------------+
|                                USER INPUT                                   |
|                (Voice via STT or Graphical Desktop Text Input)              |
+-----------------------------------------------------------------------------+
                                       |
                                       v
                     +-----------------------------------+
                     |       MemoryPrivacyFilter         |
                     |  Strictly blocks: API keys, JWTs, |
                     |  passwords, cards, CVVs, audio    |
                     +-----------------------------------+
                                       | Passed
                                       v
+-----------------------------------------------------------------------------+
|                              CommandProcessor                               |
|  - Intercepts explicit memory commands ("Remember that...", "Forget that...")|
|  - Injects relevant memories into system prompt before LLM invocation       |
|  - Auto-extracts inferred user preferences/facts (if enabled)               |
+-----------------------------------------------------------------------------+
       |                                                    |
       v (System Prompt Injection)                          v (Tool Calling / Command)
+-------------------------------+              +------------------------------+
|   ConversationContextManager  |              |        MemoryManager         |
| - get_relevant_context(query) |              | - remember(key, content, cat)|
| - Injects top ranked memories |              | - forget(query_or_key)       |
| - Prevents prompt bloat       |              | - review(category)           |
+-------------------------------+              | - search(query, category)    |
                                               +------------------------------+
                                                              |
                                               +------------------------------+
                                               |       MemoryRetriever        |
                                               | - Keyword token scoring      |
                                               | - Phrase matching boost      |
                                               | - Category affinity boost    |
                                               | - Importance & confidence wt |
                                               +------------------------------+
                                                              |
                                               +------------------------------+
                                               |     DatabaseMemoryStore      |
                                               |  (SQLite WAL, migration 2)   |
                                               +------------------------------+
```

---

## Memory Categories

Memories are classified into standardized semantic categories (`MemoryCategory`):

| Category | Identifier | Description | Example |
| :--- | :--- | :--- | :--- |
| **User Preference** | `USER_PREFERENCE` | Personal styling, interaction styles, themes | "I prefer concise responses." |
| **User Fact** | `USER_FACT` | General facts about the user's setup or lifestyle | "I live in Seattle." |
| **Project** | `PROJECT` | Development repos, stacks, locations, goals | "JARVIS is in D:\Projects\JARVIS" |
| **Device** | `DEVICE` | Microphones, speakers, monitors, GPUs | "Scarlett Solo audio interface" |
| **Location Reference**| `LOCATION_REFERENCE` | File paths, directories, drives | "Backups are stored on E:\Backups" |
| **Workflow** | `WORKFLOW` | Routines, build steps, recurrent commands | "Run test suite before git push" |
| **Important Context**| `IMPORTANT_CONTEXT` | Critical instructions and operational boundaries | "Never modify the production branch" |

---

## Privacy Guard (`MemoryPrivacyFilter`)

JARVIS enforces strict privacy boundaries prior to writing any content into long-term memory:
- **API Keys**: Rejects OpenAI (`sk-...`), GitHub (`ghp_...`), Anthropic, Google Gemini keys, and high-entropy secret patterns.
- **JWT & Bearer Tokens**: Rejects bearer tokens and multi-segment JWT signatures.
- **Credentials & Passwords**: Rejects explicit passwords, PINs, passcodes, and security codes.
- **Financial Information**: Rejects 13-19 digit payment card numbers and 3-4 digit CVVs.
- **Cryptographic Keys**: Rejects RSA, OpenSSH, and PGP private key blocks (`-----BEGIN ... PRIVATE KEY-----`).
- **Raw Audio / Binary Streams**: Rejects audio streams, binary payloads, and data URIs.

Any rejection immediately records an audit event (`MEMORY_REJECTED_PRIVACY`) with safe, redacted attributes and prevents SQLite persistence.

---

## Conflict Resolution & Duplicate Prevention

To prevent memory sprawl and contradictory instructions:
1. **Deterministic Semantic Keys**: Content is mapped to stable keys (e.g. `preference:response_style`, `project:main:location`).
2. **Superseding**: When a user changes a preference (e.g., from "detailed" to "concise"), the existing record matching that semantic key is updated in-place with the latest timestamp and confidence, deactivating conflicting duplicates.
3. **Duplicate Refreshing**: Storing duplicate text refreshes the record's access timestamp and updates importance weighting rather than inserting redundant rows.
4. **Soft Deletion**: Forgetting a memory sets `is_active = 0` (soft delete) to preserve audit trails while immediately removing it from context retrieval.

---

## Retrieval & Ranking Engine (`MemoryRetriever`)

To prevent prompt bloat and conserve context tokens, the retrieval engine:
1. Filters exclusively active records (`is_active = 1`).
2. Computes composite relevance scores:
   $$\text{Score} = \text{Overlap} \times \text{PhraseBoost} \times \text{AffinityBoost} \times \text{ImportanceWeight} \times \text{ConfidenceWeight}$$
3. Clamps context injection to `max_retrieved_memories` (default: 5).
4. Touches `last_accessed_at` timestamps for decay tracking and cache recency.

---

## Built-in Memory Tools

Four controlled tools are registered with the central Tool Registry and Security Manager:

| Tool | Permission | Purpose |
| :--- | :--- | :--- |
| `remember_fact` | `SAFE_EXECUTE` | Explicitly persists a fact, preference, or project |
| `recall_memory` | `READ` | Queries and ranks relevant memories |
| `forget_memory` | `SAFE_EXECUTE` | Deactivates memories matching a key or query |
| `list_memories` | `READ` | Lists memories with optional category filtering |

---

## Desktop User Interface (`MemoryManagerDialog`)

The PySide6 desktop interface provides direct user control:
- **Memory Table**: Real-time table displaying Key, Category badge, Content, Importance, and Source.
- **Visual Distinction**: Color-coded category tags (Emerald for Preferences, Sky Blue for Projects, Purple for Facts, Amber for Devices, etc.).
- **Live Search & Category Filter**: Substring and keyword search filtering rows instantly.
- **Controls**:
  - Add Memory dialog
  - Delete Selected Memory
  - Clear All Memories (with explicit confirmation dialog)
  - Toggle Memory Subsystem on/off
  - Toggle Auto-Extraction on/off
  - Real-time active memory counter badge
- **System Tray Integration**: "Memories..." context menu action accessible directly from the Windows taskbar tray icon.
