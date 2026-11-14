#!/usr/bin/env python3
"""Lint geometrico do freecad-part (G01..G04). Roda DENTRO do FreeCADCmd:

    fc.sh scripts/fcgeom.py peca.FCStd --out ~/peca/out/peca.geom.json [--pairs a:b,c:d~5]

O G02 (interferencia) so vale para pares DECLARADOS em --pairs (Labels), os da
tabela de Interfaces do spec.md: em assembly, parafuso e peca se interpenetram
por projeto. Sem --pairs sai um unico INFO com a contagem de sobreposicoes.

`a:b` nao pode interferir; `a:b~N` declara interferencia INTENCIONAL de ate N mm3
(parafuso na rosca do mesmo par): dentro da tolerancia vira INFO, acima vira FAIL.

Saida: {"file", "freecad_version", "findings": [{rule, severity, object, msg}]},
o mesmo formato dos achados estaticos do fclint.py (que mescla com --geom).
Exit: 0 quando o JSON foi gravado (o FAIL vai no JSON; o fclint.py so mescla
com exit 0), 2 erro de uso.
Somente leitura no modelo. O --out precisa ficar dentro de $HOME: no flatpak o
sandbox nao ve o /tmp do host (a troca de arquivos morre em silencio).
"""

import json
import os
import sys

try:
    import FreeCAD as App
except ImportError:  # fora do FreeCADCmd: so o contrato de uso responde
    App = None

TOL = 1e-3  # mm
BODY_TYPES = {"PartDesign::Body", "Part::Feature", "Part::FeaturePython", "Part::Compound"}
Z_PROPS = {"PartDesign::Pad", "PartDesign::AdditiveBox"}


def _cli_args():
    """sys.argv sem o proprio script e sem o `--pass` que o fc.sh insere."""
    me = os.path.basename(__file__)
    return [a for a in sys.argv[1:] if a != "--pass" and os.path.basename(a) != me]


def _usage(msg=""):
    if msg:
        print("[fcgeom] " + msg, file=sys.stderr)
    print("uso: fcgeom.py <arquivo.FCStd> --out <saida.json dentro de $HOME> [--pairs a:b,c:d~N]", file=sys.stderr)
    return 2


def _num(value):
    """Float em mm do valor de celula (Quantity `=1.2 mm` ou numero puro)."""
    if hasattr(value, "Value"):
        return float(value.Value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value):
    return str(value).strip()


def _parse_pairs(spec):
    """`a:b,c:d~5` (Labels) -> [(a, b, tolerancia_mm3)].

    `~N` declara a interferencia intencional do par (parafuso na rosca): ate N mm3
    tolerado (INFO), acima disso FAIL. Sem `~N` a tolerancia e 0 (par nao interfere).
    """
    out = []
    for chunk in spec.split(","):
        first, _, rest = chunk.partition(":")
        second, _, tol = rest.partition("~")
        if not (first.strip() and second.strip()):
            continue
        try:
            tolerated = float(tol) if tol.strip() else 0.0
        except ValueError:
            tolerated = 0.0
        out.append((first.strip(), second.strip(), tolerated))
    return out


def _sheets(doc):
    return [o for o in doc.Objects if o.TypeId == "Spreadsheet::Sheet"]


def _sheet(doc, label):
    for s in _sheets(doc):
        if s.Label == label or s.Name == label:
            return s
    return None


def _aliases(sheet):
    """{alias: valor avaliado} da planilha.

    `sheet.cells` e um PropertySheet sem `.keys()`: a lista de celulas vem de
    getUsedCells (ou de PropertiesList, so no arquivo ja recomputado).
    """
    out = {}
    for cell in sheet.getUsedCells():
        alias = sheet.getAlias(cell)
        if alias:
            out[alias] = sheet.get(cell)
    return out


