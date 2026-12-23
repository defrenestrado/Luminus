"""Conversão de personagens do KAGESEKAI na Luxile (NPC narrativo ou jogador)."""

import json
import os
import tempfile
import time
import unittest

import assistant
import db
import kagesekai


HELDERIC = {
    "characterId": "ks_helderic",
    "name": "Helderic Ravenor",
    "summary": "Herdeiro de Ravenor, mago de Vento e espadachim arcano.",
    "description": (
        "**Nome:** Helderic Ravenor\n\n"
        "**Aparência**\nCabelos brancos e olhos violeta, cicatriz na sobrancelha.\n\n"
        "**Personalidade**\nFrio, contido e paciente."
    ),
    "promptDescription": (
        "**Aparência**\nCabelos brancos e olhos violeta, cicatriz na sobrancelha.\n\n"
        "**Personalidade**\nFrio, contido e paciente.\n\n"
        "**Passado**\nHerdeiro exilado de Ravenor.\n\n"
        "**Como ele fala**\nBaixa, lenta e seca.\n\n"
        "**Medos**\nPerder o controle do vento.\n\n"
        "**Segredos**\nAlgo dorme sob Eryndor."
    ),
    "exampleDialogue": "\"Não ergo a voz duas vezes.\"",
    "tags": ["fantasy", "mago"],
    "contentRating": "sfw",
    "nsfw": False,
    "visibility": "private",
    "status": "approved",
    "cover": "https://media.kagesekai.ai/test/cover.webp",
}

ANSELMO_A = {
    "characterId": "ks_ans_a",
    "name": "Anselmo",
    "summary": "Vigário de um mundo.",
    "description": "Um vigário magro.",
    "promptDescription": "**Aparência**\nMagro, manto sujo.",
    "tags": ["clero"],
}

ANSELMO_B = {
    "characterId": "ks_ans_b",
    "name": "Anselmo",
    "summary": "Outro Anselmo.",
    "description": "Outro vigário.",
    "promptDescription": "**Aparência**\nOutro manto.",
    "tags": ["clero"],
}


class KagesekaiCatalogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self.tmp.close()
        with open(self.tmp.name, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "ks_helderic": HELDERIC,
                    "ks_ans_a": ANSELMO_A,
                    "ks_ans_b": ANSELMO_B,
                },
                fh,
                ensure_ascii=False,
            )
        self.old_path = kagesekai.CATALOG_PATH
        kagesekai.CATALOG_PATH = self.tmp.name

    def tearDown(self):
        kagesekai.CATALOG_PATH = self.old_path
        os.unlink(self.tmp.name)

    def test_lista_e_busca(self):
        items = kagesekai.list_characters()
        self.assertEqual(len(items), 3)
        found = kagesekai.list_characters(query="mago")
        self.assertEqual([i["name"] for i in found], ["Helderic Ravenor"])

    def test_resolve_por_id_nome_e_ambiguo(self):
        rec, err, cands = kagesekai.resolve_character(character_id="ks_helderic")
        self.assertEqual(err, "")
        self.assertEqual(rec["name"], "Helderic Ravenor")
        self.assertEqual(cands, [])

        rec, err, cands = kagesekai.resolve_character(name="helderic ravenor")
        self.assertEqual(rec["characterId"], "ks_helderic")

        rec, err, cands = kagesekai.resolve_character(name="Anselmo")
        self.assertIsNone(rec)
        self.assertIn("ambiguo", err)
        self.assertEqual(len(cands), 2)

    def test_conversao_automatica_da_ficha(self):
        draft = kagesekai.to_luminus_draft(HELDERIC)
        self.assertEqual(draft["name"], "Helderic Ravenor")
        self.assertIn("Cabelos brancos", draft["appearance"])
        self.assertIn("Frio, contido", draft["personality"])
        self.assertIn("exilado", draft["backstory"])
        self.assertIn("Baixa, lenta", draft["speech_style"])
        self.assertIn("vento", draft["fears"])
        self.assertIn("Eryndor", draft["secrets"])
        self.assertEqual(draft["tags"], ["fantasy", "mago"])
        self.assertEqual(draft["avatar"], HELDERIC["cover"])


