"""Guarda anti-repeticao, corte de tamanho, memoria em grafo e economia."""

import os
import tempfile
import time
import unittest

import db
import knowledge
import main
import quality
import repetition


class RepetitionTest(unittest.TestCase):
    def test_detecta_frase_repetida_entre_respostas(self):
        a = "Ela engole em seco e olha para a mesa. O leiloeiro estende a mao."
        b = "O leiloeiro estende a mao de novo. Ela engole em seco."
        phrases = repetition.used_phrases([a, b])
        joined = " | ".join(phrases)
        self.assertIn("engole em seco", joined)
        self.assertIn("leiloeiro estende a mao", joined)

    def test_sem_repeticao_nao_gera_bloco(self):
        a = "Chove la fora. A lamparina pisca."
        b = "O gato dorme no balcao."
        self.assertEqual(repetition.used_phrases([a, b]), [])
        self.assertEqual(repetition.block([a, b]), "")


class TrimTest(unittest.TestCase):
    def test_corta_em_fim_de_frase(self):
        text = ". ".join(f"Frase numero {i}" for i in range(120)) + "."
        out = quality.trim_to_words(text, 50)
        self.assertLessEqual(len(out.split()), 52)
        self.assertTrue(out.endswith(".") or out.endswith("…"))

    def test_texto_curto_fica_igual(self):
        text = "Duas frases. Curtas."
        self.assertEqual(quality.trim_to_words(text, 50), text)

    def test_sem_pontuacao_corta_por_palavra(self):
        out = quality.trim_to_words(" ".join(["palavra"] * 500), 100)
        self.assertEqual(len(out.split()), 100)


class KnowledgeTest(unittest.TestCase):
    def test_parse(self):
        raw = (
            '{"facts": [{"entity": "Cinnamon", "fact": "Sabe o preco do lote",'
            ' "known_by": ["Cinnamon"]}, {"entity": "", "fact": "x"}]}'
        )
        facts = knowledge.parse_facts(raw)
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["entity"], "Cinnamon")
        self.assertEqual(facts[0]["known_by"], ["Cinnamon"])

    def test_save_deduplica(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        old = db.DB_PATH
        db.DB_PATH = tmp.name
        try:
            db.init()
            conn = db.connect()
            now = time.time()
            cid = conn.execute(
                "INSERT INTO characters (kind, name, created_at) VALUES ('npc',?,?)",
                ("Lumi", now),
            ).lastrowid
            sid = conn.execute(
                "INSERT INTO sessions (character_id, title, created_at, updated_at)"
                " VALUES (?,?,?,?)",
                (cid, "t", now, now),
            ).lastrowid
            facts = [{"entity": "Lumi", "fact": "veio do leilao", "known_by": []}]
            self.assertEqual(knowledge.save_facts(conn, sid, facts, 1), 1)
            self.assertEqual(knowledge.save_facts(conn, sid, facts, 2), 0)
            n = conn.execute(
                "SELECT count(*) FROM entity_facts WHERE session_id=?", (sid,)
            ).fetchone()[0]
            conn.close()
            self.assertEqual(n, 1)
        finally:
            db.DB_PATH = old
            os.unlink(tmp.name)


class StoryEconomyTest(unittest.TestCase):
    def test_story_block_mostra_economia(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        old = db.DB_PATH
        db.DB_PATH = tmp.name
        try:
            db.init()
            conn = db.connect()
            now = time.time()
            narr = (
                '{"rules": ["regra x"], "economy": {"caixa": 42, "divida": 90,'
                ' "parcela": 30, "preco_lote": 28}, "arcs": []}'
            )
            wid = conn.execute(
                "INSERT INTO worlds (name, created_at) VALUES (?,?)", ("W", now)
            ).lastrowid
            sid_story = conn.execute(
                "INSERT INTO stories (world_id, title, synopsis, narrative, created_at)"
                " VALUES (?,?,?,?,?)",
                (wid, "O Fio Partido", "sinopse", narr, now),
            ).lastrowid
            sess = {"story_id": sid_story}
            state = {"story": {"cap": 1, "caixa": 42, "divida": 90}}
            text = main._story_block(conn, sess, state)
            self.assertIn("ECONOMIA", text)
            self.assertIn("42", text)
            self.assertIn("28", text)
            conn.close()
        finally:
            db.DB_PATH = old
            os.unlink(tmp.name)


if __name__ == "__main__":
    unittest.main()
