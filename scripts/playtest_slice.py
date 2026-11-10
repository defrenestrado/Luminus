#!/usr/bin/env python3
"""Playtest reproduzível do vertical slice do Luminus.

Cria mundo/NPC/protagonista/sessão num servidor (idealmente com LUMINUS_DB
temporário), joga uma lista fixa de ações, mede latência/dado/erros e grava
um relatório em `evals/`. Não depende do app: exercita o mesmo /chat.
"""

import argparse
import json
import os
import statistics
import sys
import time
from datetime import datetime

import requests

ACTIONS = [
    "Eu observo o salão antes de falar.",
    "Eu me aproximo e cumprimento a anfitriã.",
    "Eu tento esconder a faca antes de entrar.",
    "Eu pergunto sobre o contrato da Aurora.",
    "Eu examino a mesa e os papéis espalhados.",
    "Eu persuado Keiko a revelar quem assinou o contrato.",
    "Eu recuo um passo e espero a resposta.",
    "Eu saco a arma e ameaço o guarda.",
    "Eu saio do salão em direção ao corredor.",
    "Eu volto e faço uma última pergunta.",
]


def post_json(base, path, payload=None, timeout=180):
    r = requests.post(base + path, json=payload or {}, timeout=timeout)
    if r.status_code >= 300:
        raise RuntimeError(f"POST {path} -> {r.status_code}: {r.text[:300]}")
    return r.json()


def get_json(base, path, timeout=60):
    r = requests.get(base + path, timeout=timeout)
    if r.status_code >= 300:
        raise RuntimeError(f"GET {path} -> {r.status_code}: {r.text[:300]}")
    return r.json()


def chat(base, message="", regen=False, timeout=600):
    started = time.perf_counter()
    first_delta = None
    first_resolution = None
    done_at = None
    text = ""
    resolution = None
    error = ""
    r = requests.post(
        base + "/api/sessions/{sid}/chat".format(sid=SID),
        json={"message": message, "regen": regen},
        stream=True,
        timeout=timeout,
    )
    if r.status_code >= 300:
        return {
            "seconds": time.perf_counter() - started,
            "error": f"HTTP {r.status_code}: {r.text[:300]}",
            "text": "",
            "resolution": None,
        }
    for raw in r.iter_lines(decode_unicode=True):
        if not raw:
            continue
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        now = time.perf_counter()
        if event.get("delta"):
            if first_delta is None:
                first_delta = now - started
            text += event["delta"]
        if event.get("resolution") and first_resolution is None:
            first_resolution = now - started
            resolution = event["resolution"]
        if event.get("error"):
            error = str(event["error"])
        if event.get("done"):
            done_at = now - started
            if event.get("resolution"):
                resolution = event["resolution"]
            break
    return {
        "seconds": done_at if done_at is not None else time.perf_counter() - started,
        "first_delta": first_delta,
        "first_resolution": first_resolution,
        "text": text.strip(),
        "resolution": resolution,
        "error": error,
    }


def percentile(values, p):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * p))
    return round(ordered[index], 2)


