"""Stub de TTS no modo celular (a voz e o TTS nativo do Android no app)."""

DEFAULT_VOICE = "android"


def available_voices():
    return []


def synthesize(text, voice=""):
    raise RuntimeError(
        "TTS do servidor indisponivel no modo celular; use o TTS do aparelho"
    )


def __getattr__(name):
    def _disabled(*args, **kwargs):
        raise RuntimeError("TTS indisponivel no modo celular")

    return _disabled
