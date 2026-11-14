# Derivação: das entradas da entrevista às cotas

Símbolos: `d` = diâmetro do bico (mm) · `w` = largura de extrusão (mm) · `h` = altura de camada (mm) · `c` = folga por face (mm) · `t` = espessura de parede (mm) · `n`, `m` = inteiros.

Toda fórmula abaixo é calculada **em planilha** (`d_<comp>`), não no sketch: o número aparece uma vez, com dono.

## 1. Núcleo

| Grandeza | Fórmula | Alias | Fonte |
|---|---|---|---|
| Largura de extrusão | `w = 1.0 … 1.2 · d` (default do slicer 1,2·d → 0,48 com d=0,4) | `line_w` | `[FDM §1]` (Polymaker Shell Walls, Prusa KB Layers and perimeters) |
| Parede | `t = n · w`, `n ≥ 2` | `wall_t` | `[FDM §1]` |
| Parede mínima imprimível | `0.8 mm` = `2 · d` (com d=0,4) | — | `[FDM §4]` (kernelcad, FabNix) |
| Parede estrutural | `t = 3 … 4 · w` = 1,44–1,92 com `d`=0,4 | — (é `wall_t` com `n` maior) | `[FDM §4]` |
| Altura de camada | `h = k · d`, `0.25 ≤ k ≤ 0.75` (limite 0,80) → 0,10–0,30 com d=0,4 | `layer_h` | `[FDM §1]` (Polymaker Layer Height) |
| Topo/base | `t_z = m · h`, `m ≥ 3` | `top_t` | `[FDM §1]` |
| Cota em Z | arredondar para múltiplo de `h` (incerteza ±h/2) | `z_<x>` | `[FDM §1]` |
| Feature mínima (pino, nervo, rasgo) | `> 1.8 mm` = `4 · w` | — | `[FDM §4]` |

`line_w` é a largura **de extrusão** (1,2·d no perfil default), não o diâmetro do bico: usar `w = d` muda a parede de 0,96 para 0,8 mm e a diferença volta como gap fill. `w` fica em `p_general` justamente para isso `[ACERVO]`.

**`wall_t` é um alias só**: `=n*line_w` com `n ≥ 2` (default `n = 2` → 0,96 mm com `d`=0,4). Peça estrutural sobe `n` para 3–4 **na mesma célula** — nenhum alias novo, nenhum valor absoluto em mm. Os `1,2 … 1,5 mm` de regra de mesa são 3–4 perímetros com `w ≈ d`; com `w = 1,2·d` o número muda, e é por isso que a conta é em `line_w`.

## 2. Encaixes: `c` por ajuste, por face

`D_furo = D_pino + 2·c`. Some **2c ao diâmetro**, não c.

| Ajuste | `c` (mm/face) | Alias | Uso | Fonte |
|---|---|---|---|---|
| Interferência / prensado | −0,05 | `c_press` | insert metálico, pino batido | `[FDM §3]` (Rigid Prints, FabNix DR6/DR7) |
| Pressão leve / localização | +0,05 | `c_loc` | cavilha, alinhamento | `[FDM §3]` |
| Deslizante | +0,15 | `c_slide` | dobradiça, gaveta, tampa | `[FDM §3]` |
| Folgado / passante | +0,30 | `c_pass` | parafuso passante | `[FDM §3]` |
| Generoso (campo) | +0,50 | `c_field` | montagem com luva, snap | `[FDM §3]` |

- Duas peças impressas **juntas** erram na mesma direção: pode reduzir a folga à metade (`c/2`) `[FDM §3]`.
- Folga livre `≥ 0,2 mm/lado`, justa `≥ 0,1 mm/lado` (DR6/DR7) `[FDM §3]`.
- Estes `c_*` são construtivos e **não** se confundem com `tol_xy` (incerteza da máquina, `p_general`) `[ACERVO]`.

## 3. Furos

| Caso | Regra | Alias | Fonte |
|---|---|---|---|
| Furo vertical (eixo Z) | `D_CAD = D_alvo + 0.2 mm` (furo de 4 mm) — furo impresso sai ~1 largura de bico menor | `hole_d` | `[FDM §1/§8]` |
| Furo horizontal (eixo XY) | redondo até ~8 mm; acima, teardrop com teto a 45° ou `+0.3 mm` de flecha | `hole_d` | `[FDM §1/§6]` |
| Furo profundo (> 10 mm) | `+ ~1 mm` a cada 10 mm de profundidade | `hole_d` | `[FDM §8]` |
| Rosca modelada | só `≥ M5`; abaixo disso insert ou furo de formatação (`0.90·Ø` macho / `0.96·Ø` autoatarraxante) | — | `[FDM §1/§8]` |

## 4. Insert de heat-set (furo = **datasheet + 0,2**)

Não existe fórmula por `Ø` externo do insert. O furo é o do datasheet **+ 0,2 mm** (faixa 0,2–0,25), porque o furo impresso sai ~0,25 mm menor que o nominal `[FDM §7]`.

