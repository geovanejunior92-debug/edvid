import pathlib, sys
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "helpers"))
import reacao


def q(ns):
    f = np.zeros((len(ns), 320, 180, 3), np.uint8)
    for i, n in enumerate(ns):
        f[i].reshape(-1, 3)[:n] = (75, 220, 150)
    return f


def test_cartao_que_some_logo():
    assert abs(reacao.fim_do_cartao(q([220] * 7 + [0] * 30)) - 8 / 30) < 1e-6


def test_verde_que_fica_nao_e_cartao():
    assert reacao.fim_do_cartao(q([1700] * 45)) == 0.0


def test_sem_cartao():
    assert reacao.fim_do_cartao(q([0] * 5 + [220] * 30)) == 0.0
