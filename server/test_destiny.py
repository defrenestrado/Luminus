"""Destino: 1 rerrolagem por capítulo, determinística e com as duas rolagens."""

import json
import os
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import db
import main
import offscreen
import resolution
import world_voices


def _events(response):
    return [
        json.loads(line) for line in response.text.splitlines() if line.strip()
    ]


def _receipt_from(events):
    return next(event["resolution"] for event in events if event.get("resolution"))


class RerollUnitTest(unittest.TestCase):
    def _receipt(self):
        return resolution.Receipt(
            intent="combate",
            label="Combate",
            dc=13,
            modifier=3,
            roll=7,
            total=10,
            outcome="falha",
            outcome_label="Falha",
            consequences="x",
            action="Eu ataco o guarda",
            seed="sessao:3:1:combate",
        )

    def test_reroll_is_deterministic_and_keeps_the_two_seeds(self):
        receipt = self._receipt()
        first = resolution.reroll(receipt, 2)
        second = resolution.reroll(receipt, 2)
        self.assertEqual(first.roll, second.roll)
        self.assertEqual(first.total, second.total)
        self.assertEqual(first.outcome, second.outcome)
        self.assertEqual(first.seed, second.seed)
        self.assertEqual(first.destiny_of, receipt.seed)
        self.assertNotEqual(first.seed, receipt.seed)
        self.assertEqual(first.modifier, receipt.modifier)
        self.assertEqual(first.dc, receipt.dc)
        self.assertEqual(first.action, receipt.action)

    def test_reroll_changes_seed_per_chapter(self):
        receipt = self._receipt()
        first = resolution.reroll(receipt, 1)
        second = resolution.reroll(receipt, 2)
        self.assertNotEqual(first.seed, second.seed)
        self.assertIn(":destino:1", first.seed)
        self.assertIn(":destino:2", second.seed)


