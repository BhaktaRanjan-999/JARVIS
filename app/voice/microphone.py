"""Hardware microphone capture and speaker output implementations for Windows."""

import math
import struct
import threading
import time
from typing import Any, Callable, List, Optional

from app.logging import get_logger
from app.voice.audio import AudioInput, AudioOutput

logger = get_logger("voice.microphone")


class MicrophoneUnavailableError(Exception):
    """Raised when no valid audio capture device can be accessed."""
    pass


class AudioDeviceError(Exception):
    """Raised when an audio stream encounters a hardware or permission error."""
    pass


class WindowsMicrophoneInput(AudioInput):
    """Microphone input abstraction utilizing PyAudio with safe fault recovery and clean shutdown."""

    def __init__(self, selected_device: Optional[str] = None, sample_rate: int = 16000, chunk_size: int = 1024):
        self._sample_rate = sample_rate
        self._chunk_size = chunk_size
        self._selected_device_name = selected_device
        self._active = False
        self._stream = None
        self._pyaudio_instance = None
        self._callback: Optional[Callable[[bytes], None]] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.RLock()

    def _get_pyaudio(self):
        with self._lock:
            if self._pyaudio_instance is None:
                try:
                    import pyaudio
                    self._pyaudio_instance = pyaudio.PyAudio()
                except Exception as e:
                    logger.warning(f"Could not initialize PyAudio: {e}", event="pyaudio_init_failed")
                    return None
            return self._pyaudio_instance

    def list_devices(self) -> List[str]:
        """Detect and enumerate available microphone capture devices."""
        p = self._get_pyaudio()
        if not p:
            return []

        devices = []
        try:
            count = p.get_device_count()
            for i in range(count):
                try:
                    info = p.get_device_info_by_index(i)
                    if info.get("maxInputChannels", 0) > 0:
                        name = info.get("name", f"Microphone {i}")
                        devices.append(name)
                except Exception:
                    continue
        except Exception as e:
            logger.warning(f"Error enumerating input devices: {e}", event="enum_mics_error")
        return devices

    def _resolve_device_index(self, p, target_name: Optional[str]) -> Optional[int]:
        if not target_name:
            try:
                default_info = p.get_default_input_device_info()
                return default_info.get("index")
            except Exception:
                pass

        count = p.get_device_count()
        for i in range(count):
            try:
                info = p.get_device_info_by_index(i)
                if info.get("maxInputChannels", 0) > 0:
                    name = info.get("name", "")
                    if target_name and target_name.lower() in name.lower():
                        return i
            except Exception:
                continue

        # Fallback to first available input device
        for i in range(count):
            try:
                info = p.get_device_info_by_index(i)
                if info.get("maxInputChannels", 0) > 0:
                    return i
            except Exception:
                continue

        return None

    def set_device(self, device_name: str) -> None:
        """Select preferred microphone by name."""
        self._selected_device_name = device_name
        logger.info(f"Microphone device selection set to '{device_name}'", event="mic_device_selected")

    def start_stream(self, callback: Callable[[bytes], None]) -> None:
        """Begin continuous streaming to callback in background thread."""
        with self._lock:
            if self._active:
                return

            p = self._get_pyaudio()
            if not p:
                raise MicrophoneUnavailableError("PyAudio system library unavailable.")

            dev_idx = self._resolve_device_index(p, self._selected_device_name)
            if dev_idx is None:
                raise MicrophoneUnavailableError("No microphone hardware found on system.")

            try:
                import pyaudio
                self._stream = p.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=self._sample_rate,
                    input=True,
                    input_device_index=dev_idx,
                    frames_per_buffer=self._chunk_size,
                )
            except Exception as e:
                msg = f"Failed to open microphone input stream on device {dev_idx}: {e}"
                logger.error(msg, event="mic_stream_open_error")
                raise AudioDeviceError(msg) from e

            self._active = True
            self._callback = callback
            self._stop_event.clear()

            self._worker_thread = threading.Thread(
                target=self._stream_loop,
                name="JARVIS-MicStream",
                daemon=True,
            )
            self._worker_thread.start()
            logger.info("Microphone stream started.", event="mic_stream_started")

    def _stream_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                with self._lock:
                    if not self._stream or not self._active:
                        break
                    chunk = self._stream.read(self._chunk_size, exception_on_overflow=False)
                if self._callback and chunk:
                    self._callback(chunk)
            except Exception as e:
                if not self._stop_event.is_set():
                    logger.warning(f"Error reading microphone chunk: {e}", event="mic_read_error")
                break

    def stop_stream(self) -> None:
        """Stop recording user speech cleanly without delay."""
        with self._lock:
            self._active = False
            self._stop_event.set()
            if self._stream:
                try:
                    self._stream.stop_stream()
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None

        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.0)
            self._worker_thread = None

        logger.info("Microphone stream stopped cleanly.", event="mic_stream_stopped")

    def read_chunk(self) -> bytes:
        """Synchronously read a single audio chunk from the device."""
        with self._lock:
            if not self._active or not self._stream:
                p = self._get_pyaudio()
                if not p:
                    return b"\x00" * (self._chunk_size * 2)

                dev_idx = self._resolve_device_index(p, self._selected_device_name)
                if dev_idx is None:
                    return b"\x00" * (self._chunk_size * 2)

                try:
                    import pyaudio
                    stream = p.open(
                        format=pyaudio.paInt16,
                        channels=1,
                        rate=self._sample_rate,
                        input=True,
                        input_device_index=dev_idx,
                        frames_per_buffer=self._chunk_size,
                    )
                    data = stream.read(self._chunk_size, exception_on_overflow=False)
                    stream.stop_stream()
                    stream.close()
                    return data
                except Exception as e:
                    logger.debug(f"Could not read chunk directly: {e}")
                    return b"\x00" * (self._chunk_size * 2)

            try:
                return self._stream.read(self._chunk_size, exception_on_overflow=False)
            except Exception as e:
                logger.debug(f"Synchronous chunk read error: {e}")
                return b"\x00" * (self._chunk_size * 2)

    def record_phrase(
        self,
        max_duration: float = 6.0,
        min_duration: float = 1.0,
        silence_timeout: float = 1.0,
        energy_threshold: float = 120.0,
        interrupt_check: Optional[Callable[[], bool]] = None,
    ) -> bytes:
        """Capture continuous user speech utterance with voice activity detection (VAD).

        Opens an input stream, monitors audio energy, captures speech until the user stops
        speaking (or maximum duration is reached), and immediately releases hardware handles.
        Never permanently persists audio recordings.
        """
        p = self._get_pyaudio()
        if not p:
            return self.read_chunk()

        dev_idx = self._resolve_device_index(p, self._selected_device_name)
        if dev_idx is None:
            return self.read_chunk()

        with self._lock:
            self._record_active = True

        try:
            import pyaudio
            stream = p.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self._sample_rate,
                input=True,
                input_device_index=dev_idx,
                frames_per_buffer=self._chunk_size,
            )
        except Exception as e:
            logger.warning(f"Could not open microphone for phrase recording: {e}")
            with self._lock:
                self._record_active = False
            return self.read_chunk()

        frames = []
        speech_detected = False
        consecutive_silent_chunks = 0
        chunk_duration = float(self._chunk_size) / float(self._sample_rate)
        silence_chunks_needed = max(5, int(silence_timeout / chunk_duration))
        max_chunks = int(max_duration / chunk_duration)
        min_chunks = int(min_duration / chunk_duration)

        try:
            for _ in range(max_chunks):
                if self._stop_event.is_set() or (interrupt_check and interrupt_check()):
                    break

                try:
                    data = stream.read(self._chunk_size, exception_on_overflow=False)
                except Exception:
                    break

                frames.append(data)

                # Compute RMS energy for 16-bit PCM
                sample_count = len(data) // 2
                if sample_count > 0:
                    shorts = struct.unpack(f"{sample_count}h", data)
                    rms = math.sqrt(sum(s * s for s in shorts) / sample_count)
                else:
                    rms = 0.0

                if rms > energy_threshold:
                    speech_detected = True
                    consecutive_silent_chunks = 0
                else:
                    if speech_detected:
                        consecutive_silent_chunks += 1
                        if consecutive_silent_chunks >= silence_chunks_needed and len(frames) >= min_chunks:
                            # User spoke and then paused - finished utterance
                            break
        finally:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                pass
            with self._lock:
                self._record_active = False

        return b"".join(frames) if frames else b""

    def is_active(self) -> bool:
        with self._lock:
            return self._active

    def release(self) -> None:
        """Release PyAudio subsystem and close all native microphone handles."""
        self.stop_stream()
        with self._lock:
            if getattr(self, "_record_active", False):
                time.sleep(0.08)
            if self._pyaudio_instance:
                try:
                    self._pyaudio_instance.terminate()
                except Exception:
                    pass
                self._pyaudio_instance = None
        logger.info("Microphone resources released during shutdown.", event="mic_released")


class WindowsAudioOutput(AudioOutput):
    """Audio speaker output abstraction with volume control and device selection."""

    def __init__(self, selected_device: Optional[str] = None):
        self._selected_device_name = selected_device
        self._volume = 1.0
        self._is_playing = False
        self._pyaudio_instance = None
        self._lock = threading.RLock()

    def _get_pyaudio(self):
        with self._lock:
            if self._pyaudio_instance is None:
                try:
                    import pyaudio
                    self._pyaudio_instance = pyaudio.PyAudio()
                except Exception:
                    return None
            return self._pyaudio_instance

    def list_devices(self) -> List[str]:
        """Detect and enumerate available speaker/output devices."""
        p = self._get_pyaudio()
        if not p:
            return ["Default System Speakers"]

        devices = []
        try:
            count = p.get_device_count()
            for i in range(count):
                try:
                    info = p.get_device_info_by_index(i)
                    if info.get("maxOutputChannels", 0) > 0:
                        name = info.get("name", f"Speaker {i}")
                        devices.append(name)
                except Exception:
                    continue
        except Exception:
            pass
        return devices or ["Default System Speakers"]

    def set_device(self, device_name: str) -> None:
        self._selected_device_name = device_name

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, volume))

    def play(self, audio_data: bytes) -> None:
        """Play audio buffer."""
        if not audio_data:
            return

        self._is_playing = True
        try:
            # Play via winsound if on Windows and wav header present
            if audio_data.startswith(b"RIFF"):
                import winsound
                winsound.PlaySound(audio_data, winsound.SND_MEMORY)
            else:
                p = self._get_pyaudio()
                if p:
                    import pyaudio
                    stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, output=True)
                    stream.write(audio_data)
                    stream.stop_stream()
                    stream.close()
        except Exception as e:
            logger.debug(f"Audio playback error: {e}")
        finally:
            self._is_playing = False

    def stop(self) -> None:
        self._is_playing = False
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass

    def is_playing(self) -> bool:
        return self._is_playing

    def release(self) -> None:
        with self._lock:
            if self._pyaudio_instance:
                try:
                    self._pyaudio_instance.terminate()
                except Exception:
                    pass
                self._pyaudio_instance = None
