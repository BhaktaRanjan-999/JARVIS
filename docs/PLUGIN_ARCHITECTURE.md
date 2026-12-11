# JARVIS Plugin & Integration Architecture (Phase 14)

## 1. Architectural Philosophy & Zero-Trust Security

JARVIS Phase 14 introduces a modular, capability-based plugin and integration subsystem. The core design principle is **Zero-Trust & Fault Isolation**:
- **No Unrestricted Access**: Plugins never receive raw OS handles, arbitrary subprocess execution rights, or unmonitored network sockets.
- **Strict Permission Boundary**: All tools provided by plugins are wrapped in `PluginToolWrapper` and routed through JARVIS's existing `ToolRegistry` and `PermissionManager`.
- **Capability-Based Principle of Least Privilege**: A plugin must declare required capabilities in its `manifest.json`. Declaring unneeded capabilities or requesting unauthorized elevation (e.g. `ADMIN`) causes immediate rejection during pre-flight validation.
- **Fault & Crash Isolation**: A plugin exception, syntax error, or crash during tool execution or event handling is caught by isolated error barriers. A broken or rogue plugin will **never** crash the JARVIS host process or destabilize core operations.
- **Confidentiality & Secret Isolation**: Plugins store sensitive credentials (API tokens, passwords) in an isolated, encrypted/restricted `secrets.json` store. Secrets are automatically masked and strictly excluded from LLM context and general diagnostic logs.

```
+-----------------------------------------------------------------------------------------+
|                                    JARVIS Core Engine                                   |
|                                                                                         |
|  +--------------------+       +----------------------+       +-----------------------+  |
|  |   PluginManager    | <---> |    PluginRegistry    | <---> |     PluginLoader      |  |
|  +--------------------+       +----------------------+       +-----------------------+  |
|            |                             |                               |              |
|            v                             v                               v              |
|  +--------------------+       +----------------------+       +-----------------------+  |
|  | PluginPermissionMgr|       |  Config/Secret Mgr   |       |       EventBus        |  |
|  +--------------------+       +----------------------+       +-----------------------+  |
|            |                             |                               |              |
+------------|-----------------------------|-------------------------------|--------------+
             |                             |                               |
             v                             v                               v
+-----------------------------------------------------------------------------------------+
|                                Plugin Sandbox & SDK Context                             |
|                                                                                         |
|  +-----------------------------------------------------------------------------------+  |
|  | PluginContext (Sandboxed Bridge)                                                  |  |
|  |  - config / secrets (scoped to plugin_id)                                         |  |
|  |  - register_tool() -> PluginToolWrapper -> ToolRegistry -> PermissionManager     |  |
|  |  - subscribe_event() / emit_event() -> EventBus (sanitized payloads)              |  |
|  +-----------------------------------------------------------------------------------+  |
|                                          ^                                              |
|                                          |                                              |
|  +-----------------------------------------------------------------------------------+  |
|  | BasePlugin (Developer SDK)                                                        |  |
|  |  - initialize(context) -> bool                                                    |  |
|  |  - on_enable() / on_disable()                                                     |  |
|  |  - shutdown()                                                                     |  |
|  +-----------------------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------------------+
```

---

## 2. Plugin Lifecycle & State Transitions

Plugins transition through predictable, observable states managed by `PluginManager`:

```
[ DISCOVER ] 
     |
     v
[ VALIDATE ] --(Validation Failed)--> [ ERROR ]
     |
     v
[   LOAD   ] --(Import Failed)------> [ ERROR ]
     |
     v
[ INITIALIZE ] -(Init Failed)-------> [ ERROR ]
     |
     v
[ REGISTER ]
     |
     +-------------\
     |              |
     v              v
[ ENABLED ] <---> [ DISABLED ]
     |              |
     +--------------+
            |
            v
      [ SHUTDOWN ]
```

