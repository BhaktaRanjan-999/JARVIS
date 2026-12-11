# System Summary Skill (Sample Plugin)

## Overview
The **System Summary Skill** is an official sample plugin demonstrating JARVIS's Phase 14 plugin and skill extensibility architecture.

It illustrates:
1. **Strict Manifest Declaration (`manifest.json`)**: Declares plugin identity, semantic version, capabilities, and required permissions.
2. **Safe Capability Scoping**: Declares `system.info` capability under the `READ` permission tier.
3. **Pydantic Tool Integration**: Exposes the `get_system_summary` tool with validated input schema and structured output.
4. **Lifecycle Hooks**: Implements `initialize()`, `on_enable()`, `on_disable()`, and `shutdown()`.
5. **Event Bus Subscription**: Safely listens to `USER_COMMAND` events without interfering with the host pipeline.

---

## Tool Provided

### `get_system_summary`
- **Permission Tier**: `READ`
- **Input Parameters**:
  - `include_disk` (bool, optional, default: `true`): Whether to include disk storage metrics.
- **Description**: Returns a clean summary of operating system, CPU architecture, memory utilization, and storage.

---

## Security Model
- **Strictly Read-Only**: Performs zero state alterations or disk writes.
- **Sandboxed Execution**: Executes via `PluginToolWrapper`, ensuring timeouts and error barriers protect JARVIS from crashes.
- **No Secrets Required**: Operates completely offline without credentials.
