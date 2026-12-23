"""Telemetria da sessão: /report deriva KPIs de eventos/mensagens."""

import json
import os
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import db
import main
import offscreen
import world_voices


def _events(response):
    return [
        json.loads(line) for line in response.text.splitlines() if line.strip()
    ]


class SessionReportTest(unittest.TestCase):
    def test_report_counts_turns_rolls_and_regens(self):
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
        main.DISCOVERY_PORT = 5197
        main.PLANNER_ENABLED = False
        main.GUARD_ENABLED = False
        main.embeddings.ENABLED = False
        main.RESOLUTION_ENABLED = True
        offscreen.OFFSCREEN_EVERY = 9999
        world_voices.VOICES_EVERY = 9999

        async def fake_stream(*args, **kwargs):
            yield "O guarda olha para você e espera, sem dizer nada."

        async def fake_complete(*args, **kwargs):
            return "- Eu ataco o guarda\n- Eu recuo\n- Eu observo"

        try:
            with (
                mock.patch.object(main.llm, "stream_chat", fake_stream),
                mock.patch.object(main.llm, "complete", fake_complete),
            ):
                with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
                    wid = client.post(
                        "/api/worlds", json={"name": "Report", "description": ""}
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
                    self.assertTrue(
                        any(event.get("resolution") for event in _events(first))
                    )

                    report = client.get(f"/api/sessions/{sid}/report").json()
                    self.assertEqual(report["totals"]["turns"], 1)
                    self.assertEqual(report["totals"]["rolls"], 1)
                    self.assertEqual(report["totals"]["regens"], 0)
                    self.assertEqual(report["totals"]["contradictions"], 0)
                    self.assertEqual(report["totals"]["dice_rate"], 1.0)
                    self.assertFalse(report["kpis"]["turns_10plus"])
                    self.assertFalse(report["kpis"]["dice_15_35"])
                    self.assertTrue(report["kpis"]["no_contradictions"])
                    kinds = [event["kind"] for event in report["events"]]
                    self.assertIn("turn", kinds)
                    self.assertIn("roll", kinds)

                    messages = client.get(f"/api/sessions/{sid}/messages").json()
                    last_user = next(
                        message
                        for message in reversed(messages)
                        if message["role"] == "user"
                    )
                    client.post(
                        f"/api/sessions/{sid}/rewind",
                        json={"message_id": last_user["id"]},
                    )
                    client.post(f"/api/sessions/{sid}/chat", json={"regen": True})
                    report = client.get(f"/api/sessions/{sid}/report").json()
                    self.assertEqual(report["totals"]["regens"], 1)
                    self.assertEqual(report["totals"]["regen_rate"], 1.0)
                    self.assertFalse(report["kpis"]["regen_under_10"])

                    for index in range(9):
                        client.post(
                            f"/api/sessions/{sid}/chat",
                            json={"message": f"Eu ataco o guarda {index + 2}"},
                        )
                    report = client.get(f"/api/sessions/{sid}/report").json()
                    self.assertGreaterEqual(report["totals"]["turns"], 10)
                    self.assertTrue(report["kpis"]["turns_10plus"])
                    self.assertGreaterEqual(report["totals"]["rolls"], 10)

                    used = client.post(f"/api/sessions/{sid}/destiny")
                    self.assertEqual(used.status_code, 200)
                    report = client.get(f"/api/sessions/{sid}/report").json()
                    self.assertEqual(report["totals"]["destiny"], 1)
                    kinds = [event["kind"] for event in report["events"]]
                    self.assertIn("destiny", kinds)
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
