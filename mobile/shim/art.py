"""Stub de arte no modo celular: geracao desligada; imagens locais em /art."""

import os

ART_DIR = os.environ.get("LUMINUS_ART_DIR") or os.path.join(os.getcwd(), "art")


class ArtError(Exception):
    pass


def ensure_dir():
    try:
        os.makedirs(ART_DIR, exist_ok=True)
    except OSError:
        pass


def status():
    return {
        "provider": "off",
        "ok": False,
        "available": False,
        "mobile": True,
        "detail": "geracao de imagens/video desabilitada no modo celular",
    }


def gallery(limit=40):
    ensure_dir()
    items = []
    try:
        names = sorted(
            (n for n in os.listdir(ART_DIR) if not n.startswith(".")),
            key=lambda n: os.path.getmtime(os.path.join(ART_DIR, n)),
            reverse=True,
        )
        for name in names[: max(1, int(limit))]:
            path = os.path.join(ART_DIR, name)
            if not os.path.isfile(path):
                continue
            items.append(
                {
                    "kind": "image",
                    "role": "scene",
                    "path": f"/art/{name}",
                    "thumb": f"/art/{name}",
                    "prompt": "",
                    "seed": 0,
                    "character_id": None,
                    "story_id": None,
                    "session_id": None,
                    "created_at": os.path.getmtime(path),
                    "name": name,
                }
            )
    except OSError:
        pass
    return items


def __getattr__(name):
    def _disabled(*args, **kwargs):
        raise ArtError("Funcao de arte indisponivel no modo celular")

    return _disabled
