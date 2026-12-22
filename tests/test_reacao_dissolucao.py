"""A dissolução do Formato 3 nunca pode acabar em linha reta (lote17, 2026-12-19)."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helpers"))
import reacao  # noqa: E402


class Dissolucao(unittest.TestCase):
    def borda(self, ini, fim, y=0, w=720, h=1280):
        alt = reacao.altura_painel(fim, y, w, h)
        with tempfile.TemporaryDirectory() as d:
            reacao.mascara(f"{d}/m.png", ini, fim, alt)
            m = np.asarray(Image.open(f"{d}/m.png"))
        self.assertEqual(m.shape[0], alt)
        return alt, int(m[-1, 0])

    def test_regra_de_dezembro_termina_transparente(self):
        self.assertEqual(self.borda(1600, 2560)[0], 2560)
        self.assertLessEqual(self.borda(1600, 2560)[1], 2)

    def test_lote17_termina_transparente(self):
        self.assertLessEqual(self.borda(2020, 2210)[1], 2)

    def test_padrao_nao_muda(self):
        self.assertEqual(self.borda(1748, 2132)[0], 2132)

    def test_fonte_curta_encolhe_a_dissolucao_em_vez_de_cortar(self):
        alt, ultima = self.borda(1600, 2560, y=500)
        self.assertLess(alt, 2560)
        self.assertLessEqual(ultima, 2)

    def test_identificacao_vazia_por_padrao(self):
        self.assertEqual((reacao.ID_NOME, reacao.ID_REG), ("", ""))


if __name__ == "__main__":
    unittest.main()
