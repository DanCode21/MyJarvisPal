#!/usr/bin/env python3
"""
wakeword_test.py to test and tune the openWakeWord wake word detector.

Shows a live confidence score so you can pick a sensible threshold,
and prints a line every time a detection fires.

    Commands:
    python3 tools/wakeword_test.py    # use default input device
    python3 tools/wakeword_test.py 2  # use PyAudio device index 2
"""

import os
import sys
import struct
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pyaudio
from Voice import wakeword


def list_devices(pa):
    print("\n--- input devices ---")
    default_in = None
    try:
        default_in = pa.get_default_input_device_info()["index"]
    except Exception:
        pass
    for i in range(pa.get_device_count()):
        d = pa.get_device_info_by_index(i)
        if d["maxInputChannels"] < 1:
            continue
        mark = "  <-- DEFAULT" if i == default_in else ""
        print(f"  [{i}] {d['name']}  "
              f"ch={d['maxInputChannels']} "
              f"rate={int(d['defaultSampleRate'])}{mark}")
    print("---------------------\n")
    return default_in


def bar(score, width=30):
    filled = int(max(0.0, min(1.0, score)) * width)
    return "#" * filled + "." * (width - filled)


def main():
    device_index = int(sys.argv[1]) if len(sys.argv) > 1 else None

    pa = pyaudio.PyAudio()
    default_in = list_devices(pa)
    if device_index is None:
        device_index = default_in

    rate = wakeword.engine.sample_rate
    frame = wakeword.engine.frame_length

    print(f"Opening device {device_index} at {rate} Hz, "
          f"{frame}-sample frames\n")

    try:
        stream = pa.open(
            rate=rate,
            channels=1,
            format=pyaudio.paInt16,
            input=True,
            frames_per_buffer=frame,
            input_device_index=device_index,
        )
    except Exception as e:
        print(f"FAILED to open stream: {e}\n")
        print("The mic is 48 kHz stereo only. If PyAudio cannot resample,")
        print("an ~/.asoundrc routing the default device through plughw")
        print("will fix it. Pick a device index from the list above first.")
        pa.terminate()
        return 1

    print('Say "Hey Jarvis". Ctrl+C to stop.')
    print(f"Threshold is {wakeword.THRESHOLD}. Watch the peak when you "
          f"speak vs when you are silent.\n")

    hits = 0
    peak_quiet = 0.0
    peak_spoken = 0.0
    n = 0

    try:
        while True:
            data = stream.read(frame, exception_on_overflow=False)
            pcm = struct.unpack_from("h" * frame, data)

            result = wakeword.detect_wake(pcm)
            score = wakeword.last_score
            n += 1

            if result >= 0:
                hits += 1
                peak_spoken = max(peak_spoken, score)
                print(f"\r  [{bar(score)}] {score:.3f}   "
                      f">>> DETECTED  (#{hits})          ")
            else:
                peak_quiet = max(peak_quiet, score)
                if n % 2 == 0:
                    print(f"\r  [{bar(score)}] {score:.3f}   "
                          f"hits={hits}        ", end="", flush=True)

    except KeyboardInterrupt:
        print("\n")
    finally:
        stream.close()
        pa.terminate()
        wakeword.cleanup()

    print("--- summary ---")
    print(f"frames processed : {n}")
    print(f"detections       : {hits}")
    print(f"highest score at detection : {peak_spoken:.3f}")
    print(f"highest score otherwise    : {peak_quiet:.3f}")
    print()
    if hits == 0:
        print("No detections. If the score never moved, check the mic with")
        print("tools/mic_test.py. If it rose but stayed under "
              f"{wakeword.THRESHOLD}, lower THRESHOLD in Voice/wakeword.py.")
    elif peak_quiet > 0.3:
        print("Background scores are high - consider raising THRESHOLD to")
        print("reduce false triggers.")
    else:
        print("Looks good. Set THRESHOLD between the two peaks above.")
    return 0


if __name__ == "__main__":
    sys.exit(main())