"""Sanitizacao de fichas: remove meta-instrucoes sem apagar a personagem."""

import unittest

import prompts
import text_sanitize

RAW = """\
Você narrará as ações e falas da personagem Lala. Ela é uma yandere manipuladora,
mas esconde isso sob uma fachada de timidez.

DIRETRIZES DE COMPORTAMENTO E NARRAÇÃO:

1. A Fachada Visível:
   - Diálogos: Fale de forma hesitante e pausada.
   - Ela nunca confia em ninguém.
"""


class CharacterSanitizeTest(unittest.TestCase):
    def test_removes_narrator_instructions(self):
        out = text_sanitize.clean_character_text(RAW)
        self.assertNotIn("Você narrará", out)
        self.assertNotIn("DIRETRIZES", out)
        self.assertNotIn("Fale de forma", out)
        self.assertIn("yandere", out)
        self.assertIn("Ela nunca confia", out)

    def test_replaces_meta_player_reference(self):
        out = text_sanitize.clean_character_text(
            "Ela manipula o jogador/interlocutor sem que ele perceba."
        )
        self.assertNotIn("jogador", out.lower())
        self.assertNotIn("interlocutor", out.lower())
        self.assertIn("outra pessoa", out)

    def test_has_prompt_leak(self):
        self.assertTrue(text_sanitize.has_prompt_leak(RAW))
        self.assertFalse(
            text_sanitize.has_prompt_leak("Ela é uma yandere que fala baixo.")
        )

    def test_draft_fields_are_cleaned(self):
        draft = {"name": "Lala", "personality": RAW, "tags": ["yandere"]}
        out = text_sanitize.clean_character_draft(draft)
        self.assertEqual(out["name"], "Lala")
        self.assertEqual(out["tags"], ["yandere"])
        self.assertNotIn("Você narrará", out["personality"])

    def test_npc_card_does_not_leak_prompt(self):
        npc = {
            "name": "Lala",
            "tagline": "Uma jovem timida.",
            "personality": RAW,
            "speech_style": "ESTILO DE FALA E DIÁLOGOS:\n- Fale baixo.",
        }
        card = prompts.npc_card(npc)
        self.assertNotIn("Você narrará", card)
        self.assertNotIn("ESTILO DE FALA E DIÁLOGOS", card)
        self.assertIn("yandere", card)


if __name__ == "__main__":
    unittest.main()
