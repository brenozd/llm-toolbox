#!/usr/bin/env python3
"""Medidas de um .FCStd em UM comando. Roda DENTRO do FreeCADCmd:

    fc.sh scripts/fcmeasure.py peca.FCStd [--faces] [--section x=5] [--dist a:b] [--json]

Sem opcao imprime, por solido: bbox, volume, area, nº de solidos e de faces.
`--faces` lista as faces PLANAS por eixo (posicao no eixo + extensao), que e
como se le groove, folga e separacao sem sondagem ad-hoc. `--section x=5`
corta o solido no plano e imprime a area e os intervalos de material nos outros
dois eixos (a separacao entre grooves sai daqui). `--dist a:b` mede a menor
distancia entre dois solidos e a interferencia (volume em comum). `--json` sai
em JSON para script. Aceita Label ou Name; exit: 0 ok, 2 erro de uso.
"""

import json
import os
import sys

try:
    import FreeCAD as App
    import Part
except ImportError:  # fora do FreeCADCmd: so _parse_kv/_merge sao importaveis
    App = Part = None

BODY_TYPES = {"PartDesign::Body", "Part::Feature", "Part::FeaturePython", "Part::Compound"}
AXES = "xyz"


def _cli_args():
    """sys.argv sem o proprio script e sem o `--pass` que o fc.sh insere."""
    me = os.path.basename(__file__)
    return [a for a in sys.argv[1:] if a != "--pass" and os.path.basename(a) != me]


def _usage(msg=""):
    if msg:
        print("[fcmeasure] " + msg, file=sys.stderr)
    print(
        "uso: fcmeasure.py <arquivo.FCStd> [--faces] [--section eixo=valor] [--dist A:B] [--json]",
        file=sys.stderr,
    )
    return 2


def _parse_kv(spec, sep):
    """`x=5` / `a:b` -> (parte0, parte1) com strip; None se malformado."""
    first, found, second = str(spec).partition(sep)
    if not found or not first.strip() or not second.strip():
        return None
    return first.strip().lower(), second.strip()


def _merge(intervals):
    """Intervalos sobrepostos viram um so: [[0, 10], [20, 30]]."""
    out = []
    for start, end in sorted(intervals):
        if out and start <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return [[round(s, 3), round(e, 3)] for s, e in out]


def _solids(doc):
    """Solido + objeto, ignorando App::Link (geometria do alvo ja esta na lista)."""
    out = []
    for obj in doc.Objects:
        if obj.TypeId == "App::Link" or obj.TypeId not in BODY_TYPES:
            continue
        shape = getattr(obj, "Shape", None)
        if shape and shape.Solids:
            out.append((obj, shape))
    return out


def _planar_faces(shape):
    """{eixo: [(posicao, est_a, est_b)]} das faces planas normais a um eixo."""
    out = {a: [] for a in AXES}
    for face in shape.Faces:
        surf = getattr(face, "Surface", None)
        if surf is None or surf.TypeId != "Part::GeomPlane":
            continue
        axis = max(range(3), key=lambda i: abs(surf.Axis[i]))
        if abs(surf.Axis[axis]) < 0.999:
            continue  # plano inclinado nao e cota de eixo
        bb = face.BoundBox
        ext = [bb.XLength, bb.YLength, bb.ZLength]
        out[AXES[axis]].append(
            (round(surf.Position[axis], 3), round(ext[(axis + 1) % 3], 3), round(ext[(axis + 2) % 3], 3))
        )
    for axis in out:
        out[axis].sort()
    return out


def _section(shape, axis, value):
    """Area do corte e intervalos de material nos outros dois eixos."""
    vector = App.Vector(*[1.0 if i == axis else 0.0 for i in range(3)])
    area, per_axis = 0.0, {a: [] for a in AXES if a != AXES[axis]}
    try:
        wires = shape.slice(vector, value)
    except Exception as exc:  # secao que nao corta / geometria degenerada
        return {"error": str(exc)}
    for wire in wires:
        try:
            area += Part.Face(wire).Area
        except Exception:  # wire aberto: a area do bbox e pior que nada
            pass
        bb = wire.BoundBox
        low = (bb.XMin, bb.YMin, bb.ZMin)
        high = (bb.XMax, bb.YMax, bb.ZMax)
        for i, axis_name in enumerate(AXES):
            if axis_name in per_axis:
                per_axis[axis_name].append((low[i], high[i]))
    return {
        "area": round(area, 3),
        "intervals": {a: _merge(iv) for a, iv in per_axis.items()},
    }


def _find(solids, name):
    for obj, shape in solids:
        if obj.Label == name or obj.Name == name:
            return obj, shape
    return None, None


