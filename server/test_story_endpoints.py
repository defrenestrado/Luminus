"""Rotas do diretor de cenas: /story, /story/scene (prepare/resolve)."""

import os
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

import db
import main
import offscreen
import world_voices


class StoryEndpointsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.old_db = db.DB_PATH
        self.old_planner = main.PLANNER_ENABLED
        self.old_guard = main.GUARD_ENABLED
        self.old_emb = main.embeddings.ENABLED
        self.old_off = offscreen.OFFSCREEN_EVERY
        self.old_voice = world_voices.VOICES_EVERY
        db.DB_PATH = self.tmp.name
        main.PLANNER_ENABLED = False
        main.GUARD_ENABLED = False
        main.embeddings.ENABLED = False
        offscreen.OFFSCREEN_EVERY = 9999
        world_voices.VOICES_EVERY = 9999
        db.init()
        conn = db.connect()
        now = time.time()
        cur = conn.execute(
            "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
            ("Loja", "", now),
        )
        wid = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO characters (kind, name, world_id, greeting, created_at)"
            " VALUES ('npc', ?, ?, ?, ?)",
            ("Lumi", wid, "", now),
        )
        cid = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO sessions (character_id, title, created_at, updated_at)"
            " VALUES (?,?,?,?)",
            (cid, "Teste", now, now),
        )
        self.sid = cur.lastrowid
        conn.commit()
        conn.close()

    def tearDown(self):
        db.DB_PATH = self.old_db
        main.PLANNER_ENABLED = self.old_planner
        main.GUARD_ENABLED = self.old_guard
        main.embeddings.ENABLED = self.old_emb
        offscreen.OFFSCREEN_EVERY = self.old_off
        world_voices.VOICES_EVERY = self.old_voice
        os.unlink(self.tmp.name)

    def test_fluxo_completo(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            r = client.get(f"/api/sessions/{self.sid}/story")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["state"]["cap"], 1)

            r = client.patch(
                f"/api/sessions/{self.sid}/story",
                json={"cap": 3, "conf": {"C": 3}, "trato": 0},
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["state"]["conf"]["C"], 3)

            r = client.get(f"/api/sessions/{self.sid}/story/scene")
            self.assertEqual(r.status_code, 200)
            preview = r.json()
            self.assertEqual(preview["scene_id"], "C1")
            self.assertEqual(preview["level"], 0)
            self.assertIn("CENA ESPECIAL", preview["block"])

            r = client.post(
                f"/api/sessions/{self.sid}/story/scene/prepare", json={}
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["active"]["scene"], "C1")
            self.assertIn("CENA EM CURSO", r.json()["block"])

            r = client.post(
                f"/api/sessions/{self.sid}/story/scene/resolve",
                json={"choice": "aceitar"},
            )
            self.assertEqual(r.status_code, 200)
            body = r.json()
            self.assertIn("transacao", body["state"]["flags"])
            self.assertIn("C1", body["state"]["used"])

            r = client.get(f"/api/sessions/{self.sid}/story/scene")
            self.assertNotEqual(r.json()["scene_id"], "C1")

    def test_resolve_sem_cena_ativa(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            r = client.post(
                f"/api/sessions/{self.sid}/story/scene/resolve", json={}
            )
            self.assertEqual(r.status_code, 409)


if __name__ == "__main__":
    unittest.main()
