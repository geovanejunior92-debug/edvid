import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helpers"))
from reacao import conferir_pagina  # noqa: E402

P, J, V = ({"arquivo": "x.mov", "pagina": "principal"}, {"arquivo": "x.mov", "pagina": "jr"}, {"arquivo": "x.mov"})


@pytest.mark.parametrize("pagina,take", [("principal", P), ("jr", J), (None, V)])
def test_aceita(pagina, take):
    conferir_pagina({"pagina": pagina} if pagina else {}, [take, take])


@pytest.mark.parametrize("pagina,take", [("principal", J), ("jr", P), ("jr", V), ("principal", V), (None, P)])
def test_recusa(pagina, take):
    with pytest.raises(SystemExit):
        conferir_pagina({"pagina": pagina} if pagina else {}, [take, take])