def _solids(doc):
    """(objetos de topo com solido, nº de App::Link ignorados).

    Link repete a geometria do alvo: contar os dois da `common` = volume cheio,
    ou seja, falso positivo garantido. O alvo ja esta na lista, entao o Link
    fica de fora (homelab_rack tem 20).
    """
    out, links = [], 0
    for obj in doc.Objects:
        if obj.TypeId == "App::Link":
            links += 1
            continue
        if obj.TypeId not in BODY_TYPES:
            continue
        shape = getattr(obj, "Shape", None)
        if shape and shape.Solids:
            out.append((obj, shape))
    return out, links


def _bbox_overlaps(a, b):
    return (
        a.XMin <= b.XMax
        and b.XMin <= a.XMax
        and a.YMin <= b.YMax
        and b.YMin <= a.YMax
        and a.ZMin <= b.ZMax
        and b.ZMin <= a.ZMax
    )


def _pad_axis(obj):
    """Eixo real do Pad: Direction declarada, senao a normal do perfil.

    Pad nasce com Direction (1,1,1) (nao unitario, inutil): so vale Direction de
    comprimento 1. O Length corre na normal do sketch, nao em Z global — era o
    falso positivo do G01 em pad deitado (`fork_grip_hex_pad.Length` em X).
    """
    direction = getattr(obj, "Direction", None)
    if direction is not None and abs(direction.Length - 1.0) < 1e-6:
        return direction
    profile = getattr(obj, "Profile", None) or ()
    sketch = profile[0] if profile else obj
    rotation = getattr(getattr(sketch, "Placement", None), "Rotation", None)
    if rotation is None:
        return App.Vector(0, 0, 1)
    return rotation.multVec(App.Vector(0, 0, 1))


def check_g01(doc, p_general, add):
    """Multiplos de line_w (paredes) e de layer_h (cotas Z e Length do Pad)."""
    if p_general is None:
        # ausencia nao e nao-multiplo: e caso nao verificado, como os demais INFO
        add("G01", "INFO", "p_general", "planilha p_general ausente: multiplos de line_w/layer_h nao verificados")
        return
    vals = _aliases(p_general)
    line_w = _num(vals.get("line_w"))
    layer_h = _num(vals.get("layer_h"))

    if line_w:
        for name, value in vals.items():
            n = _num(value)
            if "wall" not in name or n is None:
                continue
            lines = n / line_w
            if abs(lines - round(lines)) * line_w > TOL:
                add("G01", "WARN", name, f"{n:g} mm nao e multiplo de line_w ({line_w:g} mm): {lines:.3f} linhas")
    else:
        add("G01", "INFO", "p_general", "sem alias line_w: paredes nao verificadas")

    # multiples de camada so fazem sentido em Z, e Z depende da orientacao declarada
    orientation = _text(vals.get("orientation", "")) if "orientation" in vals else ""
    if not orientation:
        add("G01", "INFO", "p_general", "orientacao nao declarada (alias `orientation`): multiplos de layer_h nao verificados")
        return
    if not layer_h:
        add("G01", "INFO", "p_general", "sem alias layer_h: multiplos de camada nao verificados")
        return

    z_items = [(name, _num(value)) for name, value in vals.items()]
    z_items = [(n, v) for n, v in z_items if v is not None and (n.endswith("_z") or "_z_" in n)]
    off_axis = []  # Pad cujo comprimento corre fora de Z: a camada nao se aplica
    for obj in doc.Objects:
        if obj.TypeId not in Z_PROPS or "Length" not in obj.PropertiesList:
            continue
        if obj.TypeId == "PartDesign::Pad" and abs(_pad_axis(obj).z) < 1.0 - 1e-6:
            off_axis.append(obj.Label)
            continue
        z_items.append((f"{obj.Label}.Length", _num(obj.Length)))
    if off_axis:
        # uma linha agregada: Pad deitado nao vira WARN de camada, nem ruido por eixo
        add("G01", "INFO", "-",
            f"{len(off_axis)} Pad(s) com comprimento fora do eixo Z ({', '.join(sorted(off_axis))}): "
            "multiplos de layer_h nao se aplicam")
    for name, n in z_items:
        if n is None:
            continue
        layers = n / layer_h
        if abs(layers - round(layers)) * layer_h > TOL:
            add("G01", "WARN", name, f"{n:g} mm (Z) nao e multiplo de layer_h ({layer_h:g} mm): {layers:.3f} camadas")


