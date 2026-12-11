import win32com.client
import pythoncom
import speech_recognition as sr
import os
import tempfile

def test_sapi_to_stt():
    pythoncom.CoInitialize()
    try:
        # Create SAPI SpVoice
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        
        # Create SpFileStream to write speech to a WAV file
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        temp_wav = os.path.join(tempfile.gettempdir(), "jarvis_test_speech.wav")
        
        # 3 = SSFMCreateForWrite
        stream.Open(temp_wav, 3)
        voice.AudioOutputStream = stream
        
        test_phrase = "open notepad"
        print(f"Synthesizing test phrase: '{test_phrase}' to WAV...")
        voice.Speak(test_phrase, 0)
        stream.Close()
        
        # Now test transcribing this WAV with speech_recognition
        print("Transcribing synthesized WAV with SpeechRecognition...")
        r = sr.Recognizer()
        with sr.AudioFile(temp_wav) as source:
            audio_data = r.record(source)
        
        transcript = r.recognize_google(audio_data)
        print(f"Recognized text: '{transcript}'")
        assert transcript.lower().strip() == "open notepad"
        print("SUCCESS! STT successfully transcribed speech accurately!")
        
        if os.path.exists(temp_wav):
            os.remove(temp_wav)
        return True
    finally:
        pythoncom.CoUninitialize()

if __name__ == "__main__":
    test_sapi_to_stt()
