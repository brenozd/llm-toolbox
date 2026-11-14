#!/usr/bin/env python3
"""Exporta um Body do .FCStd para 3MF com nome deterministico. Roda via fc.sh:

    fc.sh scripts/export_3mf.py peca.FCStd [--out ~/peca/out] [--piece LABEL]

Sem --out o destino e `out/` ao lado do .FCStd do projeto (nunca a pasta de
entrada: o acervo e somente leitura).

Nome: <projeto>-<peca>-<material>-<bico>-<camada>.3mf, lido da planilha
`p_general` (aliases material, nozzle, layer_h). Bico e camada com formatacao
fixa (0.4 / 0.20) para o nome nao variar com o float; material sem espaco nem
acento. Exit: 0 ok, 1 3MF gravado mas invalido, 2 erro de uso.
"""

import os
import re
import sys
import zipfile

try:
    import FreeCAD as App
    import Mesh
    import MeshPart
except ImportError:  # fora do FreeCADCmd: so out_name() e importavel
    App = Mesh = MeshPart = None

DEFLECTION = 0.05  # mm: desvio de corda da malha exportada


def fmt_nozzle(value):
    """0.4 -> "0.4", 0.25 -> "0.25"."""
    s = f"{value:.2f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


def default_out(path):
    """`out/` ao lado do .FCStd do projeto — nunca a propria pasta de entrada."""
    return os.path.join(os.path.dirname(os.path.abspath(os.path.expanduser(path))), "out")


def fmt_layer(value):
    """0.2 -> "0.20"."""
    return f"{value:.2f}"


def _slug(value, keep):
    s = re.sub(r"[^%s]" % keep, "", str(value).strip())
    return s or "x"


def out_name(project, piece, material, nozzle, layer_h):
    return "-".join(
        [
            _slug(project, "0-9A-Za-z_.-"),
            _slug(piece, "0-9A-Za-z_.-"),
            _slug(material, "0-9A-Za-z"),
            fmt_nozzle(nozzle),
            fmt_layer(layer_h),
        ]
    ) + ".3mf"


def _cli_args():
    """sys.argv sem o proprio script e sem o `--pass` que o fc.sh insere."""
    me = os.path.basename(__file__)
    return [a for a in sys.argv[1:] if a != "--pass" and os.path.basename(a) != me]


def _usage(msg=""):
    if msg:
        print("[export_3mf] " + msg, file=sys.stderr)
    print("uso: export_3mf.py <arquivo.FCStd> [--out DIR] [--piece LABEL]", file=sys.stderr)
    return 2


def _num(value):
    if hasattr(value, "Value"):
        return float(value.Value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _param(sheet, alias):
    """Valor avaliado do alias, ou 'falta'."""
    cell = sheet.getCellFromAlias(alias) if sheet is not None else None
    return sheet.get(cell) if cell else "falta"


def main(argv):
    if App is None:
        return _usage("precisa rodar dentro do FreeCADCmd: use scripts/fc.sh")
    out_dir, piece, rest, argv = None, None, [], list(argv)
    while argv:
        arg = argv.pop(0)
        if arg in ("--out", "--piece"):
            value = argv.pop(0) if argv else None
            if arg == "--out":
                out_dir = value
            else:
                piece = value
        elif arg.startswith("--out="):
            out_dir = arg.split("=", 1)[1]
        elif arg.startswith("--piece="):
            piece = arg.split("=", 1)[1]
        else:
            rest.append(arg)
    if len(rest) != 1:
        return _usage()
    path = os.path.abspath(os.path.expanduser(rest[0]))
    if not os.path.isfile(path):
        return _usage(f"arquivo nao encontrado: {path}")

    doc = App.openDocument(path)
    sheet = next(
        (o for o in doc.Objects if o.TypeId == "Spreadsheet::Sheet" and "p_general" in (o.Label, o.Name)),
        None,
    )
    if sheet is None:
        App.closeDocument(doc.Name)
        return _usage(f"sem planilha p_general em {path}")

    material = str(_param(sheet, "material")).strip().lstrip("'")
    nozzle = _num(_param(sheet, "nozzle"))
    layer_h = _num(_param(sheet, "layer_h"))
    missing = [n for n, v in (("material", material), ("nozzle", nozzle), ("layer_h", layer_h)) if v == "falta" or v is None]
    if missing:
        App.closeDocument(doc.Name)
        return _usage(f"p_general sem os aliases: {', '.join(missing)}")

    if piece is None:
        bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
        piece = bodies[0].Label if bodies else os.path.splitext(os.path.basename(path))[0]
    body = next((o for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Label == piece), None)
    shape = body.Shape if body is not None else None
    if not shape or not shape.Solids:
        App.closeDocument(doc.Name)
        return _usage(f"sem Body solido chamado {piece!r} em {path}")

    project = os.path.splitext(os.path.basename(path))[0]
    folder = os.path.abspath(os.path.expanduser(out_dir)) if out_dir else default_out(path)
    target = os.path.join(folder, out_name(project, piece, material, nozzle, layer_h))
    os.makedirs(os.path.dirname(target), exist_ok=True)

    feature = doc.addObject("Mesh::Feature", "export_mesh")
    feature.Mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=DEFLECTION, AngularDeflection=0.3, Relative=False)
    doc.recompute()
    Mesh.export([feature], target)
    App.closeDocument(doc.Name)

    if not os.path.isfile(target):
        return _usage(f"o FreeCAD nao gravou {target}")
    try:
        names = zipfile.ZipFile(target).namelist()
    except zipfile.BadZipFile as exc:
        print(f"[export_3mf] {target} nao e um zip valido: {exc}", file=sys.stderr)
        return 1
    if not any(n.endswith("3dmodel.model") for n in names):
        print(f"[export_3mf] {target} sem 3D/3dmodel.model: {names}", file=sys.stderr)
        return 1
    print(f"export_3mf: {target} ({os.path.getsize(target)} bytes, {len(names)} entradas)")
    return 0


# O FreeCADCmd executa o script com __name__ = nome do arquivo, nunca "__main__":
# por isso a guarda tambem olha App (import pelos testes nao executa main).
if App is not None or __name__ == "__main__":
    sys.exit(main(_cli_args()))
