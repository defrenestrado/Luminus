import json
import os
import tempfile
import time
import unittest

import db
import sync


class SyncPackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_path = db.DB_PATH
        self.phone_db = os.path.join(self.tmp.name, "phone.db")
        self.pc_db = os.path.join(self.tmp.name, "pc.db")
        db.DB_PATH = self.phone_db
        db.init()
        db.DB_PATH = self.pc_db
        db.init()
        self.art_dir = os.path.join(self.tmp.name, "art")
        os.makedirs(self.art_dir)
        with open(os.path.join(self.art_dir, "cover.jpg"), "wb") as fh:
            fh.write(b"fake-image")

    def tearDown(self):
        db.DB_PATH = self.old_path
        self.tmp.cleanup()

    def _seed_phone(self):
        conn = db.connect()
        now = time.time()
        world = conn.execute(
            "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
            ("Mundo Teste", "", now),
        ).lastrowid
        char = conn.execute(
            "INSERT INTO characters (kind, name, avatar, created_at, world_id) "
            "VALUES ('npc','Violeta','/art/cover.jpg',?,?)",
            (now, world),
        ).lastrowid
        story = conn.execute(
            "INSERT INTO stories (world_id, title, cover, cast_ids, "
            "default_character_id, created_at) VALUES (?,?,?,?,?,?)",
            (world, "Historia Teste", "/art/cover.jpg", json.dumps([char]), char, now),
        ).lastrowid
        sess = conn.execute(
            "INSERT INTO sessions (character_id, story_id, title, ledger, "
            "turn_count, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
            (char, story, "Sessao Teste", "{}", 1, now, now),
        ).lastrowid
        for i, text in enumerate(["ola", "resposta"]):
            conn.execute(
                "INSERT INTO messages (session_id, role, content, created_at) "
                "VALUES (?,?,?,?)",
                (sess, "user" if i == 0 else "assistant", text, now + i),
            )
        conn.commit()
        pack = sync.export_pack(conn, art_dir=self.art_dir)
        conn.close()
        return pack

    def test_export_import_roundtrip_and_media(self):
        db.DB_PATH = self.phone_db
        pack = self._seed_phone()
        db.DB_PATH = self.pc_db
        self.assertEqual(pack["counts"]["sessions"], 1)
        self.assertIn("/art/cover.jpg", pack["media"])
        self.assertEqual(len(pack["sessions"][0]["messages"]), 2)
        conn2 = db.connect()
        res = sync.import_pack(conn2, pack, origin="phone", on_conflict="branch")
        conn2.commit()
        self.assertEqual(res["sessions"], 1)
        self.assertEqual(res["messages"], 2)
        self.assertEqual(res["characters"], 1)
        self.assertEqual(res["stories"], 1)
        # Reimportar o mesmo pacote nao duplica nada.
        res2 = sync.import_pack(conn2, pack, origin="phone", on_conflict="branch")
        self.assertEqual(res2["sessions"], 0)
        self.assertEqual(res2["messages"], 0)
        self.assertEqual(res2["branches"], [])
        # Imagem referenciada preservada.
        self.assertEqual(
            conn2.execute("SELECT avatar FROM characters").fetchone()["avatar"],
            "/art/cover.jpg",
        )
        conn2.close()

    def test_fast_forward_and_branch_conflict(self):
        db.DB_PATH = self.phone_db
        pack = self._seed_phone()
        db.DB_PATH = self.pc_db
        conn = db.connect()
        res = sync.import_pack(conn, pack, origin="phone", on_conflict="branch")
        conn.commit()
        self.assertEqual(res["sessions"], 1)
        pc_sid = conn.execute("SELECT id FROM sessions").fetchone()["id"]

        # Celular avanca; PC parado -> fast-forward.
        db.DB_PATH = self.phone_db
        conn_phone = db.connect()
        sid_phone = conn_phone.execute("SELECT id FROM sessions").fetchone()["id"]
        conn_phone.execute(
            "INSERT INTO messages (session_id, role, content, created_at, sync_id) "
            "SELECT session_id, 'user', 'nova acao', ?, ? FROM messages LIMIT 1",
            (time.time(), "phone-msg-3"),
        )
        conn_phone.execute("UPDATE sessions SET turn_count=turn_count+1")
        conn_phone.commit()
        pack2 = sync.export_pack(conn_phone, art_dir=self.art_dir)
        conn_phone.close()
        db.DB_PATH = self.pc_db
        res2 = sync.import_pack(conn, pack2, origin="phone", on_conflict="branch")
        conn.commit()
        self.assertEqual(res2["messages"], 1)
        self.assertIn(pc_sid, res2["updated_sessions"])
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) AS c FROM messages WHERE session_id=?", (pc_sid,)
            ).fetchone()["c"],
            3,
        )

        # PC avanca e celular tambem (divergencia) -> cria branch no PC.
        conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at, sync_id) "
            "VALUES (?, 'user', 'acao do PC', ?, 'pc-msg-4')",
            (pc_sid, time.time()),
        )
        conn.commit()
        db.DB_PATH = self.phone_db
        conn_phone = db.connect()
        # O celular nao recebeu pc-msg-4; avancou com outro conteudo.
        conn_phone.execute(
            "UPDATE messages SET sync_id='phone-msg-3' WHERE content='nova acao'"
        )
        conn_phone.execute(
            "INSERT INTO messages (session_id, role, content, created_at, sync_id) "
            "VALUES (?, 'user', 'acao do celular', ?, 'phone-msg-4')",
            (sid_phone, time.time()),
        )
        conn_phone.commit()
        pack3 = sync.export_pack(conn_phone, art_dir=self.art_dir)
        conn_phone.close()
        db.DB_PATH = self.pc_db
        res3 = sync.import_pack(conn, pack3, origin="phone", on_conflict="branch")
        conn.commit()
        self.assertEqual(len(res3["branches"]), 1)
        self.assertTrue(res3["rekey"])
        branch = res3["branches"][0]
        self.assertEqual(branch["local_session_id"], pc_sid)
        self.assertIn("ramificacao", branch["title"])
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) AS c FROM sessions WHERE parent_id=?", (pc_sid,)
            ).fetchone()["c"],
            1,
        )
        # Sessao original do PC permanece intacta.
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) AS c FROM messages WHERE session_id=? AND "
                "content='acao do PC'",
                (pc_sid,),
            ).fetchone()["c"],
            1,
        )
        conn.close()


if __name__ == "__main__":
    unittest.main()
