# JARVIS Voice Interaction Architecture

This document describes the design, implementation, and extension patterns for the JARVIS Voice Interaction Subsystem (Phase 6).

---

## 1. High-Level Pipeline Architecture

The voice subsystem operates as a non-blocking, event-driven audio pipeline decoupled from the core application logic. Voice commands are processed as an input modality; recognized text flows directly through the central `ToolRouter` and `SecurityManager`, ensuring voice commands inherit all security and permission boundaries.

```
       [ Microphones ]
              │
              ▼
   [ WindowsMicrophoneInput ]
              │ (Audio Chunks)
              ▼
   [ WakeWordProvider ] ──── ("Hey JARVIS" detected) ────┐
              │                                           ▼
              │                              [ State: LISTENING ]
              │                                           │
              ▼                                           ▼
   [ SpeechCaptureBuffer ] ◄────────────────── [ Audio Stream ]
              │ (Speech audio captured until silence / max duration)
              ▼
   [ SpeechToTextProvider ] ──── (TranscriptionResult)
              │
              ▼
    [ State: PROCESSING ]
              │
              ▼
      [ JARVIS Core ]
    (ToolRouter / AI) ──── (Generates response / executes tools)
              │
              ▼
     [ State: SPEAKING ]
              │
              ▼
   [ TextToSpeechProvider ]
              │ (Audio playback with cancel/interrupt support)
              ▼
    [ WindowsAudioOutput ]
              │
              ▼
        [ Speakers ]
              │
              ▼
    [ State: LISTENING_FOR_WAKEWORD / IDLE ]
```

---

## 2. Voice State Machine

JARVIS maintains an explicit voice state machine defined in `app/voice/states.py`:

| State | Enum Value | Tray Indicator | Main Window Badge | Meaning |
| :--- | :--- | :--- | :--- | :--- |
| **IDLE** | `idle` | Gray | `● Standby` | Voice subsystem is initialized but inactive. |
| **LISTENING_FOR_WAKEWORD** | `listening_for_wakeword`| Blue | `● Waiting for "Hey JARVIS"` | Microphone stream is actively analyzing audio for the wake phrase. |
| **LISTENING** | `listening` | Emerald Green | `● Listening...` | Wake word recognized; capturing user command until silence timeout. |
| **PROCESSING** | `processing` | Amber | `● Processing...` | Audio sent to STT and core `ToolRouter` / AI layer is reasoning. |
| **SPEAKING** | `speaking` | Purple | `● Speaking...` | TTS is actively vocalizing the response. |
| **ERROR** | `error` | Red | `● Voice Error` | Hardware or provider fault occurred (auto-recovers to IDLE/STANDBY). |
| **PAUSED** | `paused` | Yellow | `● Voice Paused` | User manually paused voice processing via Tray or UI toggle. |

---

## 3. Abstract Interfaces & Hardware Abstractions

All voice providers and audio devices adhere to strict interfaces defined in `app/voice/interfaces.py`:

- **`AudioInput`**: Base contract for hardware capture (`start_stream()`, `read_chunk()`, `stop_stream()`, `list_devices()`, `release()`). Implemented by:
  - `WindowsMicrophoneInput`: Uses `PyAudio` for native Windows hardware streaming.
  - `MockAudioInput`: Synthetic chunk generator for offline, deterministic testing.
- **`AudioOutput`**: Base contract for audio output and playback devices. Implemented by:
  - `WindowsAudioOutput`: Native Windows audio output.
  - `MockAudioOutput`: In-memory audio sink for testing.
- **`WakeWordProvider`**: Detects activation phrases from audio streams. Implemented by:
  - `LightweightWakeWordProvider`: Real-time sliding window detector.
  - `MockWakeWordProvider`: Scriptable activation provider for test suites.
- **`SpeechToTextProvider`**: Transcribes speech audio chunks into structured `TranscriptionResult`. Implemented by:
  - `SpeechRecognitionSTTProvider`: Production provider integrating Python's `speech_recognition` library.
  - `LocalSystemSTTProvider`: Local Windows speech engine adapter.
  - `MockSTTProvider`: Offline, deterministic STT provider.
