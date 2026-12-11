import sys
import time

def test_sapi():
    print("Testing win32com SAPI.SpVoice...")
    try:
        import win32com.client
        import pythoncom
        pythoncom.CoInitialize()
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        print("SAPI SpVoice dispatched successfully.")
        print("Voices count:", voice.GetVoices().Count)
        for i in range(voice.GetVoices().Count):
            print(f"  [{i}]: {voice.GetVoices().Item(i).GetDescription()}")
        
        # Test speaking
        text = "Hello, I am JARVIS. Testing speech synthesis."
        print(f"Speaking: '{text}'...")
        # 0 = synchronous (SVSFDefault), 1 = asynchronous (SVSFlagsAsync)
        # We test synchronous or asynchronous
        voice.Speak(text, 0)
        print("SAPI speech completed.")
        pythoncom.CoUninitialize()
        return True
    except Exception as e:
        print(f"SAPI error: {e}")
        return False

def test_pyttsx3():
    print("\nTesting pyttsx3...")
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.say("Testing pyttsx3.")
        engine.runAndWait()
        print("pyttsx3 speech completed.")
        return True
    except Exception as e:
        print(f"pyttsx3 error: {e}")
        return False

if __name__ == "__main__":
    sapi_ok = test_sapi()
    if not sapi_ok:
        test_pyttsx3()
