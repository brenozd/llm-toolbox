"""Cria p_general, p_<comp> e d_<comp> num .FCStd novo, sempre com Name == Label.

Roda DENTRO do FreeCADCmd, nunca direto:

    sh skills/freecad-part/scripts/fc.sh templates/build_sheets.py \\
        --pass "$HOME/<projeto>/<peca>/<peca>.FCStd"

O `--pass` e obrigatorio: sem ele o FreeCADCmd tenta abrir o argumento como
arquivo. A `spec.md` e a fonte; isto e o transcritor. Edite as tabelas abaixo (tuplas
alias, valor, unidade, origem, formula — references/measures-table.md) antes de
rodar. Rode uma vez por projeto: mudou a LISTA de aliases, rode de novo; mudou
só o valor, edite a célula direto na planilha. Nunca sobrescreve um .FCStd
existente (exit 2): a fase 3 roda antes da modelagem. O destino tem que ficar sob
$HOME: o sandbox do flatpak não vê o /tmp do host.
"""

import os
import re
import sys

import FreeCAD as App

# --- tabelas: edite aqui -----------------------------------------------------

PIECE = "peca"

P_GENERAL = [
    ("nozzle", "0.4", "mm", "projeto", "entrevista; perfil sugerido -> fdm.md"),
    ("line_w", "=1.2*nozzle", "mm", "derivado", "w = 1.0-1.2*d -> fdm.md"),
    ("layer_h", "0.2", "mm", "projeto", "h = k*d, k = 0.5 -> fdm.md"),
    ("material", "PETG", "text", "projeto", "entrevista"),
    ("tol_xy", "0.3", "mm", "heuristica", "incerteza da maquina; PETG 0.30 -> fdm.md"),
    ("shrink", "1.0", "-", "heuristica", "fator, 1.0 = nao compensar -> derivation.md"),
    ("sheet_role", "driver", "text", "derivado", "driver|mirror|report -> measures-table.md"),
]

# bloco de dress-up obrigatorio em todo d_<comp> (references/measures-table.md)
DRESS_UP = [
    ("wall_t", "=2*<<p_general>>.line_w", "mm", "derivado", "n*w, n >= 2 -> derivation.md"),
    ("fillet_r_min", "=max(2*<<p_general>>.line_w; 4*<<p_general>>.layer_h; 0.25*wall_t)", "mm", "derivado", "fillet.md R1/R2/R3"),
    ("fillet_r_use", "=round(fillet_r_min*10)/10", "mm", "derivado", "arredonda a 0.1 mm -> fillet.md"),
    ("chamfer_45_leg", "=2*<<p_general>>.line_w", "mm", "derivado", "fillet.md R4"),
    ("chamfer_bed", "0.4", "mm", "heuristica", "0.3-0.5 -> fdm.md"),
]

# entradas por componente: so o que vem de fora (p_<comp>)
INPUTS = {
    PIECE: [
        ("wall_n", "2", "-", "derivado", "n >= 2 -> fdm.md"),
        ("lid_h", "12.5", "mm", "medido", "paquimetro"),
    ],
}

# derivados especificos por componente; o DRESS_UP entra sozinho em d_<comp>
DERIVED = {PIECE: []}

# --- fim das tabelas ---------------------------------------------------------

HEADER = ("alias", "valor", "unidade", "origem", "formula")
COLS = "ABCDE"
UNIT_SUFFIX = ("mm", "deg")
ALIAS_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def die(msg):
    print("[build_sheets] " + msg, file=sys.stderr, flush=True)
    sys.exit(2)


def cell_value(valor, unidade):
    """Literal de comprimento/angulo ganha a unidade na propria celula (L10)."""
    v = str(valor).strip()
    if v.startswith("=") or unidade not in UNIT_SUFFIX:
        return v
    return v if v.endswith(unidade) else v + " " + unidade


def fill(doc, name, rows):
    sh = doc.addObject("Spreadsheet::Sheet", name)
    sh.Label = name
    # FreeCAD sufixa "001" em colisao de Name em vez de falhar: unica defesa (L02)
    if sh.Name != name:
        die("FreeCAD renomeou %r para %r: nome ja usado no documento" % (name, sh.Name))
    for i, h in enumerate(HEADER):
        sh.set(COLS[i] + "1", h)
    cells, seen = [], set()
    for r, (alias, valor, unidade, origem, formula) in enumerate(rows, start=2):
        if not ALIAS_RE.match(alias):
            die("%s: alias invalido %r (use [A-Za-z_][A-Za-z0-9_]*)" % (name, alias))
        if alias in seen:
            die("%s: alias repetido %r" % (name, alias))
        seen.add(alias)
        sh.set("A%d" % r, alias)
        sh.set("B%d" % r, cell_value(valor, unidade))
        sh.set("C%d" % r, unidade)
        sh.set("D%d" % r, origem)
        sh.set("E%d" % r, str(formula))
        sh.setAlias("B%d" % r, alias)
        cells.append((alias, "B%d" % r))
    return cells


def verify(doc, sheets):
    """Expressao quebrada vira #ERR em silencio e o lint nao ve: falhe aqui."""
    for name, cells in sheets.items():
        sh = doc.getObject(name)
        for alias, addr in cells:
            v = str(sh.get(addr))  # celula com unidade volta como Base.Quantity
            if not v or v.startswith("#"):
                die("%s.%s nao avaliou (%r)" % (name, alias, v))


def main(argv):
    if len(argv) != 1:
        die(
            "uso: build_sheets.py --pass <arquivo.FCStd sob $HOME>\n"
            '  sh skills/freecad-part/scripts/fc.sh templates/build_sheets.py --pass "$HOME/proj/peca/peca.FCStd"'
        )
    arg = os.path.abspath(argv[0] if argv[0].endswith(".FCStd") else argv[0] + ".FCStd")
    out = os.path.realpath(arg)
    home = os.path.realpath(os.path.expanduser("~"))
    if not out.startswith(home + os.sep):
        die("o .FCStd tem que ficar sob %s (o flatpak nao ve /tmp): %s" % (home, out))
    if os.path.exists(out):
        # reexecutar depois da modelagem (fase 4) apagaria a geometria sem aviso
        die("%s ja existe: apague de proposito antes de rodar (a fase 3 nunca sobrescreve)" % out)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    doc = App.newDocument(PIECE)
    sheets = {"p_general": fill(doc, "p_general", P_GENERAL)}
    comps = [PIECE] + [c for c in sorted(set(INPUTS) | set(DERIVED)) if c != PIECE]
    for c in comps:
        sheets["p_" + c] = fill(doc, "p_" + c, INPUTS.get(c, []))
        sheets["d_" + c] = fill(doc, "d_" + c, DRESS_UP + DERIVED.get(c, []))
    try:
        doc.recompute()
    except Exception as e:  # noqa: BLE001 - FreeCADCmd engole excecao e sai 0
        die("recompute falhou: %s" % e)
    verify(doc, sheets)
    doc.saveAs(out)
    App.closeDocument(doc.Name)
    for name, cells in sheets.items():
        print("%s: %d aliases" % (name, len(cells)), flush=True)
    print("gravado %s" % out, flush=True)
    print("confira: python3 skills/freecad-part/scripts/fclint.py %s" % out, flush=True)
    return 0


# sem guarda __main__: o FreeCADCmd executa macro com __name__ != "__main__"
# e o fc.sh entrega um `--pass` por argumento (descartado aqui).
ARGV = [a for a in sys.argv[1:] if a != "--pass" and not a.endswith(".py")]
sys.exit(main(ARGV))