| Insert (ruthex / CNC Kitchen) | Furo datasheet | Furo no CAD | Profundidade | Parede mín. | Boss mín. |
|---|---|---|---|---|---|
| M2 × 4 | 3,2 | **3,4** | 5,0 | 1,3 | 5,8 |
| M2.5 × 5,7 | 4,0 | **4,2** | 6,7 | 1,6 | 7,2 |
| M3 × 5,7 | 4,0 | **4,2** | 6,7 | 1,6 | 7,2 (8,0 prático) |
| M4 × 8,1 | 5,6 | **5,8** | 9,1 | 2,1 | 9,8 |
| M5 × 9,5 | 6,4 | **6,6** | 10,5 | 2,6 | 11,6 |
| M6 | 8,0 | **8,2** | — | — | — |
| M8 | 9,7 | **9,9** | — | — | — |

Cálculo em planilha, nunca literal:

`
insert_d   = <datasheet> + 0.2 mm          # M3: 4.0 -> 4.2
insert_dep = <comprimento> + 0.9 mm        # faixa 0.8–1.0
boss_d     = insert_d + 2 * insert_wall    # insert_wall = parede mínima da tabela
`

- Fonte: `[FDM §7]` (Merkez Atölye, 3DSizing, FabNix DR15/DR16). A tabela `0,98·D_OD` que aparecia no §1 do relatório é inconsistente com a própria tabela §7 (0,98·4,7 = 4,6 ≠ 4,2) e **não** deve ser usada `[ACERVO]`.
- Boss em ABS/ASA: some 0,2–0,3 mm de parede `[FDM §7]`.
- Sempre conferir o datasheet da marca: insert diferente, furo diferente `[FDM §7]`.

## 5. Contração

`
L_CAD = L_alvo / (1 − s)      # s em fração; equivalente a L_alvo · 100/(100 − s%)
`

`L` do numerador é **o alvo**, não o CAD — a forma errada (dividir o CAD pelo alvo) inverte a razão `[ACERVO]`.

| Material | `s` típico | Compensar? | Fonte |
|---|---|---|---|
| PLA | 0,3% | não (0,2–0,5% dentro da tolerância) | `[FDM §9]` |
| PETG | 0,4% | **não** — `shrink = 1.0`; só peça grande | `[FDM §9]` |
| ABS / ASA | 0,8% / 0,5–0,7% | sim, acima de ~100 mm | `[FDM §9]` |
| Nylon (PA) | 1,5% | sim (+ secar antes) | `[FDM §9]` |

Regra da skill: `shrink = 1.0` por default; o `p_general` guarda o fator e o lint só exige a **presença** do alias (L09), nunca valor ≠ 1 `[ACERVO]`. Compensar PETG a 1,004 introduz 0,4% de erro sistemático em toda peça.

## 6. Escrevendo na planilha

Toda derivada é uma linha de `d_<comp>` no formato do `measures-table.md`:

| alias | valor | unidade | origem | formula |
|---|---|---|---|---|
| `wall_t` | `=2*line_w` | mm | derivado | `n*line_w, n>=2` |
| `insert_d` | `=4.0 mm + 0.2 mm` | mm | datasheet | `datasheet+0.2` `[FDM §7]` |
| `hole_d` | `=pin_d + 2*c_slide` | mm | derivado | `D_pino+2c` `[FDM §3]` |
| `top_t` | `=3*layer_h` | mm | derivado | `m*layer_h, m>=3` `[FDM §1]` |
| `fillet_r_min` | `=max(2*line_w; 4*layer_h; 0.25*wall_t)` | mm | derivado | `fillet.md` |
| `z_body` | `=round(57.5/layer_h)*layer_h` | mm | derivado | cota Z múltipla de `h` `[FDM §1]` |

Separador de argumentos `;` `[W-EXPR]`. Unidade na célula `[W-SHEET]`.

## 7. Exemplo completo (perfil sugerido)

Ender 3 V3 SE · bico 0,4 · camada 0,20 · PETG — `[FDM §4]` (perfil coerente: `h = 0,5·d`, PETG tenaz até ~70 °C). **A skill pergunta por projeto**; este bloco é só o valor "(Recomendado)".

`
line_w = 0.48 mm      wall_t = 0.96 mm     layer_h = 0.20 mm    top_t = 0.60 mm
tol_xy = 0.30 mm      shrink = 1.0         fillet_r_use = 1.0 mm
chamfer_45_leg = 0.96 mm   chamfer_bed = 0.4 mm
`

`chamfer_45_leg = 2·line_w = 0,96` é o valor que vai na planilha; o "≈ 1,0 mm" de `fillet.md` é o mesmo número arredondado para orçar, não um segundo valor.

## Fontes

- `[FDM §n]` — a URL de cada seção está em `fdm.md` ## Fontes (§1 fórmulas, §7 insert, §9 shrink).
- `[W-EXPR]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md · `[W-SHEET]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Spreadsheet_Workbench.md
- `[ACERVO]` `/home/brenozd/Documents/3D Models/` (somente leitura) — contagens e casos reais, reproduzíveis com `scripts/fclint.py`.
