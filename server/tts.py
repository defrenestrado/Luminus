import gc
import hashlib
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import wave

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
VOICES_DIR = os.path.join(BASE, "voices")
CACHE_DIR = os.path.join(BASE, "tts_cache")
PIPER = os.path.join(BASE, ".venv", "bin", "piper")

KOKORO_DIR = os.path.join(BASE, "kokoro")
KOKORO_MODEL = os.path.join(KOKORO_DIR, "kokoro-v1.0.onnx")
KOKORO_VOICES_FILE = os.path.join(KOKORO_DIR, "voices-v1.0.bin")
KOKORO_PT_VOICES = ["pf_dora", "pm_alex", "pm_santa"]

XTTS_MODEL = os.environ.get("LUMINUS_XTTS_MODEL", "tts_models/multilingual/multi-dataset/xtts_v2")
XTTS_SPEAKER = os.environ.get("LUMINUS_XTTS_SPEAKER", "Ana Florence")

DEFAULT_VOICE = os.environ.get("LUMINUS_TTS_VOICE", "kokoro/pf_dora")
PIPER_LENGTH_SCALE = os.environ.get("LUMINUS_PIPER_LENGTH", "1.2")
KOKORO_SPEED = float(os.environ.get("LUMINUS_KOKORO_SPEED", "0.8"))
XTTS_SPEED = float(os.environ.get("LUMINUS_XTTS_SPEED", "0.8"))

# VoiceStudio (debpalash/VoiceStudio) roda como servico local separado na
# porta 3900 e expoe uma API compativel com ElevenLabs. Integramos por HTTP
# (sem copiar codigo AGPL para o Luminus): o backend "voicestudio" lista as
# vozes clonadas/ativas e sintetiza por voice_id.
VOICESTUDIO_URL = os.environ.get(
    "LUMINUS_VOICESTUDIO_URL", "http://127.0.0.1:3900"
).rstrip("/")
VOICESTUDIO_API_KEY = os.environ.get("LUMINUS_VOICESTUDIO_API_KEY", "")
VOICESTUDIO_FORMAT = os.environ.get("LUMINUS_VOICESTUDIO_FORMAT", "wav_24000")
VOICESTUDIO_LANGUAGE = os.environ.get("LUMINUS_VOICESTUDIO_LANGUAGE", "pt")
VOICESTUDIO_TIMEOUT = float(os.environ.get("LUMINUS_VOICESTUDIO_TIMEOUT", "240"))

# VoxCPM2 roda em servico local separado (GPU3, porta 3905) com o modelo
# carregado e sintetiza com a voz padrao ou perfis definidos em vox_voices.json.
VOXCPM_URL = os.environ.get(
    "LUMINUS_VOXCPM_URL", "http://127.0.0.1:3905"
).rstrip("/")
VOXCPM_TIMEOUT = float(os.environ.get("LUMINUS_VOXCPM_TIMEOUT", "600"))
VOXCPM_SPEED = float(os.environ.get("LUMINUS_VOXCPM_SPEED", "1.0"))
VOXCPM_POOL_FILE = os.environ.get(
    "LUMINUS_VOX_POOL_FILE", "/home/ledilson/tts_lab/vox_pool.json"
)
VOXCPM_POOL_HEALTH_TIMEOUT = float(
    os.environ.get("LUMINUS_VOX_POOL_HEALTH_TIMEOUT", "0.4")
)

os.makedirs(CACHE_DIR, exist_ok=True)

_kokoro = None
_kokoro_lock = threading.Lock()
_xtts = None
_xtts_lock = threading.RLock()
_cuda = None
_vs_lock = threading.Lock()
_vs_cache = {"at": 0.0, "voices": []}
_vx_lock = threading.Lock()
_vx_cache = {"at": 0.0, "voices": []}


def _cuda_ok():
    global _cuda
    if _cuda is None:
        try:
            import torch

            _cuda = bool(torch.cuda.is_available())
        except Exception:
            _cuda = False
    return _cuda


def _piper_voices():
    if not os.path.isdir(VOICES_DIR):
        return []
    return sorted(f[:-5] for f in os.listdir(VOICES_DIR) if f.endswith(".onnx"))


def _voicestudio_headers():
    headers = {"Accept": "application/json"}
    if VOICESTUDIO_API_KEY:
        headers["xi-api-key"] = VOICESTUDIO_API_KEY
    return headers


def _voicestudio_voices(force=False):
    """Lista voice_ids do VoiceStudio local (com cache curto de 30s)."""
    now = time.monotonic()
    with _vs_lock:
        if not force and now - _vs_cache.get("at", 0.0) < 30.0:
            return list(_vs_cache.get("voices") or [])
    out = []
    try:
        req = urllib.request.Request(
            f"{VOICESTUDIO_URL}/elevenlabs/v1/voices",
            headers=_voicestudio_headers(),
        )
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        rows = data.get("voices") if isinstance(data, dict) else data
        for item in rows or []:
            if isinstance(item, dict):
                vid = item.get("voice_id") or item.get("id") or item.get("name")
            else:
                vid = item
            if vid:
                out.append(str(vid))
    except Exception:
        out = []
    with _vs_lock:
        _vs_cache["at"] = now
        _vs_cache["voices"] = out
    return list(out)


