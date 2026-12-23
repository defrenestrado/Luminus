"""Miniaturas de assets: evita baixar imagens inteiras na galeria."""

from __future__ import annotations

import os

from PIL import Image

ART_DIR = os.environ.get(
    "LUMINUS_ART_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "art")
)
THUMB_DIR = os.path.join(ART_DIR, "thumbs")
THUMB_SIZE = int(os.environ.get("LUMINUS_THUMB_SIZE", "360"))


def ensure_dir() -> None:
    os.makedirs(THUMB_DIR, exist_ok=True)


def _local_path(path: str) -> str | None:
    """Converte '/art/foo.jpg' no caminho real; ignora URLs externas."""
    value = (path or "").strip()
    if not value.startswith("/art/"):
        return None
    real = os.path.join(ART_DIR, value[len("/art/") :])
    return real if os.path.isfile(real) else None


def ensure_thumb(path: str, size: int | None = None) -> str:
    """Devolve o caminho da miniatura (ou o original se não for local)."""
    real = _local_path(path)
    if not real:
        return path
    size = int(size or THUMB_SIZE)
    ensure_dir()
    base = os.path.splitext(os.path.basename(real))[0]
    name = f"{base}_{size}.jpg"
    target = os.path.join(THUMB_DIR, name)
    if os.path.isfile(target) and os.path.getmtime(target) >= os.path.getmtime(real):
        return f"/art/thumbs/{name}"
    try:
        with Image.open(real) as im:
            im = im.convert("RGB")
            w, h = im.size
            if w <= size and h <= size:
                im.save(target, quality=82, optimize=True)
            else:
                scale = size / max(w, h)
                im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
                im.save(target, quality=82, optimize=True)
        return f"/art/thumbs/{name}"
    except Exception:
        return path