class ConvertToolTest(unittest.TestCase):
    def setUp(self):
        self.db_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_tmp.close()
        self.cat_tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self.cat_tmp.close()
        with open(self.cat_tmp.name, "w", encoding="utf-8") as fh:
            json.dump({"ks_helderic": HELDERIC}, fh, ensure_ascii=False)
        self.old_db = db.DB_PATH
        self.old_cat = kagesekai.CATALOG_PATH
        db.DB_PATH = self.db_tmp.name
        kagesekai.CATALOG_PATH = self.cat_tmp.name
        db.init()
        conn = db.connect()
        now = time.time()
        wid = conn.execute(
            "INSERT INTO worlds (name, description, created_at) VALUES (?,?,?)",
            ("Gwang", "", now),
        ).lastrowid
        main_id = conn.execute(
            "INSERT INTO characters (kind, name, world_id, created_at)"
            " VALUES ('npc',?,?,?)",
            ("Lumi", wid, now),
        ).lastrowid
        story_id = conn.execute(
            "INSERT INTO stories (world_id, title, cast_ids, default_character_id, created_at)"
            " VALUES (?,?,?,?,?)",
            (wid, "As Flores", json.dumps([main_id]), main_id, now),
        ).lastrowid
        self.old_session = conn.execute(
            "INSERT INTO sessions (character_id, story_id, title, turn_count, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?)",
            (main_id, story_id, "Sessão antiga", 2, now - 500, now - 500),
        ).lastrowid
        self.session_id = conn.execute(
            "INSERT INTO sessions (character_id, story_id, title, turn_count, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?)",
            (main_id, story_id, "Sessão atual", 7, now, now),
        ).lastrowid
        conn.commit()
        conn.close()
        self.world_id = wid
        self.story_id = story_id
        self.main_id = main_id

    def tearDown(self):
        db.DB_PATH = self.old_db
        kagesekai.CATALOG_PATH = self.old_cat
        os.unlink(self.db_tmp.name)
        os.unlink(self.cat_tmp.name)

    def test_valida_ferramenta(self):
        self.assertIn("convert_kagesekai_character", assistant.WRITE_TOOLS)
        self.assertEqual(
            assistant._validate_write_args(
                "convert_kagesekai_character",
                {"character_id": "ks_helderic", "role": "npc"},
            ),
            "",
        )
        self.assertIn(
            "role",
            assistant._validate_write_args(
                "convert_kagesekai_character",
                {"character_id": "ks_helderic", "role": "chefe"},
            ),
        )
        self.assertIn(
            "KAGESEKAI",
            assistant._validate_write_args(
                "convert_kagesekai_character",
                {"character_id": "nao_existe", "role": "npc"},
            ),
        )

    def test_proposta_resolve_sessao_ativa_e_adapta_campos(self):
        conn = db.connect()
        try:
            proposal = assistant._make_proposal(
                conn,
                "convert_kagesekai_character",
                {
                    "character_id": "ks_helderic",
                    "role": "npc",
                    "name": "Helderic, o exilado",
                    "relationship": "Conhece Lumi das vielas do Mercado do Meio.",
                },
            )
        finally:
            conn.close()
        self.assertEqual(proposal["args"]["story_id"], self.story_id)
        self.assertEqual(proposal["args"]["session_id"], self.session_id)
        self.assertIn("Helderic", proposal["title"])
        self.assertIn("NPC narrativo", proposal["subtitle"])
        self.assertTrue(any("Origem: KAGESEKAI" in d for d in proposal["details"]))
        self.assertTrue(any("Relação:" in d for d in proposal["details"]))

    def test_aplicar_como_npc_entra_no_elenco_e_na_sessao(self):
        res = assistant.apply_actions(
            [
                {
                    "tool": "convert_kagesekai_character",
                    "args": {
                        "character_id": "ks_helderic",
                        "role": "npc",
                        "story_id": self.story_id,
                        "session_id": self.session_id,
                        "name": "Helderic adaptado",
                        "relationship": "Rival de Lumi.",
                    },
                }
            ]
        )
        result = res["results"][0]
        self.assertTrue(result["ok"], result)
        cid = result["id"]
        self.assertEqual(result["story_id"], self.story_id)
        self.assertEqual(result["session_id"], self.session_id)

        conn = db.connect()
        try:
            char = conn.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
            self.assertEqual(char["kind"], "npc")
            self.assertEqual(char["name"], "Helderic adaptado")
            self.assertEqual(char["world_id"], self.world_id)
            self.assertEqual(char["kagesekai_id"], "ks_helderic")
            self.assertEqual(char["relationship"], "Rival de Lumi.")
            story = conn.execute(
                "SELECT cast_ids FROM stories WHERE id=?", (self.story_id,)
            ).fetchone()
            self.assertIn(cid, json.loads(story["cast_ids"]))
            cast = conn.execute(
                "SELECT character_id FROM session_cast WHERE session_id=?",
                (self.session_id,),
            ).fetchall()
            self.assertIn(cid, [int(r["character_id"]) for r in cast])
        finally:
            conn.close()

        # Reaplicar é idempotente (reaproveita o personagem e não duplica elenco).
        again = assistant.apply_actions(
            [
                {
                    "tool": "convert_kagesekai_character",
                    "args": {
                        "character_id": "ks_helderic",
                        "role": "npc",
                        "story_id": self.story_id,
                        "session_id": self.session_id,
                    },
                }
            ]
        )["results"][0]
        self.assertTrue(again["ok"], again)
        self.assertEqual(again["id"], cid)
        self.assertTrue(again["reused"])
        conn = db.connect()
        try:
            count = conn.execute(
                "SELECT COUNT(*) AS n FROM characters WHERE kagesekai_id='ks_helderic'"
            ).fetchone()["n"]
            self.assertEqual(count, 1)
            cast = conn.execute(
                "SELECT character_id FROM session_cast WHERE session_id=?",
                (self.session_id,),
            ).fetchall()
            ids = [int(r["character_id"]) for r in cast]
            self.assertEqual(ids.count(cid), 1)
        finally:
            conn.close()

    def test_aplicar_como_jogador_vira_protagonista_da_sessao(self):
        res = assistant.apply_actions(
            [
                {
                    "tool": "convert_kagesekai_character",
                    "args": {
                        "character_id": "ks_helderic",
                        "role": "protagonist",
                        "attributes": {"corpo": 14, "mente": 14, "presenca": 10, "sorte": 10},
                        "skills": {"luta": 3, "investigacao": 2},
                    },
                }
            ]
        )
        result = res["results"][0]
        self.assertTrue(result["ok"], result)
        cid = result["id"]
        self.assertEqual(result["session_id"], self.session_id)
        conn = db.connect()
        try:
            char = conn.execute("SELECT * FROM characters WHERE id=?", (cid,)).fetchone()
            self.assertEqual(char["kind"], "protagonist")
            attrs = json.loads(char["attributes"])
            self.assertEqual(set(attrs), {"corpo", "mente", "presenca", "sorte"})
            self.assertLessEqual(sum(attrs.values()), 40)
            skills = json.loads(char["skills"])
            self.assertEqual(skills["luta"], 3)
            sess = conn.execute(
                "SELECT protagonist_id FROM sessions WHERE id=?", (self.session_id,)
            ).fetchone()
            self.assertEqual(int(sess["protagonist_id"]), cid)
            story = conn.execute(
                "SELECT cast_ids FROM stories WHERE id=?", (self.story_id,)
            ).fetchone()
            self.assertNotIn(cid, json.loads(story["cast_ids"]))
        finally:
            conn.close()

    def test_contexto_atual_aponta_sessao(self):
        conn = db.connect()
        try:
            note = assistant._runtime_context(conn)
        finally:
            conn.close()
        self.assertIn(f"session_id={self.session_id}", note)
        self.assertIn("Sessão atual", note)


if __name__ == "__main__":
    unittest.main()