### Lifecycle States (`PluginLifecycleState`)
1. **DISCOVERED**: The directory containing `manifest.json` was located in `plugins/` or `skills/`.
2. **VALIDATING / VALIDATED**: The manifest schema, permissions, entrypoint, and version compatibility passed verification.
3. **LOADING / LOADED**: The Python module entrypoint was dynamically imported via `importlib` and verified to subclass `BasePlugin`.
4. **INITIALIZING / INITIALIZED**: The plugin's `initialize(context)` method succeeded.
5. **REGISTERED**: The plugin is registered in the `PluginRegistry` in an inactive state.
6. **ENABLED**: Tools are registered in `ToolRegistry`, event subscriptions are active, and `on_enable()` has completed.
7. **DISABLED**: Tools and event subscriptions are cleanly deregistered; `on_disable()` has completed.
8. **ERROR**: The plugin experienced a fatal validation or loading fault and is quarantined.
9. **SHUTDOWN**: Final cleanup invoked during application exit.

---

## 3. Plugin Manifest Specification (`manifest.json`)

Every plugin directory must contain a valid `manifest.json` at its root:

```json
{
  "id": "system_summary",
  "name": "System Summary Plugin",
  "version": "1.0.0",
  "description": "Provides quick system health summaries and diagnostic metrics.",
  "author": "JARVIS Core Team",
  "entrypoint": "plugin.py:SystemSummaryPlugin",
  "min_jarvis_version": "1.0.0",
  "capabilities": [
    "system.info"
  ],
  "required_permissions": [
    "READ"
  ],
  "default_enabled": true,
  "config_schema": {
    "include_disk": {
      "type": "boolean",
      "default": true
    }
  }
}
```

### Manifest Fields
| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `str` | Unique slug (regex: `^[a-z0-9_-]+$`). |
| `name` | `str` | Human-readable display name. |
| `version` | `str` | Semantic version string (e.g. `1.0.0`). |
| `description` | `str` | Summary of plugin capabilities. |
| `author` | `str` | Author or vendor name. |
| `entrypoint` | `str` | File and class name separated by a colon (`filename.py:ClassName`). |
| `min_jarvis_version`| `str` | Minimum compatible JARVIS version. |
| `capabilities` | `list[str]` | Declared capability identifiers (see below). |
| `required_permissions` | `list[str]`| Maximum permission level required (`READ`, `SAFE_EXECUTE`, `CONFIRM_REQUIRED`, `SENSITIVE`). `ADMIN` is strictly forbidden. |
| `default_enabled` | `bool` | Whether the plugin starts enabled upon discovery (default: `true`). |
| `config_schema` | `dict` | Optional JSON Schema for validating user configuration. |

---

## 4. Capability-Based Permissions

Capabilities are mapped to required security tiers via `CAPABILITY_PERMISSION_MAP`:

| Capability | Minimum Permission | Description |
| :--- | :--- | :--- |
| `system.info` | `READ` | Read OS metrics, memory, and CPU info. |
| `filesystem.read` | `READ` | Inspect whitelisted directory contents. |
| `filesystem.write`| `CONFIRM_REQUIRED` | Modify files in approved workspaces. |
| `network.request` | `SAFE_EXECUTE` | Outbound HTTP requests to approved domains. |
| `notifications.send`| `SAFE_EXECUTE` | Deliver desktop notifications. |
| `media.control` | `SAFE_EXECUTE` | Windows Media / Spotify playback control. |
| `calendar.read` | `READ` | Query calendar events. |
| `calendar.write`| `SAFE_EXECUTE` | Create/update calendar appointments. |
| `email.read` | `READ` | Retrieve email messages. |
| `email.send` | `CONFIRM_REQUIRED` | Compose and dispatch outgoing emails. |
| `chat.send` | `SAFE_EXECUTE` | Post messages to Discord/chat webhooks. |
| `smarthome.control`| `SAFE_EXECUTE` | Adjust IoT devices (lights, switches, plugs). |
| `gameserver.control`| `SAFE_EXECUTE`| Manage local/remote game servers. |

---

## 5. Plugin SDK & Sandboxed Context

Plugins inherit from `BasePlugin` and interact with JARVIS via `PluginContext`:

