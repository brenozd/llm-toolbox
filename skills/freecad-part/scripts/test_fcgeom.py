"""Contrato do lint geometrico (fcgeom.py) e do export 3MF (export_3mf.py).

Os documentos sinteticos nascem de um script FreeCAD escrito no diretorio
temporario (sob $HOME: no flatpak o /tmp do host nao e visivel) e o diretorio
inteiro e removido no fim. Sem FreeCAD (fc.sh exit 2) os testes que precisam do
binario dao `skip` com o motivo na mensagem — nunca passam em silencio.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = pathlib.Path(__file__).parent
FC = SCRIPTS / "fc.sh"
FCGEOM = SCRIPTS / "fcgeom.py"
EXPORT = SCRIPTS / "export_3mf.py"

sys.path.insert(0, str(SCRIPTS))
import export_3mf  # noqa: E402  (so out_name/default_out: importavel fora do FreeCAD)
import fcgeom  # noqa: E402  (so _parse_pairs: importavel fora do FreeCAD)

BUILDER = '''
import FreeCAD as App, Part
D = DOCDIR + "/"


def box(doc, name, x, y, z, size=10.0):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makeBox(size, size, size, App.Vector(x, y, z))
    return obj


def save(doc, name):
    doc.recompute()
    doc.saveAs(D + name)


# 1) duas caixas sobrepostas -> G02 FAIL
doc = App.newDocument("overlap")
box(doc, "caixa_a", 0, 0, 0)
box(doc, "caixa_b", 5, 5, 5)
save(doc, "overlap.FCStd")
App.closeDocument("overlap")

# 2) duas caixas separadas -> sem G02
doc = App.newDocument("separate")
box(doc, "caixa_a", 0, 0, 0)
box(doc, "caixa_b", 40, 0, 0)
save(doc, "separate.FCStd")
App.closeDocument("separate")

# 3) App::Link para o Body: mesma geometria, nao pode virar interferencia
doc = App.newDocument("link")
body = doc.addObject("PartDesign::Body", "Body")
add = body.newObject("PartDesign::AdditiveBox", "Box")
add.Length, add.Width, add.Height = 10.0, 10.0, 10.0
link = doc.addObject("App::Link", "Link")
link.LinkedObject = body
save(doc, "link.FCStd")
App.closeDocument("link")

# 4) fillet com raio gigante -> Shape invalido, WARN no G03
doc = App.newDocument("fillet_big")
body = doc.addObject("PartDesign::Body", "Body")
add = body.newObject("PartDesign::AdditiveBox", "Box")
add.Length, add.Width, add.Height = 10.0, 10.0, 10.0
doc.recompute()
fil = body.newObject("PartDesign::Fillet", "Fillet")
fil.Base = (add, ["Edge1", "Edge2", "Edge3", "Edge4"])
fil.Radius = 8.0
save(doc, "fillet_big.FCStd")
App.closeDocument("fillet_big")

# 5) p_general completa + Body: base do export 3MF
doc = App.newDocument("export")
sh = doc.addObject("Spreadsheet::Sheet", "p_general")
for i, (alias, value) in enumerate(
    [("material", "PETG"), ("nozzle", "0.4"), ("layer_h", "0.20 mm")], start=1
):
    sh.set("A%d" % i, alias)
    sh.set("B%d" % i, value)
    sh.setAlias("B%d" % i, alias)
body = doc.addObject("PartDesign::Body", "Body")
add = body.newObject("PartDesign::AdditiveBox", "Box")
add.Length, add.Width, add.Height = 20.0, 10.0, 4.0
save(doc, "export.FCStd")
App.closeDocument("export")

# 6) chamfer: G03 tem que ler Size (PartDesign::Chamfer nao tem Radius)
doc = App.newDocument("chamfer")
body = doc.addObject("PartDesign::Body", "Body")
add = body.newObject("PartDesign::AdditiveBox", "Box")
add.Length, add.Width, add.Height = 10.0, 10.0, 10.0
doc.recompute()
chm = body.newObject("PartDesign::Chamfer", "Chamfer")
chm.Base = (add, ["Edge1", "Edge2", "Edge3", "Edge4"])
chm.Size = 1.0
save(doc, "chamfer.FCStd")
App.closeDocument("chamfer")

# 7) p_general completa: G01 confere paredes e o G04 mostra o shrink
#    wall_t 1.0 nao e multiplo de line_w 0.45 (2.222 linhas); wall_side 0.90 e
#    (2.000 linhas). shrink != 1 -> INFO do G04 com a dimensao no impresso.
doc = App.newDocument("walls")
sh = doc.addObject("Spreadsheet::Sheet", "p_general")
for i, (alias, value) in enumerate(
    [("material", "PETG"), ("nozzle", "0.4"), ("line_w", "0.45 mm"),
     ("layer_h", "0.20 mm"), ("orientation", "z"), ("shrink", "0.997"),
     ("wall_t", "1.0 mm"), ("wall_side", "0.90 mm"),
     ("tol_xy", "0.05 mm")], start=1
):
    sh.set("A%d" % i, alias)
    sh.set("B%d" % i, value)
    sh.setAlias("B%d" % i, alias)
body = doc.addObject("PartDesign::Body", "Body")
add = body.newObject("PartDesign::AdditiveBox", "Box")
add.Length, add.Width, add.Height = 20.0, 10.0, 4.0
save(doc, "walls.FCStd")
App.closeDocument("walls")

# 8) Pad em Z e Pad em X (sketch no plano YZ): o G01 so checa camada no eixo Z
#    Length 12.31 nao e multiplo de layer_h 0.20 — em X nao pode virar WARN.
def pad_doc(name, plane_index, length):
    doc = App.newDocument(name)
    sh = doc.addObject("Spreadsheet::Sheet", "p_general")
    for i, (alias, value) in enumerate(
        [("material", "PETG"), ("nozzle", "0.4"), ("line_w", "0.45 mm"),
         ("layer_h", "0.20 mm"), ("orientation", "z"), ("shrink", "1.0"),
         ("tol_xy", "0.05 mm")], start=1
    ):
        sh.set("A%d" % i, alias)
        sh.set("B%d" % i, value)
        sh.setAlias("B%d" % i, alias)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(body.Origin.OriginFeatures[plane_index], "")]
    sk.MapMode = "FlatFace"
    sk.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 5.0), False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = length
    save(doc, name + ".FCStd")
    App.closeDocument(name)


pad_doc("pad_z", 3, 12.31)   # OriginFeatures[3] = XY_Plane -> comprimento em Z
pad_doc("pad_x", 5, 12.31)   # OriginFeatures[5] = YZ_Plane -> comprimento em X

print("BUILDER_OK")'''


def run(*args, timeout=300):
    return subprocess.run(
        ["/bin/sh", str(FC), *args], capture_output=True, text=True, timeout=timeout
    )


class Geom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        probe = run("--version")
        if probe.returncode == 2:
            raise unittest.SkipTest("sem FreeCAD neste host: " + probe.stderr.strip().splitlines()[0])
        cls.tmp = tempfile.mkdtemp(prefix=".fcgeom-test-", dir=os.path.expanduser("~"))
        script = pathlib.Path(cls.tmp, "build_docs.py")
        script.write_text('DOCDIR = %r\n' % cls.tmp + BUILDER)
        built = run(str(script))
        if "BUILDER_OK" not in built.stdout:
            shutil.rmtree(cls.tmp, ignore_errors=True)
            raise AssertionError("script de documentos falhou: " + built.stdout + built.stderr)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def geom(self, name, *extra):
        doc = os.path.join(self.tmp, name)
        out = os.path.join(self.tmp, os.path.splitext(name)[0] + ".geom.json")
        r = run(str(FCGEOM), doc, "--out", out, *extra)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(out, encoding="utf-8") as fh:
            return r.returncode, json.load(fh)

    def rules(self, report, rule, severity):
        return [f for f in report["findings"] if f["rule"] == rule and f["severity"] == severity]

    def test_g02_so_com_par_declarado(self):
        # sem --pairs: nenhum FAIL, um unico INFO com a contagem de sobreposicoes
        code, report = self.geom("overlap.FCStd")
        self.assertEqual(self.rules(report, "G02", "FAIL"), [], report)
        self.assertEqual(self.rules(report, "G02", "WARN"), [], report)
        infos = self.rules(report, "G02", "INFO")
        self.assertEqual(len(infos), 1, report)
        self.assertIn("nao checados", infos[0]["msg"])
        self.assertIn("--pairs", infos[0]["msg"])
        self.assertEqual(code, 0, "o FAIL vai no JSON, nao no exit")
        self.assertTrue(report["freecad_version"])
        # com o par declarado: FAIL de verdade
        _, declared = self.geom("overlap.FCStd", "--pairs", "caixa_a:caixa_b")
        fails = self.rules(declared, "G02", "FAIL")
        self.assertEqual(len(fails), 1, declared)
        self.assertIn("caixa_a/caixa_b", fails[0]["object"])
        # par declarado que nao existe no documento: WARN, nao FAIL silencioso
        _, typo = self.geom("overlap.FCStd", "--pairs", "caixa_a:nope")
        self.assertEqual(self.rules(typo, "G02", "FAIL"), [], typo)
        self.assertTrue(any("nao resolve" in f["msg"] for f in self.rules(typo, "G02", "WARN")), typo)

    def test_caixas_separadas_sem_g02(self):
        code, report = self.geom("separate.FCStd", "--pairs", "caixa_a:caixa_b")
        self.assertEqual(self.rules(report, "G02", "FAIL"), [], report)
        self.assertEqual(self.rules(report, "G02", "WARN"), [], report)
        self.assertEqual(code, 0)

    def test_link_nao_gera_falso_positivo(self):
        _, report = self.geom("link.FCStd")
        self.assertEqual(self.rules(report, "G02", "FAIL"), [], report)
        self.assertTrue(any("Link" in f["object"] and "ignorado" in f["msg"] for f in report["findings"]), report)

    def test_fillet_com_raio_gigante_gera_g03_warn(self):
        _, report = self.geom("fillet_big.FCStd")
        warns = self.rules(report, "G03", "WARN")
        self.assertTrue(any("invalido" in f["msg"] or "Radius" in f["msg"] for f in warns), report)
        info = self.rules(report, "G03", "INFO")
        self.assertTrue(info and "Radius" in info[0]["msg"], report)

    def test_chamfer_le_size_nao_radius(self):
        _, report = self.geom("chamfer.FCStd")
        info = self.rules(report, "G03", "INFO")
        self.assertTrue(info, report)
        self.assertIn("Chamfer.Size", info[0]["msg"])

    def test_p_general_ausente_e_info(self):
        _, report = self.geom("separate.FCStd")
        g01 = self.rules(report, "G01", "INFO")
        self.assertTrue(any("ausente" in f["msg"] for f in g01), report)
        self.assertEqual(self.rules(report, "G01", "WARN"), [], report)

    def test_bbox_e_volume_no_g04(self):
        _, report = self.geom("separate.FCStd")
        infos = [f for f in self.rules(report, "G04", "INFO") if "bbox" in f["msg"]]
        self.assertEqual(len(infos), 2, report)
        self.assertIn("volume", infos[0]["msg"])

    def test_g01_parede_nao_multipla_warn_e_multipla_sem_warn(self):
        _, report = self.geom("walls.FCStd")
        warns = self.rules(report, "G01", "WARN")
        self.assertEqual([f["object"] for f in warns], ["wall_t"], report)  # wall_side 0.90 = 2x
        self.assertIn("nao e multiplo de line_w", warns[0]["msg"])
        # os aliases existem: nada de "sem alias line_w" (era o bug do .keys())
        infos = self.rules(report, "G01", "INFO")
        self.assertFalse([f for f in infos if "sem alias" in f["msg"]], report)

    def test_g04_shrink_info(self):
        _, report = self.geom("walls.FCStd")
        infos = [f for f in self.rules(report, "G04", "INFO") if "shrink" in f["msg"]]
        self.assertEqual(len(infos), 1, report)
        self.assertIn("no impresso 19.94 x", infos[0]["msg"])

    def test_export_3mf_nome_e_zip_valido(self):
        doc = os.path.join(self.tmp, "export.FCStd")
        out = os.path.join(self.tmp, "out")
        r = run(str(EXPORT), doc, "--out", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        target = os.path.join(out, "export-Body-PETG-0.4-0.20.3mf")
        self.assertTrue(os.path.isfile(target), r.stdout)
        names = zipfile.ZipFile(target).namelist()
        self.assertIn("3D/3dmodel.model", names)


    def test_g02_tolerancia_declarada_a_b_til_n(self):
        # a:b~N: interferencia INTENCIONAL tolerada ate N mm3 (parafuso na rosca).
        # overlap.FCStd = 5x5x5 = 125 mm3 de common
        _, info = self.geom("overlap.FCStd", "--pairs", "caixa_a:caixa_b~200")
        self.assertEqual(self.rules(info, "G02", "FAIL"), [], info)
        infos = self.rules(info, "G02", "INFO")
        self.assertEqual(len(infos), 1, info)
        self.assertIn("intencional", infos[0]["msg"])
        self.assertIn("125", infos[0]["msg"])
        # acima da tolerancia e FAIL, e a mensagem diz qual era a tolerancia
        _, above = self.geom("overlap.FCStd", "--pairs", "caixa_a:caixa_b~100")
        fails = self.rules(above, "G02", "FAIL")
        self.assertEqual(len(fails), 1, above)
        self.assertIn("~100", fails[0]["msg"])
        # sem `~N` a tolerancia e zero: o par nao pode interferir
        _, strict = self.geom("overlap.FCStd", "--pairs", "caixa_a:caixa_b")
        self.assertEqual(len(self.rules(strict, "G02", "FAIL")), 1, strict)
        self.assertEqual(self.rules(strict, "G02", "INFO"), [], strict)

    def test_g01_pad_so_checa_camada_no_eixo_z(self):
        # Pad em Z: Length 12.31 nao e multiplo de 0.20 -> WARN
        _, z = self.geom("pad_z.FCStd")
        warns = [f for f in self.rules(z, "G01", "WARN") if "Length" in f["object"]]
        self.assertEqual(len(warns), 1, z)
        self.assertIn("camadas", warns[0]["msg"])
        self.assertFalse([f for f in self.rules(z, "G01", "INFO") if "fora do eixo" in f["msg"]], z)
        # Pad em X: mesmo Length, nenhum WARN de camada; so um INFO agregado explicando
        _, x = self.geom("pad_x.FCStd")
        self.assertEqual([f for f in self.rules(x, "G01", "WARN") if "Length" in f["object"]], [], x)
        infos = [f for f in self.rules(x, "G01", "INFO") if "fora do eixo Z" in f["msg"]]
        self.assertEqual(len(infos), 1, x)
        self.assertIn("Pad", infos[0]["msg"])

    def test_g03_info_agregado_uma_linha(self):
        # B2: um INFO por arquivo (era um por Fillet/Chamfer a cada rodada)
        _, report = self.geom("chamfer.FCStd")
        infos = [f for f in self.rules(report, "G03", "INFO") if "Chamfer" in f["msg"] or "Fillet" in f["msg"]]
        self.assertEqual(len(infos), 1, report)


class Contrato(unittest.TestCase):
    """Partes que rodam em qualquer host, inclusive no CI sem FreeCAD."""

    def test_nome_do_3mf_deterministico(self):
        self.assertEqual(
            export_3mf.out_name("soap_support", "Body", "PETG CF", 0.4, 0.2),
            "soap_support-Body-PETGCF-0.4-0.20.3mf",
        )
        self.assertEqual(export_3mf.out_name("p", "Body", "PLA", 0.25, 0.16), "p-Body-PLA-0.25-0.16.3mf")

    def test_out_default_e_out_ao_lado_do_fcstd(self):
        self.assertEqual(
            export_3mf.default_out("/home/x/proj/peca/peca.FCStd"), "/home/x/proj/peca/out"
        )

    def test_pares_declarados_parse(self):
        # `~N` = tolerancia de interferencia intencional em mm3
        self.assertEqual(fcgeom._parse_pairs("a:b, c:d"), [("a", "b", 0.0), ("c", "d", 0.0)])
        self.assertEqual(fcgeom._parse_pairs("a:b~5"), [("a", "b", 5.0)])
        self.assertEqual(fcgeom._parse_pairs("a:b"), [("a", "b", 0.0)])
        self.assertEqual(fcgeom._parse_pairs("a:b,c"), [("a", "b", 0.0)])
        self.assertEqual(fcgeom._parse_pairs("a:b~x"), [("a", "b", 0.0)])

    def test_fcgeom_fora_do_freecad_sai_2(self):
        r = subprocess.run(
            [sys.executable, str(FCGEOM), "x.FCStd", "--out", "x.json"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("fc.sh", r.stderr)


if __name__ == "__main__":
    unittest.main()
