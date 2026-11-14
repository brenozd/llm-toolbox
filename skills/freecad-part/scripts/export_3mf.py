#!/usr/bin/env python3
"""Exporta o(s) Body(s) do .FCStd para 3MF com nome deterministico. Roda via fc.sh:

    fc.sh scripts/export_3mf.py peca.FCStd [--out ~/peca/out]
        [--per-body] [--piece LABEL]...

Sem --out o destino e `out/` ao lado do .FCStd do projeto (nunca a pasta de
entrada: o acervo e somente leitura).

Pecas: por padrao sai UM 3MF com todos os Bodies (o que se imprime junto);
`--per-body` grava um 3MF por Body (1 Body = 1 arquivo, o caso de duas pecas no
mesmo .FCStd); `--piece LABEL` (repetivel) restringe a lista. Nome:
<projeto>-<peca>-<material>-<bico>-<camada>.3mf — com todos os Bodies juntos a
peca e `all`. Material/bico/camada vem da planilha `p_general` (aliases
material, nozzle, layer_h), com formatacao fixa (0.4 / 0.20) para o nome nao
variar com o float e sem espaco nem acento. Exit: 0 ok, 1 3MF gravado mas
invalido, 2 erro de uso.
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
    print(
        "uso: export_3mf.py <arquivo.FCStd> [--out DIR] [--per-body] [--piece LABEL]...\n"
        "  padrao: um 3MF com todos os Bodies | --per-body: um 3MF por Body\n"
        "  nome: <projeto>-<peca>-<material>-<bico>-<camada>.3mf (peca = 'all' quando junta)",
        file=sys.stderr,
    )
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


def select_bodies(doc, labels):
    """Bodies escolhidos (todos se `labels` vazio) e os Labels que nao existem."""
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    if not labels:
        return [b for b in bodies if b.Shape and b.Shape.Solids], []
    wanted = [b for b in bodies if b.Label in labels or b.Name in labels]
    found = {b.Label for b in wanted} | {b.Name for b in wanted}
    missing = [name for name in labels if name not in found]
    solid = [b for b in wanted if b.Shape and b.Shape.Solids]
    missing += [b.Label for b in wanted if not (b.Shape and b.Shape.Solids)]
    return solid, missing


def mesh_feature(doc, bodies):
    """Um Mesh::Feature com todos os Bodies do grupo (o .3mf grava a lista)."""
    feature = doc.addObject("Mesh::Feature", "export_mesh")
    shape = bodies[0].Shape if len(bodies) == 1 else bodies[0].Shape.multiFuse([b.Shape for b in bodies[1:]])
    feature.Mesh = MeshPart.meshFromShape(
        Shape=shape, LinearDeflection=DEFLECTION, AngularDeflection=0.3, Relative=False
    )
    return feature


def check_3mf(target):
    """0 quando o arquivo e um 3MF (zip com 3D/3dmodel.model), 1 quando nao."""
    if not os.path.isfile(target):
        print(f"[export_3mf] o FreeCAD nao gravou {target}", file=sys.stderr)
        return 1
    try:
        names = zipfile.ZipFile(target).namelist()
    except zipfile.BadZipFile as exc:
        print(f"[export_3mf] {target} nao e um zip valido: {exc}", file=sys.stderr)
        return 1
    if not any(n.endswith("3dmodel.model") for n in names):
        print(f"[export_3mf] {target} sem 3D/3dmodel.model: {names}", file=sys.stderr)
        return 1
    print(f"export_3mf: {target} ({os.path.getsize(target)} bytes, {len(names)} entradas)", flush=True)
    return 0


def main(argv):
    if App is None:
        return _usage("precisa rodar dentro do FreeCADCmd: use scripts/fc.sh")
    out_dir, pieces, per_body, rest, argv = None, [], False, [], list(argv)
    while argv:
        arg = argv.pop(0)
        if arg in ("--out", "--piece"):
            value = argv.pop(0) if argv else None
            if arg == "--out":
                out_dir = value
            else:
                pieces.append(value)
        elif arg == "--per-body":
            per_body = True
        elif arg.startswith("--out="):
            out_dir = arg.split("=", 1)[1]
        elif arg.startswith("--piece="):
            pieces.append(arg.split("=", 1)[1])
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

    project = os.path.splitext(os.path.basename(path))[0]
    bodies, missing = select_bodies(doc, pieces)
    if missing:
        App.closeDocument(doc.Name)
        return _usage(f"sem Body solido chamado {', '.join(missing)} em {path}")
    if not bodies:
        App.closeDocument(doc.Name)
        return _usage(f"sem Body solido em {path}")

    folder = os.path.abspath(os.path.expanduser(out_dir)) if out_dir else default_out(path)
    groups = [[b] for b in bodies] if per_body else [bodies]
    targets = []
    for group in groups:
        piece = group[0].Label if len(group) == 1 else "all"
        targets.append((group, os.path.join(folder, out_name(project, piece, material, nozzle, layer_h))))
    os.makedirs(folder, exist_ok=True)

    features = []
    for group, target in targets:
        features.append(mesh_feature(doc, group))
    doc.recompute()
    rc = 0
    for feature, (_, target) in zip(features, targets):
        Mesh.export([feature], target)
        rc = max(rc, check_3mf(target))
    App.closeDocument(doc.Name)
    return rc


# O FreeCADCmd executa o script com __name__ = nome do arquivo, nunca "__main__":
# por isso a guarda tambem olha App (import pelos testes nao executa main).
if App is not None or __name__ == "__main__":
    sys.exit(main(_cli_args()))