def _voxcpm_voices(force=False):
    """Lista perfis de voz do servico VoxCPM2 local (cache curto)."""
    now = time.monotonic()
    with _vx_lock:
        if not force and now - _vx_cache.get("at", 0.0) < 30.0:
            return list(_vx_cache.get("voices") or [])
    out = []
    try:
        req = urllib.request.Request(
            f"{VOXCPM_URL}/voices", headers={"Accept": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        rows = data.get("voices") if isinstance(data, dict) else data
        for item in rows or []:
            if isinstance(item, dict):
                vid = item.get("id") or item.get("voice_id") or item.get("name")
            else:
                vid = item
            if vid:
                out.append(str(vid))
    except Exception:
        out = []
    with _vx_lock:
        _vx_cache["at"] = now
        _vx_cache["voices"] = out
    return list(out)


def available_voices():
    out = []
    if _cuda_ok():
        out.append(f"xtts/{XTTS_SPEAKER}")
    if os.path.isfile(KOKORO_MODEL) and os.path.isfile(KOKORO_VOICES_FILE):
        out += [f"kokoro/{v}" for v in KOKORO_PT_VOICES]
    out += [f"piper/{v}" for v in _piper_voices()]
    vx = _voxcpm_voices()
    if "default" not in vx:
        vx = ["default"] + vx
    out += [f"voxcpm/{v}" for v in vx]
    out += [f"voicestudio/{v}" for v in _voicestudio_voices()]
    return out


def _resolve(voice):
    v = (voice or DEFAULT_VOICE).strip()
    if "/" in v:
        backend, name = v.split("/", 1)
    elif v.startswith(("pf_", "pm_")):
        backend, name = "kokoro", v
    else:
        backend, name = "piper", v
    return backend, name


def _kokoro_instance():
    global _kokoro
    if _kokoro is None:
        with _kokoro_lock:
            if _kokoro is None:
                from kokoro_onnx import Kokoro

                _kokoro = Kokoro(KOKORO_MODEL, KOKORO_VOICES_FILE)
    return _kokoro


def _xtts_instance():
    global _xtts
    if _xtts is None:
        with _xtts_lock:
            if _xtts is None:
                from TTS.api import TTS

                dev = "cuda" if _cuda_ok() else "cpu"
                t = TTS(XTTS_MODEL)
                t.to(dev)
                _xtts = t
    return _xtts


def unload_xtts():
    """Libera a VRAM do XTTS para dar espaco a geracao de imagens/videos."""
    global _xtts
    with _xtts_lock:
        if _xtts is not None:
            _xtts = None
        gc.collect()
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
        except Exception:
            pass


def _wav_bytes(samples, sr):
    arr = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    pcm = (arr * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def _synth_kokoro(text, voice):
    if not (os.path.isfile(KOKORO_MODEL) and os.path.isfile(KOKORO_VOICES_FILE)):
        raise RuntimeError("kokoro nao instalado")
    name = voice if voice in KOKORO_PT_VOICES else "pf_dora"
    k = _kokoro_instance()
    samples, sr = k.create(text, voice=name, speed=KOKORO_SPEED, lang="pt")
    return _wav_bytes(samples, sr)


def _synth_xtts(text, speaker):
    if not _cuda_ok():
        raise RuntimeError("CUDA indisponivel para XTTS")
    t = _xtts_instance()
    sr = int(getattr(t.synthesizer, "output_sample_rate", 24000))
    try:
        wav = t.tts(text=text, speaker=speaker or XTTS_SPEAKER, language="pt", speed=XTTS_SPEED)
    except TypeError:
        wav = t.tts(text=text, speaker=speaker or XTTS_SPEAKER, language="pt")
    return _wav_bytes(wav, sr)


_vox_pool_rr_lock = threading.Lock()
_vox_pool_rr = 0


def _voxcpm_pool_urls():
    """URLs do worker fixo (GPU1) + extras oportunistas prontos no pool."""
    urls = []
    try:
        with open(VOXCPM_POOL_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        for worker in data.get("workers") or []:
            if not isinstance(worker, dict):
                continue
            if worker.get("state") != "ready":
                continue
            url = str(worker.get("url") or "").strip().rstrip("/")
            if url and url not in urls:
                urls.append(url)
    except Exception:
        pass
    if VOXCPM_URL not in urls:
        urls.append(VOXCPM_URL)
    return urls


def _voxcpm_health(url):
    try:
        with urllib.request.urlopen(
            f"{url}/health", timeout=VOXCPM_POOL_HEALTH_TIMEOUT
        ) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _voxcpm_post(url, payload):
    req = urllib.request.Request(
        f"{url}/tts",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "audio/wav"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=VOXCPM_TIMEOUT) as resp:
        data = resp.read()
        ctype = (resp.headers.get("Content-Type") or "").lower()
    if not data or len(data) < 100:
        raise RuntimeError("VoxCPM2 retornou audio vazio")
    if "audio" not in ctype and not data.startswith(b"RIFF"):
        raise RuntimeError(f"VoxCPM2 retornou resposta nao-audio ({ctype or '?'})")
    return data


def _synth_voxcpm(text, voice_id):
    global _vox_pool_rr
    vid = (voice_id or "default").strip() or "default"
    if len(text) > 4000:
        text = text[:4000]
    payload = {
        "text": text,
        "voice": vid,
        "speed": VOXCPM_SPEED,
    }
    urls = _voxcpm_pool_urls()
    free, busy = [], []
    for url in urls:
        info = _voxcpm_health(url)
        if not info or not info.get("ready"):
            continue
        if info.get("busy"):
            busy.append(url)
        else:
            free.append(url)
    order = free or busy or urls
    with _vox_pool_rr_lock:
        start = _vox_pool_rr
        _vox_pool_rr += 1
    if order:
        start %= len(order)
        order = order[start:] + order[:start]
    if VOXCPM_URL not in order:
        order.append(VOXCPM_URL)
    last_exc = None
    for url in order:
        try:
            return _voxcpm_post(url, payload)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if url != VOXCPM_URL:
                print(
                    f"[tts] worker Vox {url} falhou ({exc}); tentando outro",
                    flush=True,
                )
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("nenhum worker VoxCPM2 disponivel")


def _synth_voicestudio(text, voice_id):
    vid = (voice_id or "default").strip() or "default"
    if len(text) > 4000:
        text = text[:4000]
    params = urllib.parse.urlencode({"output_format": VOICESTUDIO_FORMAT})
    url = (
        f"{VOICESTUDIO_URL}/elevenlabs/v1/text-to-speech/"
        f"{urllib.parse.quote(vid, safe='')}?{params}"
    )
    payload = {"text": text, "model_id": "eleven_multilingual_v2"}
    if VOICESTUDIO_LANGUAGE:
        payload["language_code"] = VOICESTUDIO_LANGUAGE
    headers = {
        "Content-Type": "application/json",
        "Accept": "audio/wav",
    }
    if VOICESTUDIO_API_KEY:
        headers["xi-api-key"] = VOICESTUDIO_API_KEY
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=VOICESTUDIO_TIMEOUT) as resp:
        data = resp.read()
        ctype = (resp.headers.get("Content-Type") or "").lower()
    if not data or len(data) < 100:
        raise RuntimeError("VoiceStudio retornou audio vazio")
    if "audio" not in ctype and not data.startswith(b"RIFF"):
        raise RuntimeError(f"VoiceStudio retornou resposta nao-audio ({ctype or '?'})")
    return data


def _synth_piper(text, voice):
    name = os.path.basename((voice or "").strip())
    if name.endswith(".onnx"):
        name = name[:-5]
    path = os.path.join(VOICES_DIR, f"{name}.onnx")
    if not os.path.isfile(path):
        raise RuntimeError("voz nao encontrada")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        proc = subprocess.run(
            [PIPER, "-m", path, "-f", tmp_path, "--length-scale", PIPER_LENGTH_SCALE],
            input=text.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=180,
        )
        if proc.returncode != 0 or not os.path.isfile(tmp_path):
            raise RuntimeError(
                "piper falhou: " + (proc.stderr or b"").decode(errors="ignore")[-300:]
            )
        with open(tmp_path, "rb") as f:
            return f.read()
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _fallback(text):
    try:
        return _synth_kokoro(text, "pf_dora")
    except Exception:
        return _synth_piper(text, _piper_voices()[0] if _piper_voices() else "")


def synthesize(text: str, voice: str = "") -> bytes:
    text = (text or "").strip()
    if not text:
        raise ValueError("texto vazio")
    text = text[:6000]
    backend, name = _resolve(voice)
    extra = f"\nspeed={VOXCPM_SPEED}" if backend == "voxcpm" else ""
    key = hashlib.sha256(
        (backend + "/" + name + "\n" + text + extra).encode()
    ).hexdigest()
    out = os.path.join(CACHE_DIR, key + ".wav")
    if os.path.isfile(out) and os.path.getsize(out) > 44:
        with open(out, "rb") as f:
            return f.read()

    if backend == "voxcpm":
        try:
            data = _synth_voxcpm(text, name)
        except Exception as exc:
            print(f"[tts] voxcpm falhou ({exc}); usando fallback", flush=True)
            data = _fallback(text)
    elif backend == "xtts":
        try:
            with _xtts_lock:
                data = _synth_xtts(text, name)
        except Exception:
            data = _fallback(text)
    elif backend == "voicestudio":
        try:
            data = _synth_voicestudio(text, name)
        except Exception:
            data = _fallback(text)
    elif backend == "kokoro":
        try:
            data = _synth_kokoro(text, name)
        except Exception:
            data = _fallback(text)
    else:
        data = _synth_piper(text, name)

    with open(out, "wb") as f:
        f.write(data)
    return data
