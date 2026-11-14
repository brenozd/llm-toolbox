"""Contrato do fccheck.sh: lint+geom em um comando, export opcional, corrida.

O lint e substituido por um stub (`FCCHECK_LINT`) e o export pelo seu
(`FCCHECK_EXPORT`): o teste roda sem FreeCAD e mede a orquestracao, nao o lint.
Um caso com FreeCAD real confirma que o --export grava os .3mf.
"""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).parent
FCCHECK = SCRIPTS / "fccheck.sh"
FC = SCRIPTS / "fc.sh"

# stub que apenas devolve o exit pedido em $STUB_RC e opcionalmente mexe no arquivo
STUB = """#!/bin/sh
# STUB_TOUCH simula um save concorrente mexendo no .FCStd durante o lint
for a in "$@"; do
	case $a in
	*.FCStd) [ -n "${STUB_TOUCH:-}" ] && printf 'x\\n' >>"$a" ;;
	esac
done
case " $* " in
*" --geom "*) ;;
*) echo "[stub] sem --geom: $*" >&2; exit 9 ;;
esac
echo "stub lint: $*"
exit "${STUB_RC:-0}"
"""


class Fccheck(unittest.TestCase):
    def setUp(self):
        tmp = pathlib.Path(tempfile.mkdtemp(dir=os.path.expanduser("~"), prefix="fc_test_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.dir = tmp
        self.doc = tmp / "peca.FCStd"
        self.doc.write_text("modelo")
        self.stub = tmp / "stub.sh"
        self.stub.write_text(STUB)
        self.stub.chmod(0o755)

    def run_check(self, *args, env=None):
        base = dict(os.environ)
        base["FCCHECK_LINT"] = "/bin/sh " + str(self.stub)
        base.pop("FCCHECK_EXPORT", None)
        base.update(env or {})
        return subprocess.run(
            ["/bin/sh", str(FCCHECK), *args], capture_output=True, text=True, timeout=300, env=base
        )

    def test_sem_argumento_ou_arquivo_inexistente_sai_2(self):
        r = self.run_check()
        self.assertEqual(r.returncode, 2)
        self.assertIn("uso:", r.stderr)
        r = self.run_check(str(self.dir / "nao_existe.FCStd"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("nao encontrado", r.stderr)

    def test_passa_opcoes_ao_lint_e_resume(self):
        r = self.run_check(str(self.doc), "--pairs", "a:b,b:c~8", "--baseline", str(self.dir / "b.json"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--geom --pairs a:b,b:c~8 --baseline", r.stdout)
        self.assertIn("[fccheck] %s: ok" % self.doc, r.stdout)
        self.assertNotIn("AVISO", r.stderr)

    def test_fail_do_lint_propaga(self):
        r = self.run_check(str(self.doc), env={"STUB_RC": "1"})
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("FAIL", r.stdout)

    def test_corrida_no_save_avisa_e_sai_3(self):
        r = self.run_check(str(self.doc), env={"STUB_TOUCH": "1"})
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("mudou durante a execucao", r.stderr)
        self.assertIn("refaca o check", r.stderr)

    def test_export_roda_so_com_flag(self):
        stub = self.dir / "export.sh"
        stub.write_text('#!/bin/sh\necho "[export] $*"\n')
        stub.chmod(0o755)
        env = {"FCCHECK_EXPORT": "/bin/sh " + str(stub)}
        r = self.run_check(str(self.doc), env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("[export]", r.stdout)
        r = self.run_check(str(self.doc), "--export", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[export] %s --per-body" % self.doc, r.stdout)
        self.assertIn("export 3MF feito", r.stdout)


class ComFreeCAD(unittest.TestCase):
    def setUp(self):
        tmp = pathlib.Path(tempfile.mkdtemp(dir=os.path.expanduser("~"), prefix="fc_test_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.dir = tmp

    def test_export_grava_um_3mf_por_body(self):
        fc = subprocess.run(["/bin/sh", str(FC), "--version"], capture_output=True, text=True, timeout=120)
        if fc.returncode != 0:
            self.skipTest("sem FreeCAD neste host")
        builder = self.dir / "build.py"
        builder.write_text(
            "import FreeCAD as App\n"
            "doc = App.newDocument('d')\n"
            "sh = doc.addObject('Spreadsheet::Sheet', 'p_general')\n"
            "for i, (a, v) in enumerate([('material', 'PETG'), ('nozzle', '0.4'), ('layer_h', '0.20 mm')], 1):\n"
            "    sh.set('A' + str(i), a); sh.set('B' + str(i), v); sh.setAlias('B' + str(i), a)\n"
            "for name in ('body_um', 'body_dois'):\n"
            "    b = doc.addObject('PartDesign::Body', name)\n"
            "    add = b.newObject('PartDesign::AdditiveBox', 'Box')\n"
            "    add.Length, add.Width, add.Height = 20.0, 10.0, 4.0\n"
            "doc.recompute(); doc.saveAs(%r)\n" % str(self.dir / "peca.FCStd")
        )
        subprocess.run(["/bin/sh", str(FC), str(builder)], capture_output=True, text=True, timeout=300)
        doc = self.dir / "peca.FCStd"
        r = subprocess.run(
            ["/bin/sh", str(FCCHECK), str(doc), "--export"], capture_output=True, text=True, timeout=600
        )
        # o documento sintetico tem FAIL de lint de proposito: aqui so o export conta
        self.assertIn("export 3MF feito", r.stdout, r.stdout + r.stderr)
        names = sorted(p.name for p in (self.dir / "out").glob("*.3mf"))
        self.assertEqual(
            names,
            ["peca-body_dois-PETG-0.4-0.20.3mf", "peca-body_um-PETG-0.4-0.20.3mf"],
            r.stdout + r.stderr,
        )


if __name__ == "__main__":
    unittest.main()
