"""templates/build_sheets.py: gera um .FCStd que o fclint.py aceita sem L02/L05/L10.

Sem FreeCAD o caso vira `skip` explicito (o CI roda em imagem sem binario).
O destino tem que ficar sob $HOME: o flatpak nao ve o /tmp do host.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = pathlib.Path(__file__).resolve().parent.parent
FC = SKILL / "scripts" / "fc.sh"
BUILD = SKILL / "templates" / "build_sheets.py"
LINT = SKILL / "scripts" / "fclint.py"


class BuildSheets(unittest.TestCase):
    def setUp(self):
        tmp = pathlib.Path(tempfile.mkdtemp(dir=os.path.expanduser("~"), prefix="fc_test_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.out = tmp / "peca.FCStd"

    def run_fc(self, *args):
        return subprocess.run(
            ["/bin/sh", str(FC), *args], capture_output=True, text=True, timeout=300
        )

    def test_sem_argumento_sai_2(self):
        r = self.run_fc(str(BUILD))
        if "Nada foi instalado" in r.stderr:  # sem FreeCAD: fc.sh nem chega no script
            self.skipTest("sem FreeCAD neste host")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("uso:", r.stderr)

    def test_gera_fcstd_aceito_pelo_lint(self):
        r = self.run_fc("--version")
        if r.returncode != 0:
            self.skipTest("sem FreeCAD neste host: " + r.stderr.strip().splitlines()[0])
        r = self.run_fc(str(BUILD), "--pass", str(self.out))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.out.exists(), r.stdout)

        lint = subprocess.run(
            [sys.executable, str(LINT), str(self.out)], capture_output=True, text=True
        )
        self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)
        for regra in ("L01", "L02", "L05", "L09", "L10"):
            self.assertNotIn(regra, lint.stdout, lint.stdout)

    def test_recusa_sobrescrever_fcstd_existente(self):
        # reexecutar a fase 3 depois da modelagem apagaria a geometria (fase 4)
        r = self.run_fc("--version")
        if r.returncode != 0:
            self.skipTest("sem FreeCAD neste host: " + r.stderr.strip().splitlines()[0])
        self.out.write_bytes(b"modelo da fase 4")
        r = self.run_fc(str(BUILD), "--pass", str(self.out))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("ja existe", r.stderr)
        self.assertEqual(self.out.read_bytes(), b"modelo da fase 4")

    def test_update_acrescenta_planilhas_sem_recriar(self):
        # migracao de projeto existente: abre o que ja existe, grava em OUTRO arquivo
        r = self.run_fc("--version")
        if r.returncode != 0:
            self.skipTest("sem FreeCAD neste host: " + r.stderr.strip().splitlines()[0])
        r = self.run_fc(str(BUILD), "--pass", str(self.out))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        antes = self.out.read_bytes()
        novo = self.out.parent / "peca_sheets.FCStd"
        r = self.run_fc(str(BUILD), "--update", str(self.out))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(novo.exists(), r.stdout)
        self.assertEqual(self.out.read_bytes(), antes, "o original nao pode ser tocado")

        lint = subprocess.run(
            [sys.executable, str(LINT), str(novo)], capture_output=True, text=True
        )
        self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)
        for regra in ("L01", "L02", "L05", "L09", "L10"):
            self.assertNotIn(regra, lint.stdout, lint.stdout)

    def test_update_recusa_sobrescrever_o_original(self):
        r = self.run_fc("--version")
        if r.returncode != 0:
            self.skipTest("sem FreeCAD neste host: " + r.stderr.strip().splitlines()[0])
        r = self.run_fc(str(BUILD), "--pass", str(self.out))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        antes = self.out.read_bytes()
        r = self.run_fc(str(BUILD), "--update", str(self.out), "--out", str(self.out))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("nunca sobrescreve o original", r.stderr)
        self.assertEqual(self.out.read_bytes(), antes)


if __name__ == "__main__":
    unittest.main()
