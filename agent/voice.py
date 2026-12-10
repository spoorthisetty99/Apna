"""Speech to text: Sarvam Saaras (cloud, strong on Hinglish) first, local Whisper large-v3-turbo as the fallback.

STT_PROVIDER=sarvam (default) tries Sarvam and falls back to Whisper on no key, no internet or any error.
STT_PROVIDER=whisper uses only the local model.
"""
import io
import json
import os
import sqlite3
import threading
from contextlib import closing

import httpx

from agent.hub import ROOT  # also loads .env

PROVIDER = os.environ.get("STT_PROVIDER", "sarvam").lower()

SARVAM_URL = "https://api.sarvam.ai/speech-to-text"
SARVAM_MODEL = os.environ.get("SARVAM_STT_MODEL", "saaras:v4")
# translit = Roman script only ("do Maggi, ek doodh"), which is what the product aliases expect.
SARVAM_MODE = os.environ.get("SARVAM_STT_MODE", "translit")
SARVAM_LANGUAGE = os.environ.get("SARVAM_LANGUAGE", "unknown")  # "unknown" = auto-detect; or e.g. "hi-IN"

MODEL_NAME = os.environ.get("WHISPER_MODEL", "large-v3-turbo")
DEVICE = os.environ.get("WHISPER_DEVICE", "auto")  # "cuda", "cpu" or "auto"
LANGUAGE = os.environ.get("WHISPER_LANGUAGE") or None  # None = auto-detect
# Nudges Whisper to write Hinglish in Roman script, which is what the agent's aliases expect.
PROMPT = "Bhaiya, 2 Maggi, ek doodh, aur woh wala biscuit jo pichli baar liya tha. Udhaar kitna hai?"

_model = None
_lock = threading.Lock()


def _add_cuda_dlls():
    """Let Windows find the cuBLAS/cuDNN DLLs installed by the nvidia-*-cu12 pip packages."""
    import site
    import sys
    from pathlib import Path
    if sys.platform != "win32":
        return
    for base in site.getsitepackages():
        for bin_dir in Path(base, "nvidia").glob("*/bin"):
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"


_add_cuda_dlls()


# ---- Sarvam ---------------------------------------------------------------------------------------------------

def _keyterms() -> list[str]:
    """Words customers actually say (Roman-script aliases, then brands) to bias Sarvam. Its limit is 50."""
    db = os.environ.get("KIRANA_DB") or "data/kirana.db"
    db = db if os.path.isabs(db) else str(ROOT / db)
    try:
        with closing(sqlite3.connect(db)) as con:  # plain `with` leaves it open and locks the file
            pairs = con.execute("SELECT product_id, alias FROM aliases ORDER BY product_id, rowid").fetchall()
            brands = [r[0] for r in con.execute("SELECT DISTINCT brand FROM products")]
    except sqlite3.Error:
        return []
    by_product: dict[int, list[str]] = {}
    for pid, alias in pairs:
        if alias and alias.isascii():
            by_product.setdefault(pid, []).append(alias)
    # Round-robin so every product gets its main word in before any product gets a second one.
    aliases = [a for i in range(max(map(len, by_product.values()), default=0))
               for names in by_product.values() if i < len(names) for a in [names[i]]]
    terms: list[str] = []
    for t in aliases + brands:
        if t and t.isascii() and t.lower() not in {x.lower() for x in terms} and len(t) <= 64:
            terms.append(t)
    return terms[:50]


# Kiosk language -> (Sarvam mode, Sarvam language, Whisper language).
# Hinglish: Roman script ("do Maggi, ek doodh"); Hindi: Devanagari; English: plain English.
LANG_SETTINGS = {"hinglish": (SARVAM_MODE, SARVAM_LANGUAGE, LANGUAGE),
                 "hindi": ("transcribe", "hi-IN", "hi"),
                 "english": ("transcribe", "en-IN", "en")}


def _sarvam(audio: bytes, filename: str, content_type: str, lang: str = "hinglish") -> str:
    key = os.environ.get("SARVAM_API_KEY")
    if not key:
        raise RuntimeError("SARVAM_API_KEY is not set")
    mode, language, _ = LANG_SETTINGS.get(lang, LANG_SETTINGS["hinglish"])
    data = {"model": SARVAM_MODEL, "mode": mode, "language_code": language}
    terms = _keyterms()
    if terms:
        data["keyterms"] = json.dumps(terms)
    r = httpx.post(SARVAM_URL, headers={"api-subscription-key": key}, data=data,
                   files={"file": (filename, audio, content_type)}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"Sarvam HTTP {r.status_code}: {r.text[:200]}")
    return r.json()["transcript"].strip()


# ---- Whisper (local) ------------------------------------------------------------------------------------------

def _load(device: str):
    global _model
    with _lock:
        if _model is None or (device == "cpu" and _model.model.device != "cpu"):
            from faster_whisper import WhisperModel
            try:
                _model = WhisperModel(MODEL_NAME, device=device, compute_type="default")
            except Exception:  # no usable GPU: fall back to CPU
                _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
    return _model


def _run(model, audio: bytes, lang: str = "hinglish") -> str:
    language = LANG_SETTINGS.get(lang, LANG_SETTINGS["hinglish"])[2]
    segments, _ = model.transcribe(io.BytesIO(audio), language=language,
                                   initial_prompt=PROMPT if lang == "hinglish" else None,
                                   beam_size=5, vad_filter=True)
    return " ".join(s.text.strip() for s in segments).strip()


def _whisper(audio: bytes, lang: str = "hinglish") -> str:
    model = _load(DEVICE)
    try:
        return _run(model, audio, lang)
    except RuntimeError as e:
        # A GPU is present but its CUDA libraries (cuBLAS/cuDNN) are missing: only shows up at inference time.
        if model.model.device == "cpu" or not any(k in str(e).lower() for k in ("cuda", "cublas", "cudnn")):
            raise
        return _run(_load("cpu"), audio, lang)


def warm_up():
    """Load Whisper and run one silent clip so it is ready as the fallback. Errors are only logged."""
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\0" * 32000)
    try:
        _whisper(buf.getvalue())
        print(f"Whisper {MODEL_NAME} ready on {_model.model.device}.")
    except Exception as e:
        print(f"Whisper not ready: {e}")
    if PROVIDER == "sarvam":
        print("Speech to text: Sarvam " + ("enabled." if os.environ.get("SARVAM_API_KEY")
                                          else "has no SARVAM_API_KEY, so Whisper will be used."))


def transcribe(audio: bytes, filename: str = "speech.webm", content_type: str = "audio/webm",
               lang: str = "hinglish") -> dict:
    """Returns {"text": ..., "engine": "sarvam" | "whisper"}."""
    if PROVIDER == "sarvam":
        try:
            return {"text": _sarvam(audio, filename, content_type, lang), "engine": "sarvam"}
        except Exception as e:
            print(f"Sarvam speech to text failed, using Whisper: {e}")
    return {"text": _whisper(audio, lang), "engine": "whisper"}
