import pyaudio
import math
import struct

def test_microphone():
    p = pyaudio.PyAudio()
    try:
        default_in = p.get_default_input_device_info()
    except Exception as e:
        print(f"Error getting default input: {e}")
        p.terminate()
        return

    dev_idx = int(default_in['index'])
    dev_name = default_in['name']
    rate = 16000
    chunk = 1024

    print(f"Testing microphone: {dev_name} (index {dev_idx}) at {rate}Hz...")
    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=rate,
            input=True,
            input_device_index=dev_idx,
            frames_per_buffer=chunk
        )
    except Exception as e:
        print(f"Failed to open stream at 16000Hz: {e}. Trying 44100Hz...")
        rate = 44100
        stream = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=rate,
            input=True,
            input_device_index=dev_idx,
            frames_per_buffer=chunk
        )

    rms_values = []
    for _ in range(10):  # ~0.64s
        data = stream.read(chunk, exception_on_overflow=False)
        count = len(data) // 2
        shorts = struct.unpack(f"{count}h", data)
        sum_squares = sum(s ** 2 for s in shorts)
        rms = math.sqrt(sum_squares / count) if count > 0 else 0
        rms_values.append(rms)

    stream.stop_stream()
    stream.close()
    p.terminate()

    avg_rms = sum(rms_values) / len(rms_values)
    max_rms = max(rms_values)
    print(f"Capture success! Rate: {rate}Hz, Chunks read: {len(rms_values)}, Avg RMS: {avg_rms:.1f}, Max RMS: {max_rms:.1f}")

if __name__ == "__main__":
    test_microphone()
