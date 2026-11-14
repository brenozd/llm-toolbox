#!/usr/bin/env python3
"""Testes do fclint.py — zip e XML sintéticos em tempdir, nenhum binário no repo."""

import builtins
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fclint  # noqa: E402


def build_xml(objs):
    """objs: [{name,type,label,exprs,cells,constraints,attach}] -> Document.xml."""
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<Document SchemaVersion="4" ProgramVersion="1.1R45039 (Git)">', "  <Objects>"]
    for i, o in enumerate(objs):
        out.append(f'    <Object type={quoteattr(o["type"])} name={quoteattr(o["name"])} id="{i}" />')
    out.append(f'  </Objects>\n  <ObjectData Count="{len(objs)}">')
    for o in objs:
        out.append(f'    <Object name={quoteattr(o["name"])}>\n      <Properties Count="5">')
        out.append('        <Property name="Label" type="App::PropertyString">'
                   f'<String value={quoteattr(o.get("label", o["name"]))}/></Property>')
        out.append('        <Property name="ExpressionEngine" type="App::PropertyExpressionEngine">')
        out.append(f'          <ExpressionEngine count="{len(o.get("exprs", []))}">')
        for path, expr in o.get("exprs", []):
            out.append(f'            <Expression path={quoteattr(path)} expression={quoteattr(expr)} />')
        out.append("          </ExpressionEngine>\n        </Property>")
        out.append('        <Property name="cells" type="Spreadsheet::PropertySheet">')
        out.append(f'          <Cells Count="{len(o.get("cells", []))}">')
        for addr, content, alias in o.get("cells", []):
            a = f" alias={quoteattr(alias)}" if alias else ""
            out.append(f'            <Cell address={quoteattr(addr)} content={quoteattr(content)}{a} />')
        out.append("          </Cells>\n        </Property>")
        out.append('        <Property name="Constraints" type="Sketcher::PropertyConstraintList">')
        out.append(f'          <ConstraintList count="{len(o.get("constraints", []))}">')
        for name, ctype in o.get("constraints", []):
            out.append(f'            <Constrain Name={quoteattr(name)} Type="{ctype}" IsDriving="1" />')
        out.append("          </ConstraintList>\n        </Property>")
        out.append('        <Property name="AttachmentSupport" type="App::PropertyLinkSubList">')
        out.append(f'          <LinkSubList count="{len(o.get("attach", []))}">')
        for obj, sub in o.get("attach", []):
            out.append(f'            <Link obj={quoteattr(obj)} sub={quoteattr(sub)} />')
        out.append("          </LinkSubList>\n        </Property>")
        out.append("      </Properties>\n    </Object>")
    out.append("  </ObjectData>\n</Document>")
    return "\n".join(out)


def sheet(name, cells, label=None):
    return {"name": name, "type": "Spreadsheet::Sheet", "label": label or name, "cells": cells}


def sketch(name, constraints=(), exprs=(), label=None, attach=()):
    return {"name": name, "type": "Sketcher::SketchObject", "label": label or name,
            "constraints": list(constraints), "exprs": list(exprs), "attach": list(attach)}


GENERAL = sheet("p_general", [("A1", "'alias", None), ("B1", "'valor", None), ("C1", "'unidade", None)]
                + [(f"A{i}", f"'{a}", None) for i, a in enumerate(fclint.REQUIRED_GENERAL, start=2)]
                + [(f"B{i}", "=1 mm", a) for i, a in enumerate(fclint.REQUIRED_GENERAL, start=2)]
                + [(f"C{i}", "mm" if a != "material" else "text", None)
                   for i, a in enumerate(fclint.REQUIRED_GENERAL, start=2)])


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, objs, name="t.FCStd"):
        path = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Document.xml", build_xml(objs))
            z.writestr("GuiDocument.xml", "<Document/>")
        return path

    def rules(self, objs, orphans=False):
        path = self.write(objs)
        return [f["rule"] for f in fclint.lint_doc(fclint.parse_doc(path), orphans=orphans)]

    def run_main(self, argv):
        return fclint.main(argv)