def _bbox_pairs(solids):
    return [
        (a.Label, b.Label)
        for i, (a, sa) in enumerate(solids)
        for b, sb in solids[i + 1:]
        if _bbox_overlaps(sa.BoundBox, sb.BoundBox)
    ]


def check_g02(solids, pairs, add):
    """Interferencia (Shape.common > TOL) so nos pares declarados em --pairs."""
    if not pairs:
        n = len(_bbox_pairs(solids))
        add("G02", "INFO", "-", f"{n} par(es) com bbox sobreposta nao checados (declare em --pairs a:b)")
        return
    by_label = {a.Label: (a, sa) for a, sa in solids}
    by_label.update({a.Name: (a, sa) for a, sa in solids})
    for first, second, tolerated in pairs:
        left, right = by_label.get(first), by_label.get(second)
        if not left or not right:
            add("G02", "WARN", f"{first}/{second}",
                "par declarado nao resolve para dois solidos do documento")
            continue
        (a, sa), (b, sb) = left, right
        try:
            volume = sa.common(sb).Volume
        except Exception as exc:  # OCCT pode falhar em geometria degenerada
            add("G02", "WARN", f"{a.Label}/{b.Label}", f"Shape.common falhou: {exc}")
            continue
        if volume <= TOL:
            continue
        if tolerated > 0 and volume <= tolerated:
            add("G02", "INFO", f"{a.Label}/{b.Label}",
                f"interferencia intencional {volume:.3f} mm3 dentro da tolerancia ~{tolerated:g} mm3")
        else:
            above = f" (tolerancia ~{tolerated:g} mm3)" if tolerated > 0 else ""
            add("G02", "FAIL", f"{a.Label}/{b.Label}",
                f"interferencia entre solidos: {volume:.3f} mm3{above}")

def check_g03(doc, add):
    """Fillet/Chamfer: Shape valido e raio efetivo (pedido x limites do corpo)."""
    props, edged = [], []
    for obj in doc.Objects:
        if obj.TypeId not in ("PartDesign::Fillet", "PartDesign::Chamfer"):
            continue
        # Fillet usa Radius, Chamfer usa Size (foi o bug: chamfer nunca comparado)
        prop = next((p for p in ("Radius", "Size") if p in obj.PropertiesList), None)
        size = _num(obj.getPropertyByName(prop)) if prop else None
        # shortcut: a versao 1.1.x expoe Radius/Size unico (Base.Quantity); se um dia
        # houver raio por aresta, estas pistas delatam e a regra precisa mudar
        per_edge = [p for p in obj.PropertiesList if p.startswith(("RadiusPer", "Radii", "SizePer"))]
        if per_edge:
            edged.append(f"{obj.Label} ({', '.join(per_edge)})")
        props.append(f"{obj.TypeId.split('::')[-1]}.{prop or 'Radius/Size'}")
        shape = getattr(obj, "Shape", None)
        if not shape or not shape.Solids or not shape.isValid():
            add("G03", "WARN", obj.Label, "Shape invalido: o raio/chanfro nao fechou a geometria")
        base = getattr(obj, "Base", None)
        base_shape = base[0].Shape if base else None
        if size and base_shape and size > 0:
            bb = base_shape.BoundBox
            smallest = min(bb.XLength, bb.YLength, bb.ZLength)
            if size > 0.5 * smallest:
                add(
                    "G03",
                    "WARN",
                    obj.Label,
                    f"{prop} {size:g} mm > metade da menor dimensao ({smallest / 2:g} mm): pode nao ser o valor efetivo",
                )
    if props:
        # B2: um INFO por arquivo, nao um por dress-up (a sessao real via o mesmo
        # "Fillet.Radius = propriedade unica" em todas as rodadas)
        shapes = ", ".join(sorted(set(props)))
        detail = f"; por aresta em {', '.join(sorted(edged))}" if edged else " (propriedade unica)"
        version = ".".join(str(v) for v in App.Version()[:3])
        add("G03", "INFO", "-", f"{len(props)} Fillet/Chamfer com {shapes}{detail} no FreeCAD {version}")


