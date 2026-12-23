"""Capitulos: resumo da campanha para capitulos antigos e fallback sem LLM."""

import os
import tempfile
import time
import unittest
from unittest import mock

import db
import main


class CampaignSummaryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_path = db.DB_PATH
        db.DB_PATH = os.path.join(self.tmp.name, "test.db")
        db.init()

    def tearDown(self):
        db.DB_PATH = self.old_path
        self.tmp.cleanup()

    async def test_old_chapters_are_condensed_with_fallback(self):
        conn = db.connect()
        now = time.time()
        world = conn.execute(
            "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
            ("Mundo", "", now),
        ).lastrowid
        char = conn.execute(
            "INSERT INTO characters (kind, name, created_at, world_id) "
            "VALUES ('npc','Violeta',?,?)",
            (now, world),
        ).lastrowid
        sess = conn.execute(
            "INSERT INTO sessions (character_id, title, ledger, created_at, updated_at)"
            " VALUES (?,?,?,?,?)",
            (char, "Sessao", "{}", now, now),
        ).lastrowid
        for number in range(1, 11):
            conn.execute(
                "INSERT INTO chapters (session_id, number, summary, start_id, "
                "end_id, created_at) VALUES (?,?,?,?,?,?)",
                (sess, number, f"resumo do capitulo {number}", number, number, now),
            )
        conn.commit()
        # Sem LLM disponivel: usa o resumo deterministico de fallback.
        async def fail_complete(*args, **kwargs):
            raise RuntimeError("llm off")

        with mock.patch.object(main.llm, "complete", fail_complete):
            await main._update_campaign_summary(conn, sess)
        summary = conn.execute(
            "SELECT chapters_summary FROM sessions WHERE id=?", (sess,)
        ).fetchone()["chapters_summary"]
        self.assertIn("Cap. 1: resumo do capitulo 1", summary)
        # Capitulos dentro da janela recente (2..10) nao entram no resumo antigo.
        self.assertNotIn("Cap. 9:", summary)

        row = conn.execute(
            "SELECT * FROM sessions WHERE id=?", (sess,)
        ).fetchone()
        npc = main._char(conn, char)
        world_row = main._world(conn, world)
        context, _ = main.build_context(conn, row, npc, None, world_row)
        self.assertIn("RESUMO DA CAMPANHA", context[0]["content"])
        self.assertIn("capitulo 1", context[0]["content"])
        conn.close()


if __name__ == "__main__":
    unittest.main()