- **`TextToSpeechProvider`**: Synthesizes text into spoken audio with interruption support. Implemented by:
  - `WindowsSapiTTSProvider`: Native Windows SAPI.SpVoice COM interface.
  - `MockTTSProvider`: Fast offline synthesis simulator.

### Structured Transcription Result
STT providers return a strongly-typed `TranscriptionResult` model:
```python
class TranscriptionResult(BaseModel):
    text: str
    confidence: float = 1.0
    language: str = "en-US"
    is_silent: bool = False
```
To ensure backward compatibility across all legacy tests and consumers, `TranscriptionResult` supports string equality (`result == "expected text"`), boolean truthiness, and dict-style indexing (`result["text"]`).

---

## 4. Privacy & Resource Management

- **No Indefinite Recording**: Audio streams are only read in fixed-size buffers. Once wake-word or speech capture finishes, buffers are cleared.
- **No Unconsented Storage**: `record_conversations` is `False` by default in `Settings`. Raw audio is discarded immediately after transcription.
- **Resource Cleanliness**: When JARVIS shuts down or enters `PAUSED` mode, `pyaudio.PyAudio.terminate()` and stream handles are cleanly released, preventing device locks.
- **Interruption Support**: The user can interrupt speech playback at any point using the tray menu ("Interrupt Speech") or UI controls, immediately halting TTS playback.
- **Graceful Fallback**: If no microphone or audio device is detected, JARVIS transitions to `ERROR`/`IDLE`, logs a warning, and leaves 100% of text commands fully functional.

---

## 5. Configuration Settings

The following settings in `app/config/settings.py` (and `.env`) control the voice subsystem:

```ini
# Voice Configuration
VOICE_ENABLED=true
WAKE_WORD_ENABLED=true
WAKE_WORD=Hey JARVIS

# STT Configuration
STT_PROVIDER=mock          # Options: "mock", "speech_recognition", "local_system"
STT_LANGUAGE=en-US

# TTS Configuration
TTS_PROVIDER=mock          # Options: "mock", "windows_sapi", "sapi"
TTS_VOICE=Microsoft David Desktop
TTS_SPEED=0                # SAPI rate: -10 to 10 (or standard WPM)
TTS_VOLUME=1.0             # Volume: 0.0 to 1.0

# Hardware Selection (Optional)
MICROPHONE_DEVICE=Default
AUDIO_OUTPUT_DEVICE=Default
RECORD_CONVERSATIONS=false
```

---

## 6. Testing

The voice interaction suite runs completely offline without requiring physical audio hardware:

```powershell
python -m pytest tests/test_voice_interaction_foundation.py -v
```

The 14 dedicated test cases cover:
1. `test_case_1_voice_state_transitions`: All 7 state transitions.
2. `test_case_2_wake_word_detection`: Accurate wake-word triggering.
3. `test_case_3_speech_capture`: Chunk collection until silence.
4. `test_case_4_stt_success_structured_result`: Valid transcription routing to `ToolRouter`.
5. `test_case_5_stt_failure_handling`: Handling unrecognized speech and provider errors.
6. `test_case_6_tts_success`: Spoken output generation for core responses.
7. `test_case_7_tts_failure_handling`: Graceful handling of synthesis errors.
8. `test_case_8_pause_and_resume`: Pausing and resuming wake-word listening.
9. `test_case_9_speech_interruption`: Stopping TTS output mid-speech.
10. `test_case_10_missing_microphone`: Clean degradation when microphone is absent.
11. `test_case_11_missing_audio_output`: Clean degradation when speaker is absent.
12. `test_case_12_provider_replacement`: Dynamic swapping of STT/TTS providers.
13. `test_case_13_application_shutdown_while_voice_active`: Releasing streams during shutdown.
14. `test_case_14_text_fallback_when_voice_unavailable`: Uninterrupted text command execution.