def check_g04(solids, links, p_general, add):
    """bbox/volume por solido e dimensao no impresso (shrink)."""
    shrink = _num(_aliases(p_general).get("shrink")) if p_general is not None else None
    for obj, shape in solids:
        bb = shape.BoundBox
        add(
            "G04",
            "INFO",
            obj.Label,
            f"bbox {bb.XLength:.2f} x {bb.YLength:.2f} x {bb.ZLength:.2f} mm, volume {shape.Volume:.1f} mm3",
        )
        if shrink and abs(shrink - 1.0) > 1e-9:
            add(
                "G04",
                "INFO",
                obj.Label,
                f"shrink {shrink:g}: no impresso {bb.XLength * shrink:.2f} x "
                f"{bb.YLength * shrink:.2f} x {bb.ZLength * shrink:.2f} mm",
            )
    if links:
        add("G04", "INFO", "App::Link", f"{links} Link(s) ignorados: a geometria do alvo ja foi medida")


def run(path, pairs=None):
    doc = App.openDocument(path)
    findings = []

    def add(rule, severity, obj, msg):
        findings.append({"rule": rule, "severity": severity, "object": obj, "msg": msg})

    p_general = _sheet(doc, "p_general")
    solids, links = _solids(doc)
    check_g01(doc, p_general, add)
    check_g02(solids, pairs or [], add)
    check_g03(doc, add)
    check_g04(solids, links, p_general, add)
    App.closeDocument(doc.Name)

    findings.sort(key=lambda f: (f["rule"], f["object"], f["msg"]))
    return {
        "file": path,
        "freecad_version": ".".join(str(v) for v in App.Version()[:3]),
        "findings": findings,
    }


def main(argv):
    if App is None:
        return _usage("precisa rodar dentro do FreeCADCmd: use scripts/fc.sh")
    out, pairs, rest, argv = None, [], [], list(argv)
    while argv:
        arg = argv.pop(0)
        if arg in ("--out", "--pairs"):
            value = argv.pop(0) if argv else ""
            if arg == "--out":
                out = value
            else:
                pairs = _parse_pairs(value)
        elif arg.startswith("--out="):
            out = arg.split("=", 1)[1]
        elif arg.startswith("--pairs="):
            pairs = _parse_pairs(arg.split("=", 1)[1])
        else:
            rest.append(arg)
    if len(rest) != 1 or not out:
        return _usage()
    path = os.path.abspath(os.path.expanduser(rest[0]))
    out = os.path.abspath(os.path.expanduser(out))
    home = os.path.expanduser("~")
    if os.path.commonpath([home, out]) != home:
        return _usage(f"--out fora de $HOME ({out}): no flatpak o /tmp do host nao e visivel")
    if not os.path.isfile(path):
        return _usage(f"arquivo nao encontrado: {path}")

    report = run(path, pairs)
    os.makedirs(os.path.dirname(out) or home, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    counts = {s: sum(1 for f in report["findings"] if f["severity"] == s) for s in ("FAIL", "WARN", "INFO")}
    print(f"fcgeom: {path} -> {out} (FAIL={counts['FAIL']} WARN={counts['WARN']} INFO={counts['INFO']})")
    return 0


# O FreeCADCmd executa o script com __name__ = nome do arquivo, nunca "__main__":
# por isso a guarda tambem olha App (import pelos testes nao executa main).
if App is not None or __name__ == "__main__":
    sys.exit(main(_cli_args()))
