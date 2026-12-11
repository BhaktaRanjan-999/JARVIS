# JARVIS Vision & Screen Understanding Architecture (Phase 13)

## 1. Overview

Phase 13 introduces provider-independent visual perception, screen understanding, optical character recognition (OCR), visual error diagnostics, and multimodal intelligence to the JARVIS Windows Desktop AI Assistant.

The subsystem adheres strictly to JARVIS core security and architectural tenets:
- **Zero Autonomous Execution**: Vision is strictly descriptive. JARVIS analyzes visual artifacts and provides explanations or actionable recommendations, but **never** performs autonomous clicks, unprompted mouse movements, or unauthorized coordinate-based inputs.
- **Unified Cognitive Pipeline**: All visual operations flow through the standard `Input -> Context -> AI -> Tool Call -> Security -> Execution -> LLM Synthesis -> Output` loop.
- **Privacy First & Secret Redaction**: Automatic redaction of API keys, JWTs, private keys, passwords, and tokens before OCR output or visual descriptions reach the AI reasoning context.
- **Ephemeral Storage**: All temporary screenshots, crops, and OCR dumps are stored in `data/temp_vision/` and automatically pruned (retention default: 900 seconds). No screenshots are permanently persisted without explicit user instruction.
- **Camera Disabled by Default**: Webcam frame acquisition requires explicit configuration (`JARVIS_VISION__CAMERA_ENABLED=true`) and triggers `SENSITIVE` permission confirmation prompts.
- **Deep Developer Agent Correlation**: Visual stack traces and terminal error screenshots automatically correlate with active Phase 12 developer workspaces, pinpointing local source files and line numbers.

---

## 2. Architecture Diagram

```
+-----------------------------------------------------------------------------------------+
|                                    USER INTERACTION                                     |
|           "What's wrong on my screen?" / "Read text" / "Explain error message"          |
+-----------------------------------------------------------------------------------------+
                                             |
                                             v
+-----------------------------------------------------------------------------------------+
|                              COGNITIVE PIPELINE & ROUTER                                |
|        (CommandProcessor -> Mock / OpenAI Provider -> Function Declaration Match)       |
+-----------------------------------------------------------------------------------------+
                                             |
                                             v
+-----------------------------------------------------------------------------------------+
|                              SECURITY & PERMISSION MANAGER                              |
|           Permission Checks: READ / SAFE_EXECUTE / SENSITIVE (Camera Guard)             |
+-----------------------------------------------------------------------------------------+
                                             |
                                             v
+-----------------------------------------------------------------------------------------+
|                                  VISION TOOL LAYER                                      |
|  * analyze_screen               * analyze_image           * read_image_text             |
|  * detect_screen_elements       * analyze_error_screenshot                              |
|  * analyze_clipboard_image      * capture_camera_frame                                  |
+-----------------------------------------------------------------------------------------+
                                             |
          +----------------------------------+----------------------------------+
          |                                  |                                  |
          v                                  v                                  v
+-----------------------+          +--------------------+             +-------------------+
|  ScreenAnalyzer       |          | VisualErrorAnalyzer|             | CameraService     |
|  (Pillow/MSS grab,    |          | (Traceback parser, |             | (Disabled-by-def, |
|   element detection)  |          |  Phase 12 correlate|             |  direct frame cap)|
+-----------------------+          +--------------------+             +-------------------+
          |                                  |                                  |
          +----------------------------------+----------------------------------+
                                             |
                                             v
+-----------------------------------------------------------------------------------------+
|                             SAFE IMAGE INPUT & PRIVACY LAYER                            |
|  * ImageInputHandler: Format validation (.png, .jpg, .webp, .bmp), Dimension & Size cap |
|  * VisionPrivacyProtector: Secret masking (API keys, JWT, passwords, tokens)            |
|  * Ephemeral Lifecycle: data/temp_vision/ automatic cleanup                             |
+-----------------------------------------------------------------------------------------+
                                             |
          +----------------------------------+----------------------------------+
          |                                                                     |
          v                                                                     v
+----------------------------------+                  +----------------------------------+
|      VISION PROVIDER LAYER       |                  |        OCR PROVIDER LAYER        |
|  * BaseVisionProvider            |                  |  * BaseOCRProvider               |
|  * MockVisionProvider            |                  |  * MockOCRProvider               |
|  * OpenAIVisionProvider (GPT-4o) |                  |  * LocalOCRProvider (Tesseract/  |
|  * LocalVisionProvider (Ollama)  |                  |    Windows.Media.OCR mock-ready) |
+----------------------------------+                  +----------------------------------+
```

