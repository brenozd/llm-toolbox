"""Contrato do fcmeasure.py: bbox/volume/area, faces por eixo, secao e distancia.

Sem FreeCAD (fc.sh exit 2) os testes que precisam do binario dao `skip` com o
motivo. Os documentos nascem sob $HOME: no flatpak o /tmp do host nao e visivel.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).parent
FC = SCRIPTS / "fc.sh"
MEASURE = SCRIPTS / "fcmeasure.py"

sys.path.insert(0, str(SCRIPTS))
import fcmeasure  # noqa: E402  (so _merge/_parse_kv: importavel fora do FreeCAD)

BUILDER = '''
import FreeCAD as App, Part
doc = App.newDocument("m")
a = doc.addObject("Part::Feature", "caixa_a")
a.Shape = Part.makeBox(10, 10, 10)
b = doc.addObject("Part::Feature", "caixa_b")
b.Shape = Part.makeBox(20, 4, 10, App.Vector(40, 0, 0))
doc.recompute()
doc.saveAs(DOCDIR + "/m.FCStd")
'''


class Parsers(unittest.TestCase):
    def test_merge_junta_sobrepostos(self):
        self.assertEqual(fcmeasure._merge([(0, 10), (5, 20), (30, 40)]), [[0, 20], [30, 40]])

    def test_parse_kv(self):
        self.assertEqual(fcmeasure._parse_kv("x=5", "="), ("x", "5"))
        self.assertEqual(fcmeasure._parse_kv(" a : b ", ":"), ("a", "b"))
        self.assertIsNone(fcmeasure._parse_kv("x5", "="))


class Medidas(unittest.TestCase):
    def setUp(self):
        tmp = pathlib.Path(tempfile.mkdtemp(dir=os.path.expanduser("~"), prefix="fc_test_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.dir = tmp
        self.doc = tmp / "m.FCStd"

    def run_fc(self, *args):
        return subprocess.run(["/bin/sh", str(FC), *args], capture_output=True, text=True, timeout=300)

    def build(self):
        if self.run_fc("--version").returncode != 0:
            self.skipTest("sem FreeCAD neste host")
        script = self.dir / "build.py"
        script.write_text("DOCDIR = %r\n" % str(self.dir) + BUILDER)
        r = self.run_fc(str(script))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_bbox_volume_e_faces(self):
        self.build()
        r = self.run_fc(str(MEASURE), str(self.doc), "--faces")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("body caixa_a: bbox 10 x 10 x 10 mm | volume 1000 mm3 | area 600 mm2", r.stdout)
        self.assertIn("body caixa_b: bbox 20 x 4 x 10 mm", r.stdout)
        self.assertIn("faces x: 0 (10x10), 10 (10x10)", r.stdout)
        self.assertIn("faces x: 40 (4x10), 60 (4x10)", r.stdout)

    def test_secao_e_distancia(self):
        self.build()
        r = self.run_fc(str(MEASURE), str(self.doc), "--json", "--section", "x=5", "--dist", "caixa_a:caixa_b")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = json.loads(r.stdout[r.stdout.index("{") : r.stdout.rindex("}") + 1])
        self.assertEqual(len(report["bodies"]), 2)
        sec = report["sections"][0]
        self.assertEqual((sec["body"], sec["axis"], sec["at"], sec["area"]), ("caixa_a", "x", 5.0, 100.0))
        self.assertEqual(sec["intervals"]["y"], [[0.0, 10.0]])
        dist = report["dists"][0]
        self.assertEqual((dist["distance"], dist["common"]), (30.0, 0.0))

    def test_piece_inexistente_falha(self):
        self.build()
        r = self.run_fc(str(MEASURE), str(self.doc), "--dist", "caixa_a:nao_existe", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = json.loads(r.stdout[r.stdout.index("{") : r.stdout.rindex("}") + 1])
        self.assertIn("error", report["dists"][0])

    def test_uso_invalido_sai_2(self):
        r = self.run_fc(str(MEASURE))
        if "Nada foi instalado" in r.stderr:
            self.skipTest("sem FreeCAD neste host")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("uso:", r.stderr)
        r = self.run_fc(str(MEASURE), str(self.doc), "--section", "w=3")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("eixo invalido", r.stderr)


if __name__ == "__main__":
    unittest.main()
