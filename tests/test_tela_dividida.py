import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helpers"))
import enquadrar  # noqa: E402
import reacao  # noqa: E402
import split_check  # noqa: E402
import vision_scan  # noqa: E402


def obs(rosto=None, texto=()):
    return {"rosto": rosto, "bruto": None, "texto": list(texto)}


class Enquadrar(unittest.TestCase):
    def cena(self, *o):
        return [(0.0, 10.0, list(o))]

    def test_ja_cabe_fica_no_padrao(self):
        r = enquadrar.resolver(self.cena(obs((60, 150, 450, 520))), 1280)[0]
        self.assertEqual((r["y"], r["fade_ini"]), (0, 1960))

    def test_legenda_sai_da_dissolucao(self):
        r = enquadrar.resolver(self.cena(obs((200, 300, 560, 620), [(690, 740)])), 1280)[0]
        fundo, sumiu = r["y"] + r["fade_ini"] / 3, r["y"] + (r["fade_ini"] + 384) / 3
        self.assertTrue(740 <= fundo + 26 or 690 >= sumiu - 26)
        self.assertGreaterEqual(300, r["y"])               # sem cortar a testa

    def test_uma_altura_para_o_video(self):
        c = [(0.0, 5.0, [obs((60, 150, 450, 520))]), (5.0, 10.0, [obs((60, 150, 470, 540))])]
        self.assertEqual(len({x["fade_ini"] for x in enquadrar.resolver(c, 1280)}), 1)

    def test_conteudo_curto_termina_dentro_dele(self):
        r = enquadrar.resolver(self.cena(obs((60, 150, 520, 600), [(640, 668)])), 740)[0]
        self.assertLessEqual(r["fade_ini"] + 384, 740 * 3 + 30)
        self.assertLessEqual(r["y"], 12)

    def test_conteudo_curto_desce_para_salvar_a_boca(self):
        r = enquadrar.resolver(self.cena(obs((160, 300, 690, 734))), 740)[0]
        self.assertGreater(r["fade_ini"], 2000)

    def test_outro_reator_nao_vaza(self):
        q = [{"faces": [[.3, .2, .4, .2, .9], [.4, .7, .2, .1, .9]], "text": []}] * 10
        lim = enquadrar.outro_reator(q, 1280)
        self.assertAlmostEqual(lim, 832, delta=2)
        r = enquadrar.resolver(self.cena(obs((60, 150, 560, 640))), 1280, limite=lim)[0]
        self.assertLessEqual(r["y"] + (r["fade_ini"] + .9 * 384) / 3, lim)

    def test_close_nao_e_outro_reator(self):
        q = [{"faces": [[.2, .4, .6, .6, .9]], "text": []}] * 10
        self.assertIsNone(enquadrar.outro_reator(q, 740))
        self.assertIsNone(enquadrar.outro_reator(q, 1280))


class Montador(unittest.TestCase):
    def test_estende_so_quando_falta(self):
        self.assertEqual(reacao.estender(0, 2334, 2160, 3840), "")
        self.assertIn("mode=smear", reacao.estender(0, 2560, 720, 740))

    def test_abertura_nao_cobre_o_rosto(self):
        self.assertEqual(reacao.limitar_abertura({"fade_ini": 1950, "fade_fim": 2910, "topo_cabeca": 2300})["fade_fim"], 2560)
        aprovado = {"fade_ini": 1600, "fade_fim": 2560, "topo_cabeca": 2300}
        self.assertEqual(reacao.limitar_abertura(aprovado), aprovado)

    def test_descer_sem_preto(self):
        self.assertEqual(reacao.descer(0), "null")
        self.assertIn("smear", reacao.descer(1900))


class Conferencia(unittest.TestCase):
    def quadro(self):
        g = np.random.default_rng(1).normal(120, 2, (split_check.LH, split_check.LW))
        return g.astype(np.float32)

    def test_emenda_de_ponta_a_ponta(self):
        q = self.quadro(); q[530:] += 40
        f, y = split_check.linha_dura(q, .4, .72)
        self.assertGreater(f, 8); self.assertAlmostEqual(y, 530 / 960, delta=.003)

    def test_cartao_e_degrade_nao_acusam(self):
        q = self.quadro(); q[480:530, 40:450] = 250
        self.assertLess(split_check.linha_dura(q, .4, .72)[0], 8)
        q = self.quadro(); q += np.clip((np.arange(960) - 450) / 100, 0, 1)[:, None] * 80
        self.assertLess(split_check.linha_dura(q, .4, .72)[0], 8)

    def test_texto_no_rosto(self):
        r = [[.3, .2, .4, .25, .9]]
        fora = {"t": 1, "faces": r, "text": [[.3, .5, .4, .03, "legenda"]]}
        em_cima = {"t": 2, "faces": r, "text": [[.3, .3, .4, .03, "capa"]]}
        self.assertEqual([t for t, _ in vision_scan.texto_no_rosto([fora, em_cima])], [2])


if __name__ == "__main__":
    unittest.main()
