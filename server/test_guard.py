"""Guarda pos-geracao: camera do NPC e puppeting do jogador."""

import unittest

import guard

NPC = {"name": "Lala", "secrets": ""}


class GuardTest(unittest.TestCase):
    def test_detects_npc_interiority(self):
        text = "Ele esta calculando, pensa Lala, sentindo a adrenalina subir."
        issues = guard.detect(text, NPC, {}, "")
        self.assertIn("narra interioridade do NPC", issues)
        fixed = guard.clean(text, issues, NPC)
        self.assertNotIn("pensa Lala", fixed)

    def test_detects_npc_internal_verb_before_name(self):
        text = "Lala sente o cheiro de ozonio e recua."
        issues = guard.detect(text, NPC, {}, "")
        self.assertIn("narra interioridade do NPC", issues)

    def test_allows_external_behavior(self):
        text = "Lala cruza os bracos, desvia o olhar e segura a respiracao."
        issues = guard.detect(text, NPC, {}, "")
        self.assertNotIn("narra interioridade do NPC", issues)

    def test_detects_player_puppeting(self):
        text = "Voce decide que ja viu o suficiente e se levanta."
        issues = guard.detect(text, NPC, {}, "")
        self.assertIn("narra pensamento/decisao do jogador", issues)

    def test_allows_player_sensory_perception(self):
        text = "Voce sente o cheiro de ozonio e o calor da porta."
        issues = guard.detect(text, NPC, {}, "")
        self.assertNotIn("narra pensamento/decisao do jogador", issues)

    def test_detects_player_internal_feeling(self):
        text = "Voce sente que ela esta mentindo e se sente culpado."
        issues = guard.detect(text, NPC, {}, "")
        self.assertIn("narra pensamento/decisao do jogador", issues)

    def test_clean_preserves_sensory_and_removes_decision(self):
        text = "Voce sente o cheiro de ozonio. Voce decide recuar."
        issues = guard.detect(text, NPC, {}, "")
        fixed = guard.clean(text, issues, NPC)
        self.assertIn("Voce sente o cheiro de ozonio", fixed)
        self.assertNotIn("decide", fixed)

    def test_secret_scrub_keeps_rest_of_paragraph(self):
        npc = {"name": "Lala", "secrets": "lua prateada"}
        text = "A porta range. O segredo da lua prateada aparece. O vento entra."
        fixed = guard.scrub(text, npc)
        self.assertIn("A porta range", fixed)
        self.assertIn("O vento entra", fixed)
        self.assertNotIn("lua prateada", fixed)


if __name__ == "__main__":
    unittest.main()