class TestRules(Base):
    def test_l01_label(self):
        ok = self.rules([sketch("case_wall_sk", label="case_wall_sk")])
        self.assertNotIn("L01", ok)
        bad = [sketch("Wall"), sketch("CaseWallSk", label="CaseWallSk"),
               sketch("case_wall", label="case_wall")]          # maiúscula, sem tipo
        dup = [sketch("a", label="case_wall_sk"), sketch("b", label="case_wall_sk")]
        for objs in (bad, dup):
            self.assertIn("L01", self.rules(objs))
        # classe fora da lista = WARN, planilha p_/d_ não é achado
        path = self.write([{"name": "m", "type": "PartDesign::Mirrored", "label": "Mirrored"}
                           | {"exprs": [], "cells": [], "constraints": [], "attach": []}, GENERAL])
        fs = [f for f in fclint.lint_doc(fclint.parse_doc(path)) if f["rule"] == "L01"]
        self.assertEqual([f["severity"] for f in fs], ["WARN"])

    def test_l02_sheet_name_label(self):
        self.assertNotIn("L02", self.rules([sheet("p_general", [], label="p_general")]))
        self.assertIn("L02", self.rules([sheet("Spreadsheet001", [], label="p_general")]))

    def test_l03_cell_address(self):
        ok = self.rules([GENERAL, sketch("case_wall_sk", exprs=[(".Constraints.wall_h", "<<p_general>>.line_w")])])
        self.assertNotIn("L03", ok)
        for expr in ("<<p_general>>.B2", "$p_general.B14", "=File#<<p_general>>.B3"):
            self.assertIn("L03", self.rules([GENERAL, sketch("case_wall_sk", exprs=[("Length", expr)])]), expr)

    def test_l04_orphan_alias(self):
        objs = [GENERAL, sketch("case_wall_sk", exprs=[(".Constraints.wall_h", "<<p_general>>.nozzle")])]
        self.assertNotIn("L04", self.rules(objs))                  # desligada por default
        self.assertIn("L04", self.rules(objs, orphans=True))       # 5 órfãos de 6
        used = [GENERAL, sketch("case_wall_sk", exprs=[("Length", "<<p_general>>.line_w")])]
        orphans = [f for f in fclint.lint_doc(fclint.parse_doc(self.write(used)), orphans=True)
                   if f["rule"] == "L04"]
        self.assertTrue(all("line_w" not in f["msg"] for f in orphans))
        self.assertEqual(len(orphans), len(fclint.REQUIRED_GENERAL) - 1)

    def test_l05_alias_missing(self):
        objs = [GENERAL, sketch("case_wall_sk", exprs=[("Length", "<<p_general>>.nope")])]
        self.assertIn("L05", self.rules(objs))
        # alvo não-planilha, referência externa e endereço de célula não são alias (endereço é L03)
        for expr in ("<<case_wall_sk>>.Constraints.wall_h",
                     "=File#<<p_general>>.whatever",
                     "<<p_general>>.B2"):
            two = [GENERAL, sketch("case_wall_sk", exprs=[("Length", expr)])]
            self.assertNotIn("L05", self.rules(two), expr)

    def test_l06_unnamed_dimensional(self):
        self.assertNotIn("L06", self.rules([sketch("case_wall_sk", constraints=[("wall_h", "6")])]))
        for ctype in ("6", "7", "8", "9", "11", "18", "17"):
            self.assertIn("L06", self.rules([sketch("case_wall_sk", constraints=[("", ctype)])]), ctype)
        # whitelist: coincident/vertical/horizontal/parallel/pointonobject/internal alignment
        for ctype in ("1", "2", "3", "4", "13", "14", "15"):
            self.assertNotIn("L06", self.rules([sketch("case_wall_sk", constraints=[("", ctype)])]), ctype)

    def test_l07a_position_ref(self):
        ok = self.rules([sketch("case_wall_sk", constraints=[("wall_h", "6")],
                                exprs=[("Length", "<<case_wall_sk>>.Constraints.wall_h * 2")])])
        self.assertNotIn("L07a", ok)
        for path, expr in (("Constraints[9]", "12 mm"), (".Constraints.wall_h", ".Constraints[9]"),
                           ("Length", "<<case_wall_sk>>.Edge3 + 2 mm")):
            self.assertIn("L07a", self.rules([sketch("case_wall_sk", exprs=[(path, expr)])]), expr)
        # path é alvo, expressão é o valor: os dois lados contam (golden bathroom_hook = 2)
        fs = [f for f in fclint.lint_doc(fclint.parse_doc(self.write(
            [sketch("case_wall_sk", exprs=[("Constraints[22]", ".Constraints.wall_h"),
                                           ("Constraints[28]", "<<sk2>>.Constraints.height * 0.3")])])))
              if f["rule"] == "L07a"]
        self.assertEqual(len(fs), 2)

    def test_l08_attachment(self):
        good = [sketch("case_wall_sk", attach=[("Origin", "XZ_Plane")])]
        self.assertNotIn("L08", self.rules(good))
        for sub in ("Face12", "Face1541", "Edge3", "Vertex2", "XY_Plane#.", "Face12#."):
            r = self.rules([sketch("case_wall_sk", attach=[("Pad", sub)])])
            self.assertIn("L08", r, sub) if not sub.startswith("XY_Plane") else self.assertNotIn("L08", r, sub)
        self.assertIn("L08", self.rules([sketch("case_wall_sk", attach=[("Pad", "")])]))
        # A1: plano/eixo/ponto da origem com sub vazio É o datum, não geometria gerada
        for name, cls in (("XY_Plane", "App::Plane"), ("XZ_Plane001", "App::Plane"),
                          ("X_Axis", "App::Line"), ("Origin", "App::Origin")):
            objs = [{"name": name, "type": cls}, sketch("case_wall_sk", attach=[(name, "")])]
            self.assertNotIn("L08", self.rules(objs), name)

    def test_l08_face_gerada_continua_acusando(self):
        # o par do A1: plano da origem cala, aresta/face gerada do Pad acusa
        self.assertIn("L08", self.rules([sketch("case_wall_sk", attach=[("Pad", "Face8")])]))

    def test_l01_body_aceita_bdy(self):
        def findings(label):
            path = self.write([{"name": "Body", "type": "PartDesign::Body", "label": label}])
            return [f for f in fclint.lint_doc(fclint.parse_doc(path)) if f["rule"] == "L01"]

        # 0.2: `<peca>_bdy` e `<peca>_<funcao>_bdy`; `_body` do acervo 0.1 também passa
        for label in ("grip_bdy", "fork_grip_bdy", "fork_grip_body"):
            self.assertEqual(findings(label), [], label)
        # Body sem lexema de tipo nenhum: WARN (não FAIL como os 7 tipos de 0.1)
        r = findings("fork_grip")
        self.assertEqual([f["severity"] for f in r], ["WARN"], r)
        self.assertIn("bdy", r[0]["msg"])

    def test_l09_p_general_aliases(self):
        self.assertNotIn("L09", self.rules([GENERAL]))
        short = sheet("p_general", [("A2", "'nozzle", None), ("B2", "=0.4 mm", "nozzle")])
        r = [f for f in fclint.lint_doc(fclint.parse_doc(self.write([short])))
             if f["rule"] == "L09"]
        self.assertEqual(len(r), len(fclint.REQUIRED_GENERAL) - 1)
        self.assertTrue(all(f["severity"] == "FAIL" for f in r))
        # presença, nunca valor: shrink = 1.0 é correto
        self.assertNotIn("L09", self.rules([GENERAL]))

    def test_l10_unit(self):
        base = [("A1", "'alias", None), ("B1", "'valor", None), ("C1", "'unidade", None)]
        ok = sheet("p_lid", base + [("A2", "'lid_w", None), ("B2", "=12.5 mm", "lid_w"), ("C2", "mm", None),
                                    ("A3", "'holes", None), ("B3", "4", "holes"), ("C3", "-", None)])
        self.assertNotIn("L10", self.rules([ok]))
        bad = sheet("p_lid", base + [("A2", "'lid_w", None), ("B2", "12.5", "lid_w"), ("C2", "mm", None)])
        self.assertIn("L10", self.rules([bad]))
        # fórmula e layout legado (sem coluna unidade) não acusam
        formula = sheet("p_lid", base + [("A2", "'lid_w", None), ("B2", "=2*1 mm", "lid_w"), ("C2", "mm", None)])
        legacy = sheet("p_lid", [("A1", "'alias", None), ("B2", "2", "u_n"), ("C2", "'1U height", None)])
        for doc in (formula, legacy):
            self.assertNotIn("L10", self.rules([doc]))