---

## 3. Core Components

### 3.1 Domain Models (`app/vision/models.py`)
- `UIElementType`: Enumeration of recognized graphical components (`BUTTON`, `INPUT_FIELD`, `TEXT_LABEL`, `DIALOG`, `MENU`, `ICON`, `CODE_BLOCK`, `ERROR_BOX`, `IMAGE`, `OTHER`).
- `ConfidenceLevel`: Qualitative certainty ratings:
  - `CLEARLY_VISIBLE` ($\ge 0.85$)
  - `LIKELY` ($0.65 - 0.85$)
  - `UNCERTAIN` ($0.40 - 0.65$)
  - `NOT_DETECTED` ($< 0.40$)
- `UIElement`: Bounding-box metadata `(x, y, width, height)`, element type, confidence, optional text, and suggested safe action.
- `TextBlock`: Recognized OCR bounding box, text content, line number, and confidence.
- `VisionResult`: Unified multimodal payload containing descriptions, observations, detected elements, extracted text blocks, error details, and security/privacy flags.

### 3.2 Privacy & Secret Redaction (`app/vision/privacy.py`)
- `VisionPrivacyProtector`: Scans all extracted text, error tracebacks, and generated descriptions using high-precision regex patterns:
  - OpenAI / Anthropic API keys (`sk-...`)
  - GitHub Personal Access Tokens (`ghp_...`, `gho_...`)
  - AWS Access Keys (`AKIA...`)
  - GitLab Tokens (`glpat-...`)
  - JSON Web Tokens (`eyJ...`)
  - Private Keys (`-----BEGIN PRIVATE KEY-----`)
  - Passwords and connection string secrets (`password=...`)
- Replaces matches with redacted placeholders (`[REDACTED_API_KEY]`, `[REDACTED_JWT]`, etc.).

### 3.3 Safe Image Input Layer (`app/vision/input_handler.py`)
- Enforces strict extension validation (`.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`). Rejects `.exe`, `.bat`, `.py`, `.svg`, etc.
- Validates image dimensions against `settings.vision.max_dimension` (default: 1920px) and file size against `settings.vision.max_file_size_mb` (default: 10MB).
- Auto-downscales oversized images to preserve memory while maintaining aspect ratio.
- Manages ephemeral temp storage (`data/temp_vision/`) with timestamped UUIDs and automated age-based purging.

### 3.4 Provider Abstraction & Pluggability (`app/vision/providers/` & `app/vision/ocr/`)
- `BaseVisionProvider`: Contract defining `describe_image()`, `extract_text()`, `detect_ui_elements()`, `analyze_screen()`, `analyze_error()`, `analyze_document()`, and `analyze_chart()`.
- `OpenAIVisionProvider`: Integrates with OpenAI vision models (`gpt-4o`, `gpt-4o-mini`) via base64 data URLs.
- `LocalVisionProvider`: Integrates with local vision endpoints (Ollama / `llama3.2-vision`).
- `BaseOCRProvider`: Contract defining `extract_text()` and `extract_text_blocks()`.
- `LocalOCRProvider`: OCR engine with graceful fallback when Tesseract / Windows OCR binaries are unavailable.

### 3.5 Screen & UI Understanding (`app/vision/screen_analyzer.py`)
- Captures desktop frames via Pillow `ImageGrab` with bounding-box support.
- Performs element detection, classifying controls without ever invoking click events.
- Formats structured element summaries with coordinate metadata and confidence levels.

### 3.6 Visual Error Analysis & Phase 12 Correlation (`app/vision/error_analyzer.py`)
- Captures or loads visual error frames.
- Parses Python, Node, and compiler tracebacks from screen text.
- Connects to the active Phase 12 `WorkspaceManager` and `CodeReader`:
  - Locates the referenced source file in the local project workspace.
  - Extracts the faulty lines with context windows.
  - Suggests remediation steps while noting that any changes require confirmation.

