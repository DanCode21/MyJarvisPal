# Voice/wakeword.py
# Wake word detection using openWakeWord.
#
# Replaces the previous Porcupine implementation. Picovoice moved to
# enterprise-only accounts and no longer issues AccessKeys to individuals,
# so the old key could not be renewed. openWakeWord runs entirely
# on-device: no key, no account, no network call at startup.
#
# Public contract is unchanged from the Porcupine version:
#     engine.sample_rate   -> int
#     engine.frame_length  -> int
#     detect_wake(pcm)     -> int   (>= 0 means detected, -1 means not)
#     cleanup()            -> None
#
# Works with openwakeword 0.4.x and with later releases. 0.4.x takes
# filesystem paths via `wakeword_model_paths`; newer versions accept bare
# model names via `wakeword_models`. _load_model() handles both.

import os
import time

import numpy as np
import openwakeword
from openwakeword.model import Model

# openWakeWord ships a pretrained "hey jarvis" model, so the wake phrase
# is identical to what the Porcupine .ppn was trained on.
MODEL_NAME = "hey_jarvis"

SAMPLE_RATE = 16000
FRAME_LENGTH = 1280      # 80 ms. openWakeWord's recommended chunk size.
                         # Porcupine used 512; the loop just reads bigger
                         # chunks now, about 12.5 iterations/sec.

THRESHOLD = 0.5          # score above this counts as a detection
COOLDOWN_SEC = 2.0       # suppress repeat fires from one utterance

# Last score seen, exposed for threshold tuning (tools/wakeword_test.py)
last_score = 0.0

_last_detection = 0.0


class _Engine:
    """Stands in for the old Porcupine handle.

    main.py reads .sample_rate and .frame_length off this to size the
    PyAudio stream, so the attribute names are kept.
    """
    sample_rate = SAMPLE_RATE
    frame_length = FRAME_LENGTH


engine = _Engine()
porcupine = engine          # alias so existing imports keep working


def _find_model_file():
    """Resolve the pretrained model to a path on disk.

    0.4.x requires a real path and names its files with a version suffix
    (hey_jarvis_v0.1.onnx), so a plain name lookup misses. The package
    exposes a name -> path dict: `models` in 0.4.x, `MODELS` in later
    releases. Fall back to globbing the resources directory.

    .onnx is preferred because tflite_runtime has no Python 3.13 aarch64
    wheel, and 0.4.x is ONNX-only anyway.
    """
    for attr in ("models", "MODELS"):
        table = getattr(openwakeword, attr, None)
        if isinstance(table, dict) and MODEL_NAME in table:
            entry = table[MODEL_NAME]
            path = entry.get("model_path") if isinstance(entry, dict) else entry
            if path and os.path.exists(path):
                return path

    base = os.path.dirname(os.path.abspath(openwakeword.__file__))
    for directory in (os.path.join(base, "resources", "models"),
                      os.path.join(base, "resources"),
                      base):
        if not os.path.isdir(directory):
            continue
        for ext in (".onnx", ".tflite"):
            # exact name first, then any version-suffixed variant
            exact = os.path.join(directory, MODEL_NAME + ext)
            if os.path.exists(exact):
                return exact
            matches = sorted(f for f in os.listdir(directory)
                             if f.startswith(MODEL_NAME) and f.endswith(ext))
            if matches:
                return os.path.join(directory, matches[-1])
    return None


def _try_download():
    """Fetch pretrained models. Only exists in openwakeword >= 0.5."""
    download = getattr(openwakeword.utils, "download_models", None)
    if download is None:
        return False
    print("[wakeword] downloading pretrained models...")
    try:
        download([MODEL_NAME])
    except TypeError:
        download()          # older signature takes no arguments
    return True


def _load_model():
    model_path = _find_model_file()

    if model_path is None and _try_download():
        model_path = _find_model_file()

    # 0.4.x needs a path; newer versions accept the bare name too.
    target = model_path if model_path else MODEL_NAME

    errors = []
    for kwarg in ("wakeword_model_paths", "wakeword_models"):
        try:
            model = Model(**{kwarg: [target]})
            print(f"[wakeword] loaded via {kwarg}="
                  f"{os.path.basename(target)}")
            return model
        except TypeError as e:
            # Wrong kwarg for this version: it falls through to **kwargs
            # and lands on AudioFeatures. Try the other name.
            errors.append(f"{kwarg}: {e}")
        except Exception as e:
            errors.append(f"{kwarg}: {type(e).__name__}: {e}")

    raise RuntimeError(
        "Could not load the openWakeWord model.\n"
        + "\n".join(f"  {e}" for e in errors)
        + f"\n\nLooked for '{MODEL_NAME}.onnx' under "
        + os.path.dirname(os.path.abspath(openwakeword.__file__))
        + "\nIf the model files are missing, download them from "
          "https://github.com/dscripka/openWakeWord/releases "
          "and place the .onnx files in resources/models/."
    )


_model = _load_model()
print(f"[wakeword] ready: '{MODEL_NAME}' @ {SAMPLE_RATE} Hz, "
      f"{FRAME_LENGTH}-sample frames, threshold {THRESHOLD}")


def detect_wake(pcm):
    """Feed one frame of audio. Returns 0 on detection, -1 otherwise.

    pcm: a sequence of signed 16-bit samples, FRAME_LENGTH of them,
         as produced by struct.unpack_from("h" * n, data).

    Returns int to match Porcupine's keyword-index convention, so the
    existing `if detect_wake(pcm) >= 0:` in main.py is unchanged.
    """
    global last_score, _last_detection

    frame = np.asarray(pcm, dtype=np.int16)
    scores = _model.predict(frame)

    # predict() returns {model_name: score}. Only one model is loaded,
    # but take the max so this still behaves if more are added.
    last_score = max(scores.values()) if scores else 0.0

    if last_score < THRESHOLD:
        return -1

    # openWakeWord scores every frame independently, so one spoken
    # phrase can cross the threshold several frames running. Porcupine
    # fired once per utterance; suppress repeats to match that.
    now = time.time()
    if now - _last_detection < COOLDOWN_SEC:
        return -1

    _last_detection = now
    return 0


def reset():
    """Clear internal audio buffers. Call after handling a command so
    speech from the previous interaction cannot trigger the next one."""
    try:
        _model.reset()
    except AttributeError:
        pass


def cleanup():
    """Release the model. Mirrors the old porcupine.delete() call."""
    global _model
    _model = None