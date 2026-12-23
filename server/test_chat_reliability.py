"""Confiabilidade do chat: idempotencia, orcamento, correcoes e continuacao."""

import json
import os
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

import main


class RequestKeyTest(unittest.TestCase):
    def test_same_action_same_key(self):
        self.assertEqual(
            main._chat_request_key(3, "Eu abro a porta"),
            main._chat_request_key(3, "Eu  abro a porta "),
        )

    def test_different_session_different_key(self):
        self.assertNotEqual(
            main._chat_request_key(3, "Eu abro a porta"),
            main._chat_request_key(4, "Eu abro a porta"),
        )

    def test_same_action_different_request_id_generates_new_key(self):
        self.assertNotEqual(
            main._chat_request_key(3, "Eu ataco de novo", "envio-1"),
            main._chat_request_key(3, "Eu ataco de novo", "envio-2"),
        )

    def test_same_request_id_is_a_retry(self):
        self.assertEqual(
            main._chat_request_key(3, "Eu ataco de novo", "envio-1"),
            main._chat_request_key(3, "Eu ataco de novo", "envio-1"),
        )


class BudgetNotesTest(unittest.TestCase):
    def test_receipt_survives_when_lore_exceeds_budget(self):
        receipt = (
            "## RESULTADO JA RESOLVIDO (motor; NAO reescreva o resultado)\n"
            "Teste de social: CD 12 | d20=4 + mod=0 = 4 -> Falha"
        )
        lore = "## LORE RELEVANTE\n" + ("contexto antigo " * 500)
        out = main._budget_notes([lore, receipt], 800)
        joined = "\n".join(out)
        self.assertIn("RESULTADO JA RESOLVIDO", joined)
        self.assertIn("Falha", joined)


class InsertMessageTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            "CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id INTEGER,"
            " role TEXT, content TEXT, created_at REAL)"
        )

    def tearDown(self):
        self.conn.close()

    def test_dedupes_consecutive_assistant_even_after_window(self):
        first = main._insert_message_once(self.conn, 1, "assistant", "A porta abre.")
        self.conn.execute(
            "UPDATE messages SET created_at=? WHERE id=?", (time.time() - 9000, first)
        )
        second = main._insert_message_once(self.conn, 1, "assistant", "A porta abre.")
        self.assertEqual(first, second)
        count = self.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        self.assertEqual(count, 1)


class ContradictionFixTest(unittest.IsolatedAsyncioTestCase):
    async def test_rewrite_when_prose_contradicts_receipt(self):
        fixed = "A porta nao abre; a tentativa falha e o som ecoa." * 3

        async def fake_complete(*args, **kwargs):
            return fixed

        receipt = {
            "action": "abro a porta",
            "intent": "movimento",
            "label": "movimento",
            "dc": 12,
            "modifier": 0,
            "roll": 3,
            "total": 3,
            "outcome": "falha",
            "outcome_label": "Falha",
            "consequences": "Voce nao consegue abrir.",
            "seed": "s:1:1:movimento",
        }
        with mock.patch.object(main.llm, "complete", fake_complete):
            out = await main._fix_contradiction(
                "Voce abre a porta com facilidade e sorri.",
                receipt,
                "prosa parece contradizer falha",
                None,
                {},
                "abro a porta",
            )
        self.assertEqual(out.strip(), fixed.strip())

    async def test_rewrite_failure_returns_empty(self):
        async def fail_complete(*args, **kwargs):
            raise RuntimeError("offline")

        with mock.patch.object(main.llm, "complete", fail_complete):
            out = await main._fix_contradiction(
                "texto suficientemente longo " * 5,
                {"outcome": "falha", "seed": "x"},
                "contradicao",
                None,
                {},
                "acao",
            )
        self.assertEqual(out, "")


class ReplaceLogTest(unittest.TestCase):
    def test_logs_before_and_after_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "replacements.jsonl")
            with mock.patch.dict(os.environ, {"LUMINUS_REPLACE_LOG": path}):
                main._log_text_replace(
                    7, 3, "texto antes", "texto depois", "quality_review"
                )
                main._log_text_replace(7, 3, "igual", "igual", "noop")
            with open(path, encoding="utf-8") as fh:
                rows = [json.loads(line) for line in fh if line.strip()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["before"], "texto antes")
        self.assertEqual(rows[0]["after"], "texto depois")
        self.assertEqual(rows[0]["reason"], "quality_review")
        self.assertIn("similarity", rows[0])


class ContinuationTest(unittest.TestCase):
    def test_detects_cut_sentence(self):
        self.assertTrue(main._looks_truncated("Ele para na porta e"))
        self.assertFalse(main._looks_truncated("Ele para na porta."))
        self.assertFalse(main._looks_truncated('Ele diz: "Vamos."'))

    def test_merge_removes_overlap(self):
        base = "Ele para na porta e"
        extra = "porta e olha para tras."
        self.assertEqual(
            main._merge_continuation(base, extra),
            " olha para tras.",
        )

    def test_merge_keeps_new_sentence(self):
        self.assertEqual(
            main._merge_continuation("Ele para.", "A chuva cai."),
            " A chuva cai.",
        )


if __name__ == "__main__":
    unittest.main()
