"""Consistencia: erros graves recentes viram fatos obrigatorios no turno seguinte."""

import json
import sqlite3
import unittest

import consistency


class ConsistencyFeedbackTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            "CREATE TABLE consistency_checks ("
            "id INTEGER PRIMARY KEY, session_id INTEGER, turn INTEGER,"
            " ok INTEGER, severity TEXT, issues TEXT, summary TEXT,"
            " model TEXT, created_at REAL)"
        )

    def tearDown(self):
        self.conn.close()

    def _insert(self, turn, ok, severity, issues, summary=""):
        self.conn.execute(
            "INSERT INTO consistency_checks "
            "(session_id, turn, ok, severity, issues, summary, model, created_at)"
            " VALUES (1,?,?,?,?,?,'test',0)",
            (
                turn,
                1 if ok else 0,
                severity,
                json.dumps(issues, ensure_ascii=False),
                summary,
            ),
        )
        self.conn.commit()

    def test_high_severity_recent_issue_becomes_instruction(self):
        self._insert(
            4,
            False,
            "alta",
            [
                {
                    "tipo": "objeto",
                    "gravidade": "alta",
                    "descricao": "O jogador usa a chave que perdeu no capitulo 2.",
                    "evidencia": "sacou a chave",
                }
            ],
            "contradicao de posse",
        )
        block = consistency.feedback_block(self.conn, 1, current_turn=5)
        self.assertIn("CORRECOES DE CONTINUIDADE", block)
        self.assertIn("perdeu no capitulo 2", block)
        self.assertIn("sacou a chave", block)

    def test_issue_expires_after_turn_window(self):
        self._insert(
            2,
            False,
            "alta",
            [
                {
                    "tipo": "local",
                    "gravidade": "alta",
                    "descricao": "Local impossivel.",
                }
            ],
        )
        self.assertEqual(
            consistency.feedback_block(self.conn, 1, current_turn=20), ""
        )

    def test_latest_ok_check_clears_previous_issues(self):
        self._insert(
            5,
            False,
            "alta",
            [{"tipo": "x", "gravidade": "alta", "descricao": "Erro antigo."}],
        )
        self._insert(6, True, "baixa", [], "Tudo coerente.")
        self.assertEqual(
            consistency.feedback_block(self.conn, 1, current_turn=7), ""
        )

    def test_low_severity_is_ignored(self):
        self._insert(
            5,
            False,
            "baixa",
            [{"tipo": "detalhe", "gravidade": "baixa", "descricao": "Detalhe."}],
        )
        self.assertEqual(
            consistency.feedback_block(self.conn, 1, current_turn=6), ""
        )


if __name__ == "__main__":
    unittest.main()
