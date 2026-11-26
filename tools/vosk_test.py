#!/usr/bin/env python3
"""
vosk_test.py - check that Vosk speech-to-text works on the board, and how fast.

Listens on the default microphone (PipeWire resamples to 16 kHz mono),
prints words as they are recognized, and when you stop talking prints the
final text plus how long recognition took after you went quiet.

Run WITHOUT sudo (sudo bypasses PipeWire):

    source ~/porcupine_env/bin/activate
    python3 tools/vosk_test.py
    python3 tools/vosk_test.py /path/to/other/model
    
"""

import json
import os
import sys
import time

import pyaudio
from vosk import Model, KaldiRecognizer, SetLogLevel

DEFAULT_MODEL = os.path.expanduser("~/models/vosk-model-small-en-us-0.15")
RATE = 16000
FRAME = 4000            # 250 ms per read


def main():
    model_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
    if not os.path.isdir(model_path):
        print(f"Model not found: {model_path}")
        print("Download it first - see the instructions in the chat / SETUP.md.")
        return 1

    SetLogLevel(-1)     # silence Kaldi's internal logging
    t0 = time.time()
    model = Model(model_path)
    print(f"Model loaded in {time.time() - t0:.1f} s")

    rec = KaldiRecognizer(model, RATE)

    pa = pyaudio.PyAudio()
    try:
        stream = pa.open(rate=RATE, channels=1, format=pyaudio.paInt16,
                         input=True, frames_per_buffer=FRAME)
    except Exception as e:
        print(f"Could not open the microphone: {e}")
        print("Check: running without sudo? Default source is the MillSO mic?")
        pa.terminate()
        return 1

    print("\nListening. Say a command, e.g. 'what's the weather in Vancouver'.")
    print("Pause after each phrase. Ctrl+C to stop.\n")

    last_partial = ""
    last_change = time.time()

    try:
        while True:
            data = stream.read(FRAME, exception_on_overflow=False)

            if rec.AcceptWaveform(data):
                # Vosk decided the utterance ended (it detected silence).
                text = json.loads(rec.Result()).get("text", "")
                if text:
                    lag = time.time() - last_change
                    print(f"\r{' ' * 70}\r>>> {text}")
                    print(f"    (final result {lag:.2f} s after the words stopped changing)\n")
                last_partial = ""
            else:
                partial = json.loads(rec.PartialResult()).get("partial", "")
                if partial and partial != last_partial:
                    last_partial = partial
                    last_change = time.time()
                    print(f"\r... {partial[-66:]:<66}", end="", flush=True)

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        stream.close()
        pa.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())