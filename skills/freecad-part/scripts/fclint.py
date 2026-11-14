#!/usr/bin/env python3
"""fclint — lint estático de .FCStd lendo Document.xml (zipfile + xml.etree, somente leitura).

Regras L01..L10: references/lint-rules.md. Saída texto ou --json.
Exit: 0 limpo (ou só WARN), 1 achado FAIL, 2 erro de uso.

Uso:
  fclint.py <arquivo.FCStd|dir>... [--json] [--baseline FILE] [--update-baseline]
            [--geom [--pairs A:B,...]] [--orphans] [--selftest]
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET

# L01 — os 7 tipos de naming.md §"Os 7 tipos" e a classe FreeCAD que os exige.
TYPE_BY_CLASS = {
    "Sketcher::SketchObject": "sk",
    "PartDesign::Pad": "pad",
    "PartDesign::Revolution": "pad",
    "PartDesign::AdditivePipe": "pad",
    "PartDesign::AdditiveLoft": "pad",
    "PartDesign::Pocket": "pkt",
    "PartDesign::Hole": "pkt",
    "PartDesign::Groove": "pkt",
    "PartDesign::SubtractivePipe": "pkt",
    "PartDesign::Fillet": "fil",
    "PartDesign::Chamfer": "chm",
    "Part::LocalCoordinateSystem": "lcs",
    "PartDesign::CoordinateSystem": "lcs",
    "Part::DatumPlane": "dp",
    "PartDesign::Plane": "dp",
}
# L01 — 0.2: PartDesign::Body tem tipo próprio (`bdy`). `body` continua aceito: o
# acervo 0.1 rotulou Body de `<peca>_body` e renomear não é pré-requisito de lint.
BODY_CLASS = "PartDesign::Body"
ACCEPTED_LEXEMES = {"bdy": ("bdy", "body")}
# Filhos do Origin e containers: nunca nomeados pelo usuário, ignorados por L01.
SKIP_CLASSES = {"App::Origin", "App::Line", "App::Plane", "App::Point"}
# L08 — plano/eixo/ponto de origem ou datum: `sub` vazio aponta o próprio datum,
# não uma face/aresta/vértice gerado (era o WARN em 100% dos sketches da origem).
DATUM_CLASSES = {
    "App::Origin", "App::Plane", "App::Line", "App::Point",
    "Part::DatumPlane", "Part::DatumLine", "Part::DatumPoint",
    "PartDesign::Plane", "PartDesign::Line", "PartDesign::Point",
}
LEXEME = re.compile(r"^[a-z][a-z0-9_]*$")
SHEET_LABEL = re.compile(r"^[pd]_[a-z0-9_]+$")

# L06 — whitelist de Sketcher::ConstraintType (dimensional exige Name).
DIMENSIONAL_TYPES = {"6", "7", "8", "9", "11", "18", "17"}
# L09 — aliases mínimos de p_general.
REQUIRED_GENERAL = ("nozzle", "line_w", "layer_h", "material", "tol_xy", "shrink")

# L03 — endereço de célula: <<Sheet>>.B2 / $Sheet.B2.
CELL_REF = re.compile(r"(?:<<[^<>]+>>|\$[A-Za-z_]\w*)\s*\.+\s*\$?([A-Z]{1,3}\d{1,7})\b")
# L05 — referência a alias: <<Label>>.nome. Endereço de célula é do L03, não do L05.
ALIAS_REF = re.compile(r"<<([^<>]+)>>\s*\.\s*([A-Za-z_]\w*)")
CELL_ADDRESS = re.compile(r"[A-Z]{1,3}\d{1,7}$")
# L07a — referência por posição/index numa expressão.
POSITION_REF = re.compile(r"Constraints\[\d+\]|\b(?:Edge|Face|Vertex)\d+\b")
BARE_NUMBER = re.compile(r"^\s*-?\d+(?:\.\d+)?\s*$")


def finding(rule, severity, obj, msg):
    return {"rule": rule, "severity": severity, "object": obj, "msg": msg}


def parse_doc(path):
    """Lê Document.xml de um .FCStd. Somente leitura: zipfile abre em 'r'."""
    with zipfile.ZipFile(path, "r") as z:
        root = ET.fromstring(z.read("Document.xml"))
    objs = {}
    for o in root.findall("./Objects/Object"):
        objs[o.get("name")] = {
            "name": o.get("name"), "type": o.get("type"), "label": None,
            "exprs": [], "cells": [], "constraints": [], "attach": [],
        }
    for od in root.findall("./ObjectData/Object"):
        o = objs.get(od.get("name"))
        if o is None:
            continue
        for p in od.findall("./Properties/Property"):
            n = p.get("name")
            if n == "Label":
                s = p.find("./String")
                o["label"] = "" if s is None else s.get("value", "")
            elif n == "ExpressionEngine":
                for e in p.findall("./ExpressionEngine/Expression"):
                    o["exprs"].append((e.get("path", ""), e.get("expression", "")))
            elif n == "cells":
                for c in p.findall("./Cells/Cell"):
                    o["cells"].append((c.get("address", ""), c.get("content", ""), c.get("alias")))
            elif n == "Constraints":
                for c in p.findall("./ConstraintList/Constrain"):
                    o["constraints"].append((c.get("Name") or "", c.get("Type", "")))
            elif n == "AttachmentSupport":
                for link in p.findall("./LinkSubList/Link"):
                    o["attach"].append((link.get("obj", ""), link.get("sub", "")))
    for o in objs.values():
        if not o["label"]:
            o["label"] = o["name"]
    return {"file": path, "objects": list(objs.values()),
            "by_name": objs, "by_label": {o["label"]: o for o in objs.values()}}


def aliases(sheet):
    return {a for _, _, a in sheet["cells"] if a}


def sheets(doc):
    return [o for o in doc["objects"] if o["type"] == "Spreadsheet::Sheet"]


# ---------------------------------------------------------------- regras

def l01(doc):
    """Label fora do padrão de naming.md, ou duplicado."""
    out = []
    for o in doc["objects"]:
        cls, label = o["type"], o["label"]
        if cls in SKIP_CLASSES:
            continue
        if cls == "Spreadsheet::Sheet":
            if not SHEET_LABEL.match(label):
                out.append(finding("L01", "WARN", label,
                                   f"label de planilha '{label}' não é p_<comp>/d_<comp>/p_general"))
            continue
        want = TYPE_BY_CLASS.get(cls) or ("bdy" if cls == BODY_CLASS else None)
        sev = "FAIL" if cls in TYPE_BY_CLASS else "WARN"  # Body e classe fora da lista 0.1
        if not LEXEME.match(label):
            out.append(finding("L01", sev, label,
                               f"label '{label}' fora de [a-z][a-z0-9_]* (classe {cls})"))
        elif want and not set(label.split("_")) & set(ACCEPTED_LEXEMES.get(want, (want,))):
            out.append(finding("L01", sev, label,
                               f"label '{label}' sem o lexema de tipo '{want}' (classe {cls})"))
    seen = {}
    for o in doc["objects"]:
        if o["label"] in seen:
            out.append(finding("L01", "FAIL", o["label"],
                               f"label duplicado: {seen[o['label']]} e {o['name']}"))
        else:
            seen[o["label"]] = o["name"]
    return out


def l02(doc):
    """Spreadsheet::Sheet com Name != Label."""
    return [finding("L02", "FAIL", o["label"],
                    f"Name '{o['name']}' != Label '{o['label']}' — Name não é renomeável, recriar")
            for o in sheets(doc) if o["name"] != o["label"]]


def l03(doc):
    """Expressão com endereço de célula (<<Sheet>>.B2, $Sheet.B2)."""
    out = []
    for o in doc["objects"]:
        for path, expr in o["exprs"]:
            m = CELL_REF.search(expr)
            if m:
                out.append(finding("L03", "FAIL", o["label"],
                                   f"{path} = '{expr}' usa endereço de célula '{m.group(1)}' — usar alias"))
    return out


def l04(doc):
    """Alias definido e nunca usado (WARN, desligada por default)."""
    used = set()
    for o in doc["objects"]:
        for _, expr in o["exprs"]:
            for m in ALIAS_REF.finditer(expr):
                used.add((m.group(1), m.group(2)))
    out = []
    for s in sheets(doc):
        for a in sorted(aliases(s)):
            if (s["label"], a) not in used:
                out.append(finding("L04", "WARN", s["label"], f"alias órfão '{a}' (nunca usado)"))
    return out


def l05(doc):
    """Alias usado e inexistente (só quando o alvo resolve para Spreadsheet::Sheet)."""
    out = []
    for o in doc["objects"]:
        for path, expr in o["exprs"]:
            if "#" in expr:
                continue  # referência externa =File#<<p_general>>.alias
            for m in ALIAS_REF.finditer(expr):
                if CELL_ADDRESS.match(m.group(2)):
                    continue  # `<<Sheet>>.B2` é endereço de célula: L03 já acusa
                target = doc["by_label"].get(m.group(1))
                if target is None or target["type"] != "Spreadsheet::Sheet":
                    continue
                if m.group(2) not in aliases(target):
                    out.append(finding("L05", "FAIL", o["label"],
                                       f"{path} = '{expr}' usa '{m.group(1)}.{m.group(2)}' inexistente"))
    return out


def l06(doc):
    """Constraint dimensional sem Name."""
    out = []
    for o in doc["objects"]:
        for i, (name, ctype) in enumerate(o["constraints"]):
            if ctype in DIMENSIONAL_TYPES and not name:
                out.append(finding("L06", "FAIL", o["label"],
                                   f"constraint dimensional [{i}] (Type {ctype}) sem Name"))
    return out


def l07a(doc):
    """Referência por posição (Constraints[N], Edge3, Face7) — no path alvo ou na expressão."""
    out = []
    for o in doc["objects"]:
        for path, expr in o["exprs"]:
            m = POSITION_REF.search(f"{path} {expr}")
            if m:
                out.append(finding("L07a", "WARN", o["label"],
                                   f"{path} = '{expr}' referencia por posição '{m.group(0)}' — usar nome"))
    return out


def l08(doc):
    """Sketch/datum anexado a face, aresta ou vértice de geometria gerada."""
    out = []
    for o in doc["objects"]:
        for obj, sub in o["attach"]:
            norm = re.sub(r"\d+$", "", sub.replace("#", "").rstrip("."))
            target = doc["by_name"].get(obj)
            if norm in ("", "Point") and target and target["type"] in DATUM_CLASSES:
                continue  # plano/eixo/ponto da origem: sub vazio é o próprio datum
            if norm in ("", "Face", "Edge", "Vertex", "Point"):
                out.append(finding("L08", "WARN", o["label"],
                                   f"anexado a '{obj}' sub='{sub}' (geometria gerada) — usar plano da origem"))
    return out


def l09(doc):
    """p_general sem os aliases mínimos."""
    out = []
    for s in sheets(doc):
        if s["label"] != "p_general":
            continue
        have = aliases(s)
        for a in REQUIRED_GENERAL:
            if a not in have:
                out.append(finding("L09", "FAIL", s["label"], f"alias mínimo '{a}' ausente"))
    return out


def l10(doc):
    """Valor numérico sem unidade na coluna 'unidade = mm' (só literal sem '=')."""
    out = []
    for s in sheets(doc):
        grid = {}
        for addr, content, _ in s["cells"]:
            m = re.match(r"^([A-Z]+)(\d+)$", addr)
            if m:
                grid[(m.group(1), int(m.group(2)))] = content.lstrip("'")
        if not grid:
            continue
        cols = {}
        for (col, row), text in grid.items():
            if row == 1 and text.strip().lower() in ("unidade", "unit", "valor", "value"):
                cols.setdefault(text.strip().lower(), col)
        unit_col = cols.get("unidade") or cols.get("unit")
        val_col = cols.get("valor") or cols.get("value") or "B"
        if not unit_col:
            continue  # layout legado (sem coluna unidade) não é acusado
        for (col, row), unit in grid.items():
            if col != unit_col or row == 1 or unit.strip() != "mm":
                continue
            val = grid.get((val_col, row), "")
            if val.startswith("="):
                continue  # fórmula herda a unidade
            if BARE_NUMBER.match(val):
                out.append(finding("L10", "FAIL", s["label"],
                                   f"célula {val_col}{row} = '{val}' sem unidade (linha em mm)"))
    return out


RULES = {"L01": l01, "L02": l02, "L03": l03, "L04": l04, "L05": l05,
         "L06": l06, "L07a": l07a, "L08": l08, "L09": l09, "L10": l10}


def lint_doc(doc, orphans=False):
    out = []
    for code, fn in RULES.items():
        if code == "L04" and not orphans:
            continue
        out.extend(fn(doc))
    return out


# ---------------------------------------------------------------- geom

def run_fcgeom(fcstd, pairs=""):
    """Roda fc.sh scripts/fcgeom.py <fcstd> --out <json em $HOME> e devolve os findings.

    `pairs` é o spec cru do `--pairs` (`a:b,c:d~5`): a tolerância `~N` é do fcgeom.
    Sem geometria (sem FreeCAD no host, fc.sh exit 2) não há finding: só a
    mensagem no stderr — o `G*` não verificado não vira regra inventada.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(os.path.expanduser("~"), ".cache", "freecad-lint")
    os.makedirs(out_dir, exist_ok=True)
    # hash do caminho real: homonimos (v1/bob.FCStd, v2/bob.FCStd) nao dividem JSON
    tag = hashlib.sha1(os.path.realpath(fcstd).encode("utf-8")).hexdigest()[:16]
    out = os.path.join(out_dir, tag + ".geom.json")
    cmd = ["sh", os.path.join(here, "fc.sh"), os.path.join(here, "fcgeom.py"), fcstd, "--out", out]
    if pairs:
        cmd += ["--pairs", pairs]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        with open(out, "r", encoding="utf-8") as fh:
            return json.load(fh).get("findings", [])
    except (subprocess.CalledProcessError, OSError, ValueError) as exc:
        lines = (getattr(exc, "stderr", "") or str(exc) or "?").strip().splitlines()
        print(f"[fclint] geom não verificado em {fcstd}: {lines[-1] if lines else '?'}", file=sys.stderr)
        return []
    finally:
        if os.path.exists(out):
            os.remove(out)


