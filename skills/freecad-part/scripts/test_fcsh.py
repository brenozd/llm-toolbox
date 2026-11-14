"""Contrato do fc.sh: deteccao em cascata, --version e exit 2 sem FreeCAD.

Nao precisa de FreeCAD instalado: os caminhos de falha rodam em qualquer host
e o caso feliz vira `skip` explicito quando nenhuma via esta disponivel.
"""

import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

FC = pathlib.Path(__file__).with_name("fc.sh")


def run(*args, env=None):
    full = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/")}
    full.update(env or {})
    return subprocess.run(
        ["/bin/sh", str(FC), *args], capture_output=True, text=True, env=full, timeout=180
    )


class FcSh(unittest.TestCase):
    def test_freacmd_inexistente_sai_2(self):
        r = run("--version", env={"FREECADCMD": "/nao/existe/FreeCADCmd"})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("/nao/existe/FreeCADCmd", r.stderr)

    def test_sem_nenhuma_via_sai_2_com_mensagem(self):
        # PATH sem binarios e sem AppImage em $HOME: so sobra a mensagem de erro
        r = run("--version", env={"PATH": "/nao/existe", "HOME": "/nao/existe"})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("Nada foi instalado automaticamente", r.stderr)

    def test_sem_argumentos_sai_2(self):
        self.assertEqual(run().returncode, 2)

    def test_argumentos_chegam_ao_script_com_duas_opcoes(self):
        # o FreeCADCmd entrega UM argumento por `--pass`; sem um --pass por
        # argumento, `--out X --pairs a:b` aborta com "unrecognised option"
        r = run("--version")
        if r.returncode == 2:
            self.skipTest("sem FreeCAD neste host: " + r.stderr.strip().splitlines()[0])
        tmp = pathlib.Path(tempfile.mkdtemp(dir=os.path.expanduser("~"), prefix="fc_test_args_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        probe, record = tmp / "probe_args.py", tmp / "args.txt"
        probe.write_text("import sys\nopen(%r, 'w').write('\\n'.join(sys.argv[1:]))\n" % str(record))
        r = run(str(probe), "--out", "/x/y.json", "--pairs", "a:b,c:d")
        self.assertEqual(r.returncode, 0, r.stderr)
        args = [a for a in record.read_text().splitlines()
                if a != "--pass" and not a.endswith("probe_args.py")]
        self.assertEqual(args, ["--out", "/x/y.json", "--pairs", "a:b,c:d"], r.stdout + r.stderr)

    def test_version_imprime_metodo_e_versao(self):
        r = run("--version")
        if r.returncode == 2:
            self.skipTest("sem FreeCAD neste host: " + r.stderr.strip().splitlines()[0])
        self.assertEqual(r.returncode, 0, r.stderr)
        m = re.search(r"metodo=(\w+) .*versao=(\d+\.\d+(?:\.\d+)?)", r.stdout)
        self.assertIsNotNone(m, r.stdout)
        self.assertIn(m.group(1), {"env", "path", "appimage", "flatpak", "snap"})
        if int(m.group(2).split(".")[0]) < 1:
            self.assertIn("AVISO", r.stderr)


if __name__ == "__main__":
    unittest.main()