def measure(path, want_faces=False, sections=(), dists=()):
    doc = App.openDocument(path)
    try:
        solids = _solids(doc)
        by_name = {obj.Label: (obj, sh) for obj, sh in solids}
        by_name.update({obj.Name: (obj, sh) for obj, sh in solids})
        report = {"file": path, "freecad_version": ".".join(str(v) for v in App.Version()[:3]), "bodies": []}
        for obj, shape in solids:
            bb = shape.BoundBox
            row = {
                "object": obj.Label,
                "bbox": [round(bb.XLength, 3), round(bb.YLength, 3), round(bb.ZLength, 3)],
                "volume": round(shape.Volume, 3),
                "area": round(shape.Area, 3),
                "solids": len(shape.Solids),
                "faces": len(shape.Faces),
            }
            if want_faces:
                row["faces_by_axis"] = _planar_faces(shape)
            report["bodies"].append(row)
        report["sections"] = []
        for obj, shape in solids:
            for axis_name, value in sections:
                report["sections"].append(
                    {
                        "body": obj.Label,
                        "axis": axis_name,
                        "at": value,
                        **_section(shape, AXES.index(axis_name), value),
                    }
                )
        report["dists"] = []
        for first, second in dists:
            left, shape_a = by_name.get(first, (None, None))
            right, shape_b = by_name.get(second, (None, None))
            if shape_a is None or shape_b is None:
                report["dists"].append({"a": first, "b": second, "error": "solido nao encontrado"})
                continue
            try:
                distance = shape_a.distToShape(shape_b)[0]
                common = shape_a.common(shape_b).Volume
            except Exception as exc:
                report["dists"].append({"a": left.Label, "b": right.Label, "error": str(exc)})
                continue
            report["dists"].append(
                {"a": left.Label, "b": right.Label, "distance": round(distance, 3), "common": round(common, 3)}
            )
        return report
    finally:
        App.closeDocument(doc.Name)


def render(report):
    lines = ["fcmeasure: %s (FreeCAD %s)" % (report["file"], report["freecad_version"])]
    for row in report["bodies"]:
        lines.append(
            "body %s: bbox %g x %g x %g mm | volume %g mm3 | area %g mm2 | %d solido(s), %d face(s)"
            % (row["object"], *row["bbox"], row["volume"], row["area"], row["solids"], row["faces"])
        )
        for axis in AXES:
            faces = row.get("faces_by_axis", {}).get(axis, [])
            if faces:
                lines.append(
                    "  faces %s: %s"
                    % (axis, ", ".join("%g (%gx%g)" % f for f in faces))
                )
    for sec in report["sections"]:
        if "error" in sec:
            lines.append(
                "section %s %s=%g: falhou (%s)" % (sec["body"], sec["axis"], sec["at"], sec["error"])
            )
            continue
        parts = ", ".join("%s %s" % (a, iv) for a, iv in sorted(sec["intervals"].items()))
        lines.append(
            "section %s %s=%g: area %g mm2 | %s" % (sec["body"], sec["axis"], sec["at"], sec["area"], parts)
        )
    for dist in report["dists"]:
        if "error" in dist:
            lines.append("dist %s:%s: %s" % (dist["a"], dist["b"], dist["error"]))
            continue
        lines.append(
            "dist %s:%s: %g mm | interferencia %g mm3" % (dist["a"], dist["b"], dist["distance"], dist["common"])
        )
    return "\n".join(lines)


def main(argv):
    if App is None:
        return _usage("precisa rodar dentro do FreeCADCmd: use scripts/fc.sh")
    want_faces, as_json, sections, dists, rest = False, False, [], [], []
    argv = list(argv)
    while argv:
        arg = argv.pop(0)
        if arg == "--faces":
            want_faces = True
        elif arg == "--json":
            as_json = True
        elif arg.startswith(("--section=", "--dist=")):
            arg, value = arg.split("=", 1)
            argv.insert(0, value)
            argv.insert(0, arg)
        elif arg in ("--section", "--dist"):
            spec = argv.pop(0) if argv else ""
            pair = _parse_kv(spec, "=" if arg == "--section" else ":")
            if pair is None:
                return _usage("argumento invalido: %s %r" % (arg, spec))
            if arg == "--section":
                if pair[0] not in AXES:
                    return _usage("eixo invalido em --section: %r (use x, y ou z)" % pair[0])
                try:
                    sections.append((pair[0], float(pair[1])))
                except ValueError:
                    return _usage("valor invalido em --section: %r" % pair[1])
            else:
                dists.append(pair)
        else:
            rest.append(arg)
    if len(rest) != 1:
        return _usage()
    path = os.path.abspath(os.path.expanduser(rest[0]))
    if not os.path.isfile(path):
        return _usage("arquivo nao encontrado: " + path)

    report = measure(path, want_faces=want_faces, sections=sections, dists=dists)
    print(json.dumps(report, ensure_ascii=False, indent=1) if as_json else render(report), flush=True)
    return 0


# O FreeCADCmd executa o script com __name__ = nome do arquivo, nunca "__main__":
# por isso a guarda tambem olha App (import pelos testes nao executa main).
if App is not None or __name__ == "__main__":
    sys.exit(main(_cli_args()))