### 3.7 Browser Vision & Camera Service (`app/vision/browser_vision.py` & `app/vision/camera.py`)
- `BrowserVisionService`: Intersects with Phase 9 browser automation. Redacts sensitive webpage elements before visual analysis.
- `CameraService`: Controls local webcams via OpenCV or mock capture. Completely disabled unless `camera_enabled: True`. Guarded by `SENSITIVE` permission level.

---

## 4. Vision Tools in Registry

| Tool Name | Permission Level | Description |
|---|---|---|
| `analyze_screen` | `SAFE_EXECUTE` | Capture and analyze the desktop screen, layout, and active application context. |
| `analyze_image` | `READ` | Analyze a local image file with path validation. |
| `read_image_text` | `READ` | Perform OCR on the screen or image file to extract visible text. |
| `detect_screen_elements` | `READ` | Visually detect UI controls (strictly descriptive, no autonomous clicks). |
| `analyze_error_screenshot` | `SAFE_EXECUTE` | Inspect on-screen error dialogs/tracebacks and correlate with Phase 12 workspace. |
| `analyze_clipboard_image` | `SAFE_EXECUTE` | Inspect and analyze the bitmap image currently copied on the clipboard. |
| `capture_camera_frame` | `SENSITIVE` | Capture a single explicit camera frame (requires setting enabled + confirmation). |

---

## 5. UI Integration

- **`VisionManagerDialog` (`app/ui/vision/dialog.py`)**:
  - **Screen Analysis Tab**: One-click screen capture, visual preview, descriptive breakdown, and AI prompt analysis.
  - **OCR & Text Tab**: Screen OCR, image OCR, clipboard OCR, and formatted text extraction.
  - **UI Elements Tab**: Visual control detection with coordinate bounding boxes, element types, and confidence badges.
  - **Privacy & Security Tab**: Overview of secret redaction rules, ephemeral storage status, camera guard status, and manual temp cache purge.
- **Main Window**: Dedicated "Vision" sidebar button opening the Vision Manager.
- **System Tray**: "Vision & Screen..." action in the context menu.

---

## 6. Verification & Test Suite

The test suite in `tests/test_vision_phase13.py` verifies all 20 required scenarios:
1. `test_scenario_01_vision_provider_interface_and_mock`: Provider contracts and canned result queueing.
2. `test_scenario_02_image_input_validation_formats`: Format verification (.png, .jpg, .bmp) and unsupported format rejection.
3. `test_scenario_03_image_size_and_dimension_limits`: File size limits and dimensional auto-downscaling.
4. `test_scenario_04_ocr_provider_interface_and_mock`: OCR text and bounding block extraction.
5. `test_scenario_05_screen_analysis_workflow`: End-to-end screen capture and analysis.
6. `test_scenario_06_ui_element_parsing_and_types`: Element classification across UI control types.
7. `test_scenario_07_confidence_and_uncertainty_handling`: Confidence categorization and qualitative uncertainty.
8. `test_scenario_08_error_screenshot_analysis_workflow`: Traceback parsing and diagnostic explanations.
9. `test_scenario_09_developer_agent_integration`: Correlation of on-screen error with Phase 12 workspace code snippet.
10. `test_scenario_10_browser_vision_integration`: Webpage visual inspection with privacy context.
11. `test_scenario_11_clipboard_image_analysis`: In-memory clipboard bitmap extraction and analysis.
12. `test_scenario_12_image_file_analysis_with_path_security`: Image path validation and safe non-existent handling.
13. `test_scenario_13_privacy_rules_and_no_permanent_screenshot_storage`: Ephemeral screenshot validation.
14. `test_scenario_14_secret_redaction_in_vision_text`: Redaction of API keys, JWTs, and passwords.
15. `test_scenario_15_temporary_file_cleanup`: Automatic file purging and manual purge controls.
16. `test_scenario_16_camera_security_and_disabled_by_default`: Disabled-by-default guard and frame capture.
17. `test_scenario_17_no_autonomous_clicking_security_boundary`: Descriptive-only enforcement without clicking.
18. `test_scenario_18_tool_registry_and_permissions`: Correct registration and permissions across all 7 tools.
19. `test_scenario_19_command_processor_routing`: Natural language routing across visual triggers.
20. `test_scenario_20_provider_failure_and_timeout_resilience`: Timeout handling and graceful error resilience.

All 272 tests across the entire JARVIS test suite pass cleanly (100% pass rate).
