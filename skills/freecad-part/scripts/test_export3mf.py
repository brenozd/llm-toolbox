"""export_3mf.py multi-body: nome com `all`, selecao de Bodies e modo --per-body.

A ponta com FreeCAD (gravar os .3mf) ja e coberta no test_fccheck.py; aqui fica o
que roda sem binario: nome deterministico e a escolha dos Bodies.
"""

import pathlib
import sys
import unittest

SCRIPTS = pathlib.Path(__file__).parent
sys.path.insert(0, str(SCRIPTS))
import export_3mf  # noqa: E402


class FakeShape:
    def __init__(self, solids=1):
        self.Solids = [object()] * solids

    def multiFuse(self, others):  # noqa: D401 - imita Part.Shape.multiFuse
        return self


class FakeBody:
    TypeId = "PartDesign::Body"

    def __init__(self, label, solids=1):
        self.Label = label
        self.Name = label
        self.Shape = FakeShape(solids) if solids else None


class FakeDoc:
    def __init__(self, bodies):
        self.Objects = bodies


class Nome(unittest.TestCase):
    def test_all_quando_os_bodies_vao_juntos(self):
        self.assertEqual(
            export_3mf.out_name("projeto", "all", "PETG", 0.4, 0.2), "projeto-all-PETG-0.4-0.20.3mf"
        )

    def test_nome_por_peca(self):
        self.assertEqual(
            export_3mf.out_name("projeto", "body_um", "PETG", 0.4, 0.2),
            "projeto-body_um-PETG-0.4-0.20.3mf",
        )


class Selecao(unittest.TestCase):
    def setUp(self):
        self.doc = FakeDoc([FakeBody("body_um"), FakeBody("body_dois"), FakeBody("vazio", solids=0)])

    def test_sem_piece_pega_todos_os_solidos(self):
        bodies, missing = export_3mf.select_bodies(self.doc, [])
        self.assertEqual([b.Label for b in bodies], ["body_um", "body_dois"])
        self.assertEqual(missing, [])

    def test_piece_restinge(self):
        bodies, missing = export_3mf.select_bodies(self.doc, ["body_dois"])
        self.assertEqual([b.Label for b in bodies], ["body_dois"])
        self.assertEqual(missing, [])

    def test_piece_inexistente_ou_sem_solido_entra_em_missing(self):
        bodies, missing = export_3mf.select_bodies(self.doc, ["body_um", "nao_existe", "vazio"])
        self.assertEqual([b.Label for b in bodies], ["body_um"])
        self.assertEqual(missing, ["nao_existe", "vazio"])


if __name__ == "__main__":
    unittest.main()