class TestCli(Base):
    def test_selftest(self):
        self.assertEqual(self.run_main(["--selftest"]), 0)

    def test_exit_codes(self):
        clean = self.write([GENERAL])
        self.assertEqual(self.run_main([clean]), 0)
        bad = self.write([sheet("Spreadsheet001", [], label="p_general")], "bad.FCStd")
        self.assertEqual(self.run_main([bad]), 1)
        self.assertEqual(self.run_main([os.path.join(self.tmp, "nope.FCStd")]), 2)
        self.assertEqual(self.run_main([]), 2)
        open(os.path.join(self.tmp, "broken.FCStd"), "wb").write(b"not a zip")
        self.assertEqual(self.run_main([os.path.join(self.tmp, "broken.FCStd")]), 2)

    def test_json_dir_and_warn_only(self):
        self.write([sketch("case_wall_sk", attach=[("Pad", "Face12")])], "a.FCStd")
        self.write([GENERAL], "b.FCStd")
        out = io.StringIO()
        stdout, sys.stdout = sys.stdout, out
        try:
            code = self.run_main([self.tmp, "--json"])
        finally:
            sys.stdout = stdout
        self.assertEqual(code, 0)                    # só WARN
        data = json.loads(out.getvalue())
        self.assertEqual(data["totals"]["FAIL"], 0)
        self.assertEqual(len(data["files"]), 2)
        self.assertTrue(any(f["rule"] == "L08" for f in data["files"][0]["findings"] + data["files"][1]["findings"]))

    def test_dica_de_baseline_com_warn(self):
        # M3: WARN sem baseline ganha a dica do ratchet; exit code não muda
        warn = self.write([sketch("case_wall_sk", attach=[("Pad", "Face12")])], "w.FCStd")

        def capture(argv):
            buf = io.StringIO()
            stdout, sys.stdout = sys.stdout, buf
            try:
                return self.run_main(argv), buf.getvalue()
            finally:
                sys.stdout = stdout

        code, out = capture([warn])
        self.assertEqual(code, 0)
        self.assertIn("--update-baseline", out)
        base = os.path.join(self.tmp, "b.json")
        self.assertNotIn("--update-baseline", capture([warn, "--baseline", base, "--update-baseline"])[1])
        _, ratcheted = capture([warn, "--baseline", base])
        self.assertNotIn("--update-baseline", ratcheted)

    def test_baseline_ratchet(self):
        bad = self.write([sheet("Spreadsheet001", [], label="p_general")])
        base = os.path.join(self.tmp, "baseline.json")
        self.assertEqual(self.run_main([bad, "--baseline", base, "--update-baseline"]), 1)
        self.assertTrue(os.path.exists(base))
        self.assertEqual(self.run_main([bad, "--baseline", base]), 0)          # ratchet
        worse = self.write([sheet("Spreadsheet001", [], label="p_general"),
                            sheet("Spreadsheet002", [], label="p_door")], "worse.FCStd")
        self.assertEqual(self.run_main([worse, "--baseline", base]), 1)        # regressão nova

    def test_update_baseline_exige_baseline(self):
        # --update-baseline sem --baseline gravaria no CWD (que pode ser o acervo)
        path = self.write([GENERAL])
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            self.assertEqual(self.run_main([path, "--update-baseline"]), 2)
            self.assertEqual(sorted(os.listdir(self.tmp)), ["t.FCStd"])
        finally:
            os.chdir(cwd)

    def test_baseline_key_e_caminho_completo(self):
        # acervo tem basename repetido (v1/bob.FCStd, v2/bob.FCStd): a baseline de
        # um não pode mascarar a regressão do outro
        base = os.path.join(self.tmp, "baseline.json")
        one = self.write([sheet("Spreadsheet001", [], label="p_general")], "v1/bob.FCStd")
        two = self.write([sheet("Spreadsheet001", [], label="p_general")], "v2/bob.FCStd")
        self.assertEqual(self.run_main([one, "--baseline", base, "--update-baseline"]), 1)
        self.assertEqual(self.run_main([one, "--baseline", base]), 0)         # ratchet
        self.assertEqual(self.run_main([two, "--baseline", base]), 1)         # homônimo

    def test_geom_json_temporario_nao_colide_entre_homonimos(self):
        # v1/bob.FCStd e v2/bob.FCStd: o JSON temporario do --geom nao pode
        # ser o mesmo arquivo (um sobrescreveria o outro)
        one = self.write([GENERAL], "v1/bob.FCStd")
        two = self.write([GENERAL], "v2/bob.FCStd")
        outs = []

        def fake_run(cmd, **kw):
            target = cmd[cmd.index("--out") + 1]
            outs.append(target)
            with open(target, "w", encoding="utf-8") as fh:
                json.dump({"file": cmd[3], "freecad_version": "test", "findings": []}, fh)
            return subprocess.CompletedProcess(cmd, 0)

        real = fclint.subprocess.run
        fclint.subprocess.run = fake_run
        try:
            self.run_main([one, "--geom"])
            self.run_main([two, "--geom"])
        finally:
            fclint.subprocess.run = real
        self.assertEqual(len(outs), 2)
        self.assertNotEqual(outs[0], outs[1])

    def test_geom_merges_mocked(self):
        path = self.write([GENERAL])
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            target = cmd[cmd.index("--out") + 1]          # simula o fcgeom.py
            with open(target, "w", encoding="utf-8") as fh:
                json.dump({"file": path, "freecad_version": "test",
                           "findings": [{"rule": "G02", "severity": "FAIL", "object": "Body",
                                         "msg": "interferência"}]}, fh)
            return subprocess.CompletedProcess(cmd, 0)

        real = fclint.subprocess.run
        fclint.subprocess.run = fake_run
        try:
            code = self.run_main([path, "--geom", "--pairs", "Body:lid"])
        finally:
            fclint.subprocess.run = real
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("fcgeom.py", calls[0][2])
        self.assertEqual(calls[0][3], path)
        self.assertIn("Body:lid", calls[0])          # --pairs é repassado ao fcgeom.py
        self.assertTrue(calls[0][calls[0].index("--out") + 1].startswith(os.path.expanduser("~")))

        def boom(cmd, **kw):
            raise subprocess.CalledProcessError(2, cmd, stderr="Nada foi instalado: FreeCADCmd ausente")

        fclint.subprocess.run = boom
        err, out = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                code = self.run_main([path, "--geom", "--json"])
        finally:
            fclint.subprocess.run = real
        self.assertEqual(code, 0)               # geom indisponível não bloqueia
        self.assertIn("geom não verificado", err.getvalue())
        self.assertIn("Nada foi instalado", err.getvalue())
        for text in (err.getvalue(), out.getvalue()):
            self.assertNotIn("G00", text)       # G00 não existe: não se inventa finding

    def test_never_opens_for_write(self):
        path = self.write([GENERAL, sketch("case_wall_sk", exprs=[("Length", "<<p_general>>.nope")])])
        before = open(path, "rb").read()
        mtime = os.stat(path).st_mtime_ns
        listing = sorted(os.listdir(self.tmp))

        def guard(file, mode="r", *a, **kw):
            if any(ch in mode for ch in "wax+"):
                raise AssertionError(f"fclint abriu para escrita: {file} ({mode})")
            return real_open(file, mode, *a, **kw)

        real_open = builtins.open
        builtins.open = guard
        try:
            self.assertEqual(self.run_main([path]), 1)
            self.assertEqual(self.run_main([path, "--json"]), 1)
            self.assertEqual(self.run_main(["--selftest"]), 0)
        finally:
            builtins.open = real_open
        self.assertEqual(open(path, "rb").read(), before)
        self.assertEqual(os.stat(path).st_mtime_ns, mtime)
        self.assertEqual(sorted(os.listdir(self.tmp)), listing)


if __name__ == "__main__":
    unittest.main()
