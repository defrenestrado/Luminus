"""Testes do diretor de cenas especiais (camada Kage Sekai)."""

import unittest

import story_scenes as ss


def base():
    st = {}
    story = ss.ensure_story(st)
    return st, story


class LevelFormulaTest(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(ss.level_for(3, 0), 0)
        self.assertEqual(ss.level_for(4, 0), 1)
        self.assertEqual(ss.level_for(6, 0), 1)
        self.assertEqual(ss.level_for(7, 0), 2)

    def test_tratamento_modifier(self):
        self.assertEqual(ss.level_for(0, -3), -1)
        self.assertEqual(ss.level_for(5, -1), 0)
        self.assertEqual(ss.level_for(5, 2), 2)
        self.assertEqual(ss.level_for(9, 3), 2)  # clamp

    def test_sempre_no_intervalo(self):
        for conf in range(0, 11):
            for trato in range(-3, 4):
                self.assertIn(ss.level_for(conf, trato), (-1, 0, 1, 2))


class EnsureStoryTest(unittest.TestCase):
    def test_cria_e_normaliza(self):
        st = {"story": {"trato": 9, "cap": 0, "conf": {"L": 99}}}
        story = ss.ensure_story(st)
        self.assertEqual(story["trato"], 3)
        self.assertEqual(story["cap"], 1)
        self.assertEqual(ss.conf_of(story, "L"), 10)
        self.assertEqual(ss.conf_of(story, "C"), 0)

    def test_bind_resolve_para_character_id(self):
        _, story = base()
        story["bind"] = {"L": 42}
        ss.set_conf(story, "L", 8)
        self.assertEqual(story["conf"]["42"], 8)
        self.assertEqual(ss.conf_of(story, "L"), 8)


class PickTest(unittest.TestCase):
    def test_cap3_escolhe_a_oferta_da_cinnamon(self):
        _, story = base()
        out = ss.pick(story, cap=3)
        self.assertEqual(out["scene"]["id"], "C1")
        self.assertEqual(out["level"], 0)

    def test_crise_de_apagamento_tem_prioridade(self):
        _, story = base()
        ss.add_apagamento(story, "L", 7)
        out = ss.pick(story, cap=5)
        self.assertEqual(out["scene"]["id"], "L3")

    def test_cena_usada_nao_repete(self):
        _, story = base()
        story["used"].append("C1")
        out = ss.pick(story, cap=3)
        self.assertNotEqual(out["scene"]["id"], "C1")

    def test_capitulo_sem_cena(self):
        _, story = base()
        out = ss.pick(story, cap=12, ctx={"npc": "L"})
        # cap 12 só tem cenas de romance, que exigem conf 7
        self.assertIsNone(out["scene"])

    def test_romance_exige_confianca(self):
        _, story = base()
        ss.set_conf(story, "L", 8)
        out = ss.pick(story, cap=9)
        self.assertIn(out["scene"]["id"], ("L8", "C8"))

    def test_transacao_fecha_romance(self):
        _, story = base()
        ss.set_conf(story, "C", 10)
        story["flags"]["transacao"] = True
        out = ss.pick(story, cap=11)
        self.assertIsNone(out["scene"])


class ApplyTest(unittest.TestCase):
    def test_l1_fria_custa_apagamento(self):
        _, story = base()
        ch = ss.apply(story, "L1", level=0)
        self.assertEqual(ss.apagamento_of(story, "L"), 2)
        self.assertIn("luz_negada", story["flags"])
        self.assertIn("L1", story["used"])
        self.assertEqual(ch["conf"], {})

    def test_c1_aceitar_cria_flag_transacao(self):
        _, story = base()
        ch = ss.apply(story, "C1", level=1, choice="aceitar")
        self.assertTrue(story["flags"].get("transacao"))
        self.assertEqual(ch["conf"]["C"], 0)  # já estava no piso

    def test_c1_humilhar_derruba_tratamento(self):
        _, story = base()
        story["trato"] = 1
        ss.apply(story, "C1", level=1, choice="humilhar")
        self.assertEqual(story["trato"], 0)

    def test_recaida_ferida(self):
        _, story = base()
        story["trato"] = -2
        ss.set_conf(story, "C", 3)
        ch = ss.apply(story, "C2", level=-1)
        self.assertIn("ferida_C2", story["flags"])
        self.assertEqual(ss.conf_of(story, "C"), 2)

    def test_virada_tranca_rota_na_variante_aberta(self):
        _, story = base()
        ss.set_conf(story, "L", 8)
        ch = ss.apply(story, "L8", level=2)
        self.assertEqual(story["route"], "L")
        self.assertEqual(ch["route"], "L")

    def test_virada_nao_tranca_na_variante_fria(self):
        _, story = base()
        ss.apply(story, "L8", level=0)
        self.assertEqual(story["route"], "aberta")

    def test_cena_compartilhada_afeta_as_duas(self):
        _, story = base()
        ss.set_conf(story, "L", 4)
        ss.set_conf(story, "C", 4)
        ch = ss.apply(story, "S1", level=1)
        self.assertEqual(ch["conf"], {"L": 1, "C": 1})


class PrepareResolveTest(unittest.TestCase):
    def test_prepare_e_resolve(self):
        st, story = base()
        active = ss.prepare(story, "L1")
        self.assertEqual(active["level"], 0)
        block = ss.prompt_block(st)
        self.assertIn("CENA EM CURSO", block)
        ch = ss.resolve_active(story)
        self.assertIsNotNone(ch)
        self.assertIsNone(story["active"])
        self.assertIn("L1", story["used"])

    def test_render_tem_estrutura(self):
        _, story = base()
        out = ss.pick(story, cap=3)
        text = ss.render(out)
        self.assertIn("CENA ESPECIAL", text)
        self.assertIn("abertura sensorial", text)


if __name__ == "__main__":
    unittest.main()