# ---------------------------------------------------------------- baseline

def key(fpath, f):
    # caminho completo resolvido: o acervo tem basenames repetidos (v1/bob.FCStd,
    # v2/bob.FCStd) e basename deixaria um mascarar a regressão do outro
    return f"{os.path.realpath(fpath)}|{f['rule']}|{f['object']}|{f['msg']}"


def apply_baseline(results, baseline):
    """Ratchet: achados já no baseline não bloqueiam; só regressão nova conta."""
    remaining = dict(baseline)
    for fpath, findings in results:
        for f in findings:
            k = key(fpath, f)
            if remaining.get(k, 0) > 0:
                remaining[k] -= 1
                f["baselined"] = True
    return results


def baseline_of(results):
    counts = {}
    for fpath, findings in results:
        for f in findings:
            k = key(fpath, f)
            counts[k] = counts.get(k, 0) + 1
    return counts


# ---------------------------------------------------------------- CLI

def expand(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                out.extend(os.path.join(root, n) for n in sorted(files) if n.endswith(".FCStd"))
        else:
            out.append(p)
    return out


def selftest():
    """Autochecagem mínima embutida (o teste real é test_fclint.py)."""
    doc = {"file": "x", "objects": [
        {"name": "Spreadsheet", "type": "Spreadsheet::Sheet", "label": "p_general",
         "exprs": [], "constraints": [], "attach": [],
         "cells": [("A1", "'alias", None), ("B2", "=1.2 mm", "line_w")]},
    ], "by_name": {}, "by_label": {}}
    doc["by_label"] = {o["label"]: o for o in doc["objects"]}
    rules = {f["rule"] for f in lint_doc(doc)}
    assert "L02" in rules, rules          # Name != Label
    assert "L09" in rules, rules          # p_general incompleto
    assert "L04" not in rules, rules      # L04 nasce desligada
    assert "L04" in {f["rule"] for f in lint_doc(doc, orphans=True)}, "L04 não liga com --orphans"
    assert "L10" not in rules, rules      # sem coluna unidade, layout legado não acusa
    print("selftest OK")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fclint.py", description="lint estático de .FCStd")
    ap.add_argument("paths", nargs="*", help="arquivo .FCStd ou diretório")
    ap.add_argument("--json", action="store_true", help="saída JSON")
    ap.add_argument("--baseline", metavar="FILE", help="ratchet: só regressão nova bloqueia")
    ap.add_argument("--update-baseline", action="store_true", help="grava o baseline atual (exige --baseline)")
    ap.add_argument("--geom", action="store_true", help="soma achados de fcgeom.py via fc.sh")
    ap.add_argument("--pairs", metavar="A:B,...", default=None,
                    help="com --geom: pares de Labels do G02 (`a:b` não pode interferir; "
                         "`a:b~N` tolera até N mm³ de interferência intencional)")
    ap.add_argument("--orphans", action="store_true", help="liga L04 (alias órfão, WARN)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        selftest()
        return 0
    if not args.paths:
        ap.print_usage(sys.stderr)
        print("erro: informe ao menos um .FCStd ou diretório", file=sys.stderr)
        return 2
    if args.update_baseline and not args.baseline:
        print("erro: --update-baseline exige --baseline FILE (nunca gravar no CWD)", file=sys.stderr)
        return 2

    results = []
    for path in expand(args.paths):
        try:
            doc = parse_doc(path)
        except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError) as exc:
            print(f"erro: {path}: {exc}", file=sys.stderr)
            return 2
        findings = lint_doc(doc, orphans=args.orphans)
        if args.geom:
            findings.extend(run_fcgeom(path, args.pairs or ""))
        results.append((path, findings))

    if args.update_baseline:
        with open(args.baseline, "w", encoding="utf-8") as fh:
            json.dump(baseline_of(results), fh, indent=1, sort_keys=True)
    elif args.baseline:
        try:
            with open(args.baseline, "r", encoding="utf-8") as fh:
                apply_baseline(results, json.load(fh))
        except (OSError, ValueError) as exc:
            print(f"erro: baseline {args.baseline}: {exc}", file=sys.stderr)
            return 2

    fails = [f for _, fs in results for f in fs
             if f["severity"] == "FAIL" and not f.get("baselined")]
    warns = [f for _, fs in results for f in fs
             if f["severity"] == "WARN" and not f.get("baselined")]
    base = [f for _, fs in results for f in fs if f.get("baselined")]

    if args.json:
        print(json.dumps({"files": [{"file": p, "findings": fs} for p, fs in results],
                          "totals": {"FAIL": len(fails), "WARN": len(warns),
                                     "baselined": len(base)}}, indent=1))
    else:
        for path, findings in results:
            shown = [f for f in findings if not f.get("baselined")]
            if not shown:
                continue
            print(path)
            for f in shown:
                print(f"  {f['severity']:4} {f['rule']:5} {f['object']}: {f['msg']}")
        print(f"{len(fails)} FAIL, {len(warns)} WARN ({len(base)} no baseline)")
        if warns and not args.baseline:
            # M3: WARN sem baseline é ruído recorrente; ensina o ratchet, não decide por ele
            print("  dica: congele estes WARN (só regressão nova bloqueia) com "
                  "--baseline <dir>/<peca>.lint-baseline.json --update-baseline")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