```python
from app.plugins.sdk import BasePlugin
from app.plugins.context import PluginContext
from app.tools.base import BaseTool, ToolResult
from app.security.permissions import PermissionLevel
from pydantic import BaseModel

class SummaryParams(BaseModel):
    detailed: bool = False

class GetSummaryTool(BaseTool):
    @property
    def name(self) -> str:
        return "get_system_summary"

    @property
    def description(self) -> str:
        return "Get high-level CPU and memory summary."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self):
        return SummaryParams

    def execute(self, params: SummaryParams) -> ToolResult:
        return ToolResult.ok(data={"status": "optimal"})

class SystemSummaryPlugin(BasePlugin):
    def initialize(self, context: PluginContext) -> bool:
        self.context = context
        context.register_tool(GetSummaryTool())
        context.subscribe_event("USER_COMMAND", self.on_user_command)
        return True

    def on_user_command(self, payload: dict):
        self.context.logger.info("Command detected")
```

---

## 6. EventBus Architecture & Secret Sanitization

The `EventBus` facilitates loose coupling between core subsystems and plugins:
- **Approved Events**: `USER_COMMAND`, `TOOL_EXECUTED`, `VOICE_STATE_CHANGED`, `REMINDER_TRIGGERED`, `AUTOMATION_FIRED`, `MEDIA_CHANGED`.
- **Payload Sanitization**: Payloads pass through automatic regex-based masking (`REDACTED`) for authorization headers, API keys, Bearer tokens, and passwords.
- **Listener Isolation**: Listener exceptions are caught and logged; failure in one subscriber does not disrupt other listeners or the publishing thread.

---

## 7. External Integration Adapters

Phase 14 delivers production abstractions for external integrations:
1. **Media Controller (`WindowsMediaProvider`, `SpotifyMusicProvider`)**: Play, pause, skip, and inspect current tracks without spawning external browser windows.
2. **GitHub Provider (`GitHubProvider`)**: Fetch repository issues and pull requests safely.
3. **Email Provider (`EmailProvider`)**: Read emails (`READ`) and send emails with mandatory confirmation gate (`CONFIRM_REQUIRED`).
4. **Calendar Provider (`CalendarProvider`)**: Manage schedule appointments.
5. **Chat / Discord Provider (`ChatMessagingProvider`)**: Send webhook and bot messages.
6. **Smart Home Provider (`SmartHomeProvider`)**: Control lights, switches, and thermostats.
7. **Game Server Provider (`GameServerProvider`)**: Query server status and players.
8. **Companion Device Manager (`CompanionDeviceManager`)**: Secure local mobile/watch pairing using a 6-digit PIN handshake, SHA-256 bearer tokens, and instant revocation.
9. **Safe Network Client (`SafeNetworkClient`)**: Prevents SSRF attacks by blocking loopback (`127.0.0.1`), link-local (`169.254.169.254`), and private RFC 1918 addresses unless explicitly permitted.

---

## 8. Built-in Tools for Plugin Management

Phase 14 adds 7 new tools to `ToolRegistry` (bringing total active tools to 77):
- `list_plugins`: Inspect discovered plugins, lifecycle states, and health.
- `get_plugin_info`: View detailed capability and manifest declarations.
- `enable_plugin`: Dynamically activate a plugin (`CONFIRM_REQUIRED`).
- `disable_plugin`: Safely deactivate a plugin (`CONFIRM_REQUIRED`).
- `reload_plugins`: Rescan `plugins/` and `skills/` directories on disk.
- `get_media_status`: Inspect current media playback status and track info.
- `control_media`: Send playback commands (`play`, `pause`, `next`, `previous`).

---

## 9. User Interface (`PluginManagerDialog`)

Available from the main window sidebar and system tray menu:
- **Installed Plugins Tab**: Table of all discovered plugins with State, Version, Health indicators, and Enable/Disable buttons.
- **Plugin Details Tab**: Detailed view of manifest properties, requested capabilities, and registered tools.
- **Configuration & Secrets Tab**: Key-value editor for plugin configuration, plus secure secret updating with masked input fields.
- **Integrations Tab**: Live status dashboard for Media, Companion Pairing, GitHub, Calendar, Email, Smart Home, and Game Server integrations.
