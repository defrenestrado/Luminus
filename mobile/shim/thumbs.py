"""Sem Pillow no modo celular: miniaturas nao sao geradas."""


def ensure_thumb(path, *args, **kwargs):
    return path or ""


def __getattr__(name):
    def _noop(*args, **kwargs):
        return ""

    return _noop
