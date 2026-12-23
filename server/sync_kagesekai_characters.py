#!/usr/bin/env python3
"""Sincroniza o catálogo local com os personagens do KAGESEKAI (MCP).

Uso:
    .venv/bin/python sync_kagesekai_characters.py
    KAGESEKAI_ACCESS_TOKEN=... .venv/bin/python sync_kagesekai_characters.py

O token OAuth é lido, nesta ordem: ``--token``, ``KAGESEKAI_ACCESS_TOKEN`` ou
o cofre local do OpenCode (``~/.local/share/opencode/opencode.db``, credencial
``kagesekai``). O resultado é gravado em ``seeds/kagesekai/characters.json``,
o mesmo arquivo lido pela Luxile e pelo seed.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CATALOG = os.path.join(HERE, "seeds", "kagesekai", "characters.json")
OPENCODE_DB = os.path.expanduser("~/.local/share/opencode/opencode.db")
DEFAULT_URL = "https://mcp.kagesekai.ai/api/mcp"

# Campos úteis para a conversão; o resto (stats, mídia etc.) é descartado.
KEEP_FIELDS = (
    "characterId", "name", "summary", "description", "promptDescription",
    "exampleDialogue", "tags", "contentRating", "nsfw", "language",
    "visibility", "status", "cover", "gender", "ageGroup", "voices",
    "assignedVoices", "publishedAt", "updatedAt",
)


def _opencode_credential() -> dict:
    if not os.path.isfile(OPENCODE_DB):
        return {}
    try:
        conn = sqlite3.connect(OPENCODE_DB)
        row = conn.execute(
            "SELECT value FROM credential WHERE label='kagesekai' AND active=1"
        ).fetchone()
        conn.close()
        return json.loads(row[0]) if row else {}
    except Exception:  # noqa: BLE001
        return {}


def _token_and_url(token: str = "") -> tuple[str, str]:
    cred = _opencode_credential()
    url = DEFAULT_URL
    if isinstance(cred.get("metadata"), dict):
        url = cred["metadata"].get("serverUrl") or url
    value = token or os.environ.get("KAGESEKAI_ACCESS_TOKEN", "")
    if not value and cred:
        value = str(cred.get("access") or "")
        expires = int(cred.get("expires") or 0) / 1000.0
        if expires and expires < time.time() + 30:
            print(
                "[sync] token do OpenCode expirado; rodando via OpenCode ou use --token",
                file=sys.stderr,
            )
    if not value:
        raise SystemExit(
            "sem token: informe --token, KAGESEKAI_ACCESS_TOKEN ou autentique no OpenCode"
        )
    return value, url


def _parse_response(resp: httpx.Response):
    text = resp.text or ""
    for line in text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    return json.loads(text)


def _call(
    client: httpx.Client,
    url: str,
    headers: dict,
    name: str,
    arguments: dict,
    retries: int = 3,
):
    for attempt in range(retries + 1):
        resp = client.post(
            url,
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": int(time.time() * 1000) % 2_000_000_000,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
        )
        limit_hit = resp.status_code == 429 or "-32029" in (resp.text or "")[:300]
        if limit_hit and attempt < retries:
            print(
                "[sync] limite de chamadas do KAGESEKAI; aguardando 65s...",
                flush=True,
            )
            time.sleep(65)
            continue
        if resp.status_code >= 400:
            raise RuntimeError(f"MCP HTTP {resp.status_code}: {resp.text[:300]}")
        data = _parse_response(resp)
        if data.get("error"):
            raise RuntimeError(str(data["error"])[:300])
        break
    content = (data.get("result") or {}).get("content") or []
    for block in content:
        if block.get("type") == "text":
            try:
                return json.loads(block.get("text") or "{}")
            except json.JSONDecodeError:
                return {"text": block.get("text") or ""}
    return {}


def sync(catalog_path: str, token: str, url: str, only_missing: bool = False) -> dict:
    try:
        with open(catalog_path, encoding="utf-8") as fh:
            current = json.load(fh)
    except Exception:  # noqa: BLE001
        current = {}
    if not isinstance(current, dict):
        current = {}
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    with httpx.Client(timeout=45.0) as client:
        client.post(
            url,
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "luminus-sync", "version": "1.0"},
                },
            },
        )
        listed = []
        page = 1
        while True:
            data = _call(
                client,
                url,
                headers,
                "list_my_characters",
                {"page": page, "page_size": 50},
            )
            chars = data.get("characters") or []
            listed.extend(chars)
            total = int(data.get("total") or len(listed))
            if not chars or len(listed) >= total:
                break
            page += 1
        fetched = 0
        errors = 0
        for idx, item in enumerate(listed, 1):
            cid = item.get("characterId")
            if not cid:
                continue
            existing = current.get(cid)
            if only_missing and isinstance(existing, dict) and (
                existing.get("description") or existing.get("promptDescription")
            ):
                continue
            try:
                detail = _call(client, url, headers, "get_my_character", {"character_id": cid})
                record = detail.get("character") if isinstance(detail.get("character"), dict) else {}
                if not record:
                    raise RuntimeError("resposta sem character")
                record.setdefault("characterId", cid)
                merged = {k: record.get(k) for k in KEEP_FIELDS if k in record}
                current[cid] = merged
                fetched += 1
                if fetched % 10 == 0:
                    print(f"[sync] {fetched}/{len(listed)} personagens...", flush=True)
            except Exception as exc:  # noqa: BLE001
                errors += 1
                print(f"[sync] falhou {item.get('name')} ({cid}): {exc}", file=sys.stderr)
    tmp = catalog_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(current, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, catalog_path)
    return {
        "listed": len(listed),
        "fetched": fetched,
        "errors": errors,
        "catalog_total": len(current),
        "path": catalog_path,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", default=DEFAULT_CATALOG)
    ap.add_argument("--token", default="")
    ap.add_argument(
        "--only-missing",
        action="store_true",
        help="busca só personagens que ainda não estão no catálogo local",
    )
    args = ap.parse_args()
    token, url = _token_and_url(args.token)
    result = sync(args.catalog, token, url, only_missing=args.only_missing)
    print(
        f"[sync] {result['fetched']}/{result['listed']} atualizados, "
        f"{result['errors']} erro(s); catálogo com {result['catalog_total']} "
        f"personagens em {result['path']}"
    )


if __name__ == "__main__":
    main()
