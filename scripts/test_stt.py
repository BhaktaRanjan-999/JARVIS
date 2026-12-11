import speech_recognition as sr
import io
import wave
import math
import struct

def test_stt_connection():
    print("Testing speech_recognition recognizer...")
    r = sr.Recognizer()
    
    # Generate 1 second of 440Hz beep (or synthetic silent/audio) to test recognize_google network connectivity
    sample_rate = 16000
    num_samples = sample_rate * 1
    # 1 second sine wave
    pcm_data = bytearray()
    for i in range(num_samples):
        val = int(3000 * math.sin(2 * math.pi * 440 * i / sample_rate))
        pcm_data.extend(struct.pack("<h", val))
    
    audio = sr.AudioData(bytes(pcm_data), sample_rate, 2)
    try:
        print("Testing recognize_google endpoint...")
        res = r.recognize_google(audio, show_all=True)
        print("recognize_google response:", res)
        print("Google STT endpoint reachable!")
    except sr.UnknownValueError:
        print("UnknownValueError (expected for a tone) - but network was reached!")
    except sr.RequestError as e:
        print("RequestError (network/API failed):", e)
    except Exception as e:
        print("Other error:", type(e), e)

if __name__ == "__main__":
    test_stt_connection()