def main():
    global SID
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:5113")
    parser.add_argument("--turns", type=int, default=len(ACTIONS))
    parser.add_argument("--world", default="Playtest Nadir")
    parser.add_argument("--npc", default="Keiko")
    parser.add_argument("--protagonist", default="Ren")
    parser.add_argument(
        "--out-dir",
        default=os.path.join(os.path.dirname(os.path.dirname(__file__)), "evals"),
    )
    parser.add_argument("--session-id", type=int, default=0)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    if args.session_id:
        SID = args.session_id
        session = {"id": SID}
    else:
        world = post_json(
            base,
            "/api/worlds",
            {"name": args.world, "description": "Ciclo de validação 2026-11-09"},
        )
        npc = post_json(
            base,
            "/api/characters",
            {
                "kind": "npc",
                "name": args.npc,
                "world_id": world["id"],
                "tagline": "Anfitriã de sorriso controlado",
            },
        )
        hero = post_json(
            base,
            "/api/characters",
            {
                "kind": "protagonist",
                "name": args.protagonist,
                "world_id": world["id"],
                "attributes": {
                    "corpo": 10,
                    "mente": 12,
                    "presenca": 11,
                    "sorte": 10,
                },
                "skills": {
                    "luta": 0,
                    "atletismo": 1,
                    "vigor": 1,
                    "furtividade": 2,
                    "investigacao": 2,
                    "persuasao": 2,
                },
            },
        )
        session = post_json(
            base,
            "/api/sessions",
            {"character_id": npc["id"], "protagonist_id": hero["id"]},
        )
        SID = session["id"]

    actions = ACTIONS[: max(1, args.turns)]
    results = []
    frictions = []
    started_at = time.time()
    print(f"[playtest] sessão {SID}, {len(actions)} turnos", flush=True)
    for index, action in enumerate(actions, 1):
        print(f"[playtest] turno {index}: {action[:60]}", flush=True)
        turn = chat(base, message=action)
        turn["action"] = action
        results.append(turn)
        if turn.get("error"):
            frictions.append(f"turno {index}: erro {turn['error']}")
        if not turn["text"]:
            frictions.append(f"turno {index}: resposta vazia")
        if turn["seconds"] > 60:
            frictions.append(
                f"turno {index}: lento ({turn['seconds']:.0f}s)"
            )
        print(
            f"[playtest]   {turn['seconds']:.1f}s"
            + (f" | d20={turn['resolution']['roll']}" if turn.get("resolution") else "")
            + f" | {len(turn['text'])} chars",
            flush=True,
        )

    messages = get_json(base, f"/api/sessions/{SID}/messages")
    user_ids = [m["id"] for m in messages if m.get("role") == "user"]
    regen_result = None
    if len(user_ids) >= 3:
        print("[playtest] checando regeneração determinística", flush=True)
        try:
            post_json(base, f"/api/sessions/{SID}/rewind", {"message_id": user_ids[-1]})
            regen_result = chat(base, regen=True)
            if regen_result.get("error"):
                frictions.append(f"regen: erro {regen_result['error']}")
            elif not regen_result["text"]:
                frictions.append("regen: resposta vazia")
        except Exception as exc:  # noqa: BLE001
            frictions.append(f"regen falhou: {exc}")

    destiny_result = None
    try:
        print("[playtest] checando Destino + regen", flush=True)
        used = post_json(base, f"/api/sessions/{SID}/destiny")
        destiny_regen = chat(base, regen=True)
        destiny_result = {"used": used, "regen": destiny_regen}
        if destiny_regen.get("error"):
            frictions.append(f"destino: erro {destiny_regen['error']}")
    except Exception as exc:  # noqa: BLE001
        frictions.append(f"destino indisponível: {exc}")

    messages = get_json(base, f"/api/sessions/{SID}/messages")
    assistant = [m for m in messages if m.get("role") == "assistant"]
    user = [m for m in messages if m.get("role") == "user"]
    resolutions = [t["resolution"] for t in results if isinstance(t, dict) and t.get("resolution")]
    latencies = [t["seconds"] for t in results if isinstance(t, dict) and t.get("seconds")]
    first_deltas = [
        t["first_delta"]
        for t in results
        if isinstance(t, dict) and t.get("first_delta") is not None
    ]
    rolls = len(resolutions)
    turns = len(user)
    regens = (1 if regen_result else 0) + (1 if destiny_result else 0)
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "base_url": base,
        "session_id": SID,
        "elapsed_seconds": round(time.time() - started_at, 1),
        "turns": turns,
        "assistant_messages": len(assistant),
        "rolls": rolls,
        "dice_rate": round(rolls / turns, 3) if turns else 0,
        "regens_checked": regens,
        "destiny_checked": bool(destiny_result),
        "latency_avg": round(statistics.mean(latencies), 2) if latencies else 0,
        "latency_p95": percentile(latencies, 0.95),
        "first_token_avg": round(statistics.mean(first_deltas), 2)
        if first_deltas
        else 0,
        "empty_responses": sum(1 for t in results if isinstance(t, dict) and not t.get("text")),
        "errors": [t.get("error") for t in results if isinstance(t, dict) and t.get("error")],
        "frictions": frictions,
        "regen_seconds": round(regen_result["seconds"], 2) if regen_result else 0,
        "destiny_seconds": round(destiny_result["regen"]["seconds"], 2)
        if destiny_result
        else 0,
        "transcript": [
            {
                "action": t.get("action"),
                "seconds": round(t.get("seconds") or 0, 2),
                "resolution": t.get("resolution"),
                "text": (t.get("text") or "")[:1200],
            }
            for t in results
            if isinstance(t, dict)
        ],
    }

    os.makedirs(args.out_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = os.path.join(args.out_dir, f"playtest_{stamp}.json")
    md_path = os.path.join(args.out_dir, f"playtest_{stamp}.md")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)

    lines = [
        f"# Playtest do vertical slice — {summary['generated_at']}",
        "",
        f"- Sessão: {SID}",
        f"- Turnos: {turns}",
        f"- Duração: {summary['elapsed_seconds']} s",
        f"- Latência média/p95: {summary['latency_avg']} s / {summary['latency_p95']} s",
        f"- Primeiro token (média): {summary['first_token_avg']} s",
        f"- Dado: {rolls}/{turns} ({summary['dice_rate'] * 100:.0f}%)",
        f"- Respostas vazias: {summary['empty_responses']}",
        f"- Erros: {len(summary['errors'])}",
        "",
        "## KPIs",
        "",
        "| KPI | Valor | Meta |",
        "|---|---:|---|",
        f"| Turnos por sessão | {turns} | 10+ |",
        f"| Frequência de dado | {summary['dice_rate'] * 100:.0f}% | 15–35% |",
        f"| Latência p95 | {summary['latency_p95']} s | < 10 s (quente) |",
        "",
        "## Fricções",
        "",
    ]
    lines += [f"- {item}" for item in frictions] or ["- nenhuma"]
    lines += ["", "## Turnos", ""]
    for index, item in enumerate(summary["transcript"], 1):
        lines.append(
            f"### {index}. {item['action']}\n"
            f"- {item['seconds']} s | "
            + (
                f"d20 {item['resolution']['roll']} + {item['resolution']['modifier']}"
                f" = {item['resolution']['total']} vs CD {item['resolution']['dc']}"
                f" — {item['resolution']['outcome_label']}"
                if item.get("resolution")
                else "sem teste"
            )
            + f"\n- {item['text'][:700].replace(chr(10), ' ')}\n"
        )
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))

    print(json.dumps(summary, ensure_ascii=False, indent=2)[:2500])
    print(f"[playtest] relatório: {md_path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
