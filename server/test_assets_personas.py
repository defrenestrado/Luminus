"""Assets, personas, publicação de história e custos (Onda 1)."""

import os
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

import db
import main
import offscreen
import world_voices


class AssetsPersonasTest(unittest.TestCase):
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
        cid = conn.execute(
            "INSERT INTO characters (kind, name, world_id, created_at)"
            " VALUES ('npc',?,?,?)",
            ("Lumi", wid, now),
        ).lastrowid
        self.world, self.cid = wid, cid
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

    def test_assets_crud_e_filtro(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            r = client.post(
                "/api/assets",
                json={
                    "kind": "image",
                    "role": "cover",
                    "path": "/art/fio_cover.jpg",
                    "prompt": "loja",
                    "seed": 7,
                    "character_id": self.cid,
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
            asset = r.json()
            self.assertEqual(asset["role"], "cover")

            r = client.get(f"/api/assets?character_id={self.cid}")
            self.assertEqual(len(r.json()), 1)
            r = client.get("/api/assets?story_id=999")
            self.assertEqual(r.json(), [])

            r = client.patch(
                f"/api/assets/{asset['id']}", json={"role": "avatar"}
            )
            self.assertEqual(r.json()["role"], "avatar")

            r = client.delete(f"/api/assets/{asset['id']}")
            self.assertEqual(r.json()["deleted"], asset["id"])
            self.assertEqual(client.get("/api/assets").json(), [])

    def test_personas_crud(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            r = client.post(
                "/api/personas",
                json={"name": "Afinador", "appearance": "jovem"},
            )
            self.assertEqual(r.status_code, 200, r.text)
            pid = r.json()["id"]
            r = client.put(
                f"/api/personas/{pid}",
                json={"name": "Afinador", "personality": "calmo"},
            )
            self.assertEqual(r.json()["personality"], "calmo")
            self.assertEqual(len(client.get("/api/personas").json()), 1)
            client.delete(f"/api/personas/{pid}")
            self.assertEqual(client.get("/api/personas").json(), [])

    def test_publish_e_story_id_na_sessao(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            r = client.post(
                "/api/stories",
                json={
                    "title": "O Fio Partido",
                    "cast_ids": [self.cid],
                    "default_character_id": self.cid,
                    "opening": "O martelo.",
                },
            )
            story = r.json()
            self.assertEqual(story["visibility"], "private")
            self.assertEqual(story["review_state"], "draft")

            r = client.post(
                f"/api/stories/{story['id']}/publish",
                json={"visibility": "public"},
            )
            self.assertEqual(r.json()["visibility"], "public")
            self.assertEqual(r.json()["review_state"], "published")

            r = client.post(f"/api/stories/{story['id']}/start", json={})
            sid = r.json()["id"]
            conn = db.connect()
            row = conn.execute(
                "SELECT story_id FROM sessions WHERE id=?", (sid,)
            ).fetchone()
            conn.close()
            self.assertEqual(row["story_id"], story["id"])

    def test_costs(self):
        with TestClient(main.app, headers={"x-admin-key": os.environ.get("LUMINUS_ADMIN_KEY", "")}) as client:
            r = client.get("/api/costs")
            self.assertEqual(r.status_code, 200)
            self.assertIn("balance", r.json())
            self.assertIn("art_cover", r.json())


if __name__ == "__main__":
    unittest.main()
