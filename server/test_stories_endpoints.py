"""Rotas de histórias: criar, listar e iniciar sessão com elenco e abertura."""

import json
import os
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

import db
import main
import offscreen
import world_voices


class StoriesEndpointsTest(unittest.TestCase):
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
        wid = conn.execute(
            "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
            ("Gwang", "", now),
        ).lastrowid
        self.lumi = conn.execute(
            "INSERT INTO characters (kind, name, world_id, tagline, created_at)"
            " VALUES ('npc',?,?,?,?)",
            ("Lumi", wid, "Lepidora", now),
        ).lastrowid
        self.cin = conn.execute(
            "INSERT INTO characters (kind, name, world_id, tagline, created_at)"
            " VALUES ('npc',?,?,?,?)",
            ("Cinnamon", wid, "Leporine", now),
        ).lastrowid
        self.world = wid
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

    def test_criar_listar_e_iniciar(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            payload = {
                "world_id": self.world,
                "title": "O Fio Partido",
                "description": "Uma loja, duas compradas e uma dívida.",
                "rating": "18+",
                "tags": ["cultivo", "drama"],
                "opening": "O martelo do leiloeiro é de madeira barata.",
                "cast_ids": [self.lumi, self.cin],
                "cast_map": {"L": self.lumi, "C": self.cin},
                "default_character_id": self.lumi,
            }
            r = client.post("/api/stories", json=payload)
            self.assertEqual(r.status_code, 200, r.text)
            story = r.json()
            self.assertEqual(story["rating"], "18+")
            self.assertEqual(story["cast_map"]["L"], self.lumi)

            r = client.get("/api/stories")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(len(r.json()), 1)

            r = client.post(f"/api/stories/{story['id']}/start", json={})
            self.assertEqual(r.status_code, 200, r.text)
            sess = r.json()
            sid = sess["id"]

            r = client.get(f"/api/sessions/{sid}/messages")
            msgs = r.json()
            self.assertTrue(any("martelo" in m["content"] for m in msgs))

            r = client.get(f"/api/sessions/{sid}/story")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["state"]["cap"], 1)
            self.assertEqual(r.json()["state"]["bind"]["C"], self.cin)

            r = client.get(f"/api/sessions/{sid}/cast")
            names = {c["character"]["name"] for c in r.json()["cast"]}
            self.assertIn("Cinnamon", names)

    def test_start_sem_elenco_falha(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            r = client.post("/api/stories", json={"title": "Vazia"})
            sid = r.json()["id"]
            r = client.post(f"/api/stories/{sid}/start", json={})
            self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