class DestinyFlowTest(unittest.TestCase):
    def test_destiny_rerolls_once_per_chapter(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        old_db = db.DB_PATH
        old_port = main.DISCOVERY_PORT
        old_planner = main.PLANNER_ENABLED
        old_guard = main.GUARD_ENABLED
        old_emb = main.embeddings.ENABLED
        old_res = main.RESOLUTION_ENABLED
        old_off = offscreen.OFFSCREEN_EVERY
        old_voice = world_voices.VOICES_EVERY
        db.DB_PATH = tmp.name
        main.DISCOVERY_PORT = 5196
        main.PLANNER_ENABLED = False
        main.GUARD_ENABLED = False
        main.embeddings.ENABLED = False
        main.RESOLUTION_ENABLED = True
        offscreen.OFFSCREEN_EVERY = 9999
        world_voices.VOICES_EVERY = 9999

        async def fake_stream(*args, **kwargs):
            yield "O guarda cambaleia com o impacto."

        async def fake_complete(*args, **kwargs):
            return "- Eu ataco o guarda\n- Eu recuo\n- Eu observo"

        try:
            with (
                mock.patch.object(main.llm, "stream_chat", fake_stream),
                mock.patch.object(main.llm, "complete", fake_complete),
            ):
                with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
                    wid = client.post(
                        "/api/worlds", json={"name": "Destino", "description": ""}
                    ).json()["id"]
                    npc = client.post(
                        "/api/characters",
                        json={"kind": "npc", "name": "Mira", "world_id": wid},
                    ).json()
                    hero = client.post(
                        "/api/characters",
                        json={
                            "kind": "protagonist",
                            "name": "Ren",
                            "world_id": wid,
                            "attributes": {
                                "corpo": 14,
                                "mente": 10,
                                "presenca": 10,
                                "sorte": 10,
                            },
                        },
                    ).json()
                    sid = client.post(
                        "/api/sessions",
                        json={
                            "character_id": npc["id"],
                            "protagonist_id": hero["id"],
                        },
                    ).json()["id"]

                    first = client.post(
                        f"/api/sessions/{sid}/chat",
                        json={"message": "Eu ataco o guarda"},
                    )
                    self.assertEqual(first.status_code, 200)
                    original = _receipt_from(_events(first))

                    status = client.get(
                        f"/api/sessions/{sid}/chapter_status"
                    ).json()
                    self.assertTrue(status["destiny"]["available"])
                    self.assertEqual(status["destiny"]["chapter"], 1)

                    messages = client.get(f"/api/sessions/{sid}/messages").json()
                    last_user = next(
                        message
                        for message in reversed(messages)
                        if message["role"] == "user"
                    )

                    used = client.post(f"/api/sessions/{sid}/destiny")
                    self.assertEqual(used.status_code, 200)
                    used_data = used.json()
                    rerolled = used_data["resolution"]
                    self.assertEqual(rerolled["destiny_of"], original["seed"])
                    self.assertNotEqual(rerolled["seed"], original["seed"])
                    self.assertEqual(rerolled["modifier"], original["modifier"])
                    self.assertEqual(rerolled["dc"], original["dc"])
                    self.assertEqual(rerolled["action"], original["action"])
                    self.assertFalse(used_data["destiny"]["available"])

                    # O rewind apaga a resposta antiga; o regen usa a rerrolagem.
                    messages = client.get(f"/api/sessions/{sid}/messages").json()
                    self.assertEqual(messages[-1]["role"], "user")
                    regen = client.post(
                        f"/api/sessions/{sid}/chat", json={"regen": True}
                    )
                    self.assertEqual(regen.status_code, 200)
                    events = _events(regen)
                    self.assertEqual(
                        _receipt_from(events)["seed"], rerolled["seed"]
                    )
                    self.assertEqual(
                        events[-1]["resolution"]["roll"], rerolled["roll"]
                    )
                    after = client.get(f"/api/sessions/{sid}/messages").json()
                    self.assertEqual(
                        after[-1]["resolution"]["seed"], rerolled["seed"]
                    )

                    # Duas rolagens registradas no ledger.
                    conn = db.connect()
                    ledger = json.loads(
                        conn.execute(
                            "SELECT ledger FROM sessions WHERE id=?", (sid,)
                        ).fetchone()["ledger"]
                        or "{}"
                    )
                    conn.close()
                    self.assertTrue(ledger["destiny"]["used"])
                    rerolls = ledger["destiny"]["rerolls"]
                    self.assertEqual(len(rerolls), 1)
                    self.assertEqual(
                        rerolls[0]["original"]["roll"], original["roll"]
                    )
                    self.assertEqual(rerolls[0]["reroll"]["roll"], rerolled["roll"])

                    # Não dá para gastar duas vezes no mesmo capítulo.
                    again = client.post(f"/api/sessions/{sid}/destiny")
                    self.assertEqual(again.status_code, 409)

                    # Fechar o capítulo renova o Destino.
                    conn = db.connect()
                    conn.execute(
                        "INSERT INTO chapters (session_id, number, summary,"
                        " start_id, end_id, created_at) VALUES (?,?,?,?,?,?)",
                        (sid, 1, "Resumo", last_user["id"], last_user["id"], 0.0),
                    )
                    conn.commit()
                    conn.close()
                    status = client.get(
                        f"/api/sessions/{sid}/chapter_status"
                    ).json()
                    self.assertEqual(status["chapters"], 1)
                    self.assertTrue(status["destiny"]["available"])
                    self.assertEqual(status["destiny"]["chapter"], 2)

                    second = client.post(
                        f"/api/sessions/{sid}/chat",
                        json={"message": "Eu ataco o guarda de novo"},
                    )
                    self.assertEqual(second.status_code, 200)
                    second_receipt = _receipt_from(_events(second))
                    renewed = client.post(f"/api/sessions/{sid}/destiny")
                    self.assertEqual(renewed.status_code, 200)
                    self.assertIn(":destino:2", renewed.json()["resolution"]["seed"])
                    self.assertEqual(
                        renewed.json()["resolution"]["destiny_of"],
                        second_receipt["seed"],
                    )
        finally:
            db.DB_PATH = old_db
            main.DISCOVERY_PORT = old_port
            main.PLANNER_ENABLED = old_planner
            main.GUARD_ENABLED = old_guard
            main.embeddings.ENABLED = old_emb
            main.RESOLUTION_ENABLED = old_res
            offscreen.OFFSCREEN_EVERY = old_off
            world_voices.VOICES_EVERY = old_voice
            os.unlink(tmp.name)


if __name__ == "__main__":
    unittest.main()
