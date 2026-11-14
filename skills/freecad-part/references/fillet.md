# Fillet e chamfer: raio mínimo, orientação e expressão

Canto vivo concentra tensão **e** inicia trinca entre camadas: na quina o perímetro dá meia-volta e a interface fica com um ponto triplo de vazio. Mas o remédio depende da orientação do arco em relação a Z.

**Símbolos:** `line_w` = largura de extrusão (0,48 no perfil default) · `layer_h` = altura de camada (0,20) · `wall_t` = parede no entroncamento (0,96) · `R` = raio de fillet · `k` = cateto do chanfro 45°.

## A fórmula única

`
fillet_r_min = max(2 * line_w; 4 * layer_h; 0.25 * wall_t)     [mm]
`

Perfil default → `max(0.96; 0.80; 0.24)` = **0,96 → arredondar para 1,0 mm** (`fillet_r_use = round(fillet_r_min*10)/10`: número redondo na planilha, não 0,9621).

Mora em `d_<peca>`, junto com os outros derivados:

| alias | valor | unidade | origem | fórmula / fonte |
|---|---|---|---|---|
| `fillet_r_min` | `=max(2*line_w; 4*layer_h; 0.25*wall_t)` | mm | derivado | R1/R2/R3 abaixo |
| `fillet_r_use` | `=round(fillet_r_min*10)/10` | mm | derivado | arredonda a 0,1 mm |
| `chamfer_45_leg` | `=2*line_w` | mm | derivado | R4 `[FDM §4/§6]` |
| `chamfer_bed` | `0.4 mm` | mm | norma | `[FDM §4]` (0,3–0,5) |
| `fillet_r_base` | `4.0 mm` | mm | norma | R5 `[FDM §4]` |

## R1 — `R ≥ 2·w` ≈ 0,96 mm (impressão)

Aresta não suportada abaixo de **0,9 mm = 2·w** `[FDM §4]` (kernelcad, FabNix). Abaixo de ~2 larguras de extrusão o arco vira **um bead** e o slicer reproduz um canto quase vivo: nenhum ganho de tensão.

Corolário: a própria extrusão já arredonda a aresta em ~`w/2 ≈ 0,24 mm`, então fillet de CAD abaixo de ~0,5 mm é decorativo. R = 0,3 não resolve nada.

## R2 — `R ≥ 4·h` = 0,80 mm (resolução em camadas)

Um arco de raio `R` é discretizado em passos de camada; com menos de ~4 passos o perfil vira 3 quinas. **O critério não é erro de corda** (`h²/8R` ≈ 0,006 mm a R = 1: irrelevante), é discretização de toolpath + largura de bead. Deriva de `4·w` de feature mínima `[FDM §4]` aplicado em Z. Empata com R1 no perfil default.

## R3 — `R ≥ 0,25·t` (estrutural) — **heurística**

`Kt` cai rápido de `r/t = 0` até ~0,1 e satura por volta de `r/t ≈ 0,25`; acima disso o ganho é marginal. Com parede estrutural de 3–4 perímetros (1,2–1,5 mm quando `w ≈ d`) `[FDM §4]` → R ≥ 0,3–0,4 mm, **não vinculante** frente a R1.

> **Marcado como heurística**: os relatórios-base não trazem `Kt`, `r/t` nem concentração de tensão. O 0,25 é consenso de engenharia (Peterson's Stress Concentration Factors / Shigley / Roark), não citado nas fontes de `[FDM §4]`. Está na fórmula porque é barato e nunca governa o resultado em FDM — **na prática o raio é governado pela impressão, não pela mecânica**. Diga isso ao usuário: subir o raio para 5 mm piora o overhang sem ganho de tensão.

## R4 — fillet × chamfer pela orientação (a regra que mais importa)

| Situação | Peça | Por quê |
|---|---|---|
| Junção côncava com **abertura para baixo** (parede↔base, boss↔placa vistas de baixo) | **chanfro 45°**, `k ≥ 2·w` ≈ 1,0 mm | o arco do fillet tem tangente horizontal no início → os primeiros layers são overhang de 90°: suporte obrigatório ou ponte curta. Chanfro avança `h` por camada → autossuportado (overhang ≤ 45° da vertical) `[FDM §6]` |
| Canto no **plano XY** (quina vertical de coluna, canto de flange) | **fillet** `≥ fillet_r_use` | o arco é impresso como curva *dentro* da camada; R1/R2 valem integralmente |
| Junção côncava com **abertura para cima** (topo de boss, nervo no topo) | **fillet** livre | arco apoiado, sem penalidade de suporte |

Para a junção parede↔base, `k ≥ 2·w` ≈ **1,0 mm** `[FDM §4]` (mesma ordem da feature mínima `4·w = 1,8`; 1,0 é o mínimo aceitável, 1,8 o confortável).

**Não colapse os dois chanfros num alias só:**

- `chamfer_bed = 0.4 mm` — face de contato com a mesa, evita pé de elefante (faixa 0,3–0,5) `[FDM §4]`.
- `chamfer_45_leg = 2·line_w = 0,96 mm` (≈ 1,0 mm arredondado, `derivation.md` §7) — junção estrutural autossuportada.

Um único `chamfer` deixa a peça com pé de elefante ou com 1 mm de rebaixo sem propósito `[ACERVO]`.

## R5 — `fillet_r_base ≥ 4 mm` em base grande e plana

Fillet em canto externo XY de base grande e plana: **R ≥ 4 mm** reduz empenamento `[FDM §4]`; o motivo é gradiente térmico, não tensão (`[FDM §9]`: ABS/ASA/PC/nylon → enclosure + brim + filete R ≥ 4 mm em cantos de base). Alias próprio, só para material que empena.

## R6 — anisotropia: onde fillet não adianta

Se a carga principal atravessa as camadas (Z/XY de 50–65% no PETG `[FDM §5]`), raio no plano XY **não muda o modo de falha**: a delaminação começa na interface e o raio só desloca o ponto de iniciação. Ação: reorientar (`fdm.md` regra 1) ou engrossar `wall_t`. Não é checável estaticamente — vira pergunta obrigatória da entrevista: "a carga principal é no plano XY ou atravessa as camadas?".

## R7 — FreeCAD, o que falha na hora de aplicar

- Dress-up **o mais tarde possível na árvore**: "Use dress ups, like fillets and chamfers, as late in the feature tree as possible" `[W-FEAT]`.
- O raio vem de **expressão na propriedade**, nunca literal: `Radius = <<d_<peca>>>.fillet_r_use`. É o único vínculo possível no PartDesign, já que o raio não é constraint de sketch.
- `R` maior que metade da face adjacente → `Shape` inválido. Não é checável no XML; se houver `FreeCADCmd`, checar `Fillet.Shape.isValid()`.
- Fillet no perfil do sketch: evitar — "You can choose to avoid fillets in your sketch if there are too many, and add them as a 3D feature" `[W-SKETCH]`; arco no sketch também é candidato a TNP.
- **Verificado no binário 1.1.4** (`flatpak run --command=FreeCADCmd org.freecad.FreeCAD`): `PartDesign::Fillet.Radius` é **propriedade única** (`Base.Quantity`, ex. `2.0 mm`), ao lado de `UseAllEdges` — não existe raio por aresta: `Radius = [1.0, 3.0]` e `Radius = {'Edge1': 1.0}` levantam `TypeError: wrong type as quantity`. Ou seja, um Fillet por raio diferente, e o valor vem do alias `d_<peca>.fillet_r_use`. O lint geométrico registra o modo detectado no achado G03. Chanfro é outra propriedade: `PartDesign::Chamfer` usa **`Size`**, não `Radius`.
- **A confirmar** no mesmo binário: se o separador `;` de `max()` é aceito como na `Expressions.md`.

## Fora da v0.1

A regra "fillet/chamfer antes de um pad ou pocket" foi **cortada**: fillet entre dois pads que não se tocam é legítimo e a ordem vive em `Group` aninhado → falso positivo estrutural. A ordem correta é prescrita aqui, não medida.

## Consulta cruzada

- de onde vêm `line_w`, `layer_h`, `wall_t`: `derivation.md`
- valores de overhang e anisotropia: `fdm.md`
- códigos de lint relevantes: `lint-rules.md` (L01 usa `fil`/`chm`; L08 trata anexo a face gerada)

## Fontes

`[FDM §n]` — a URL de cada seção está em `fdm.md` ## Fontes (aqui: §4 paredes, §5 orientação, §6 overhang, §9 shrink) · `[W-FEAT]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Feature_editing.md · `[W-SKETCH]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Sketcher_Workbench.md · `[W-EXPR]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md · `[ACERVO]` = `/home/brenozd/Documents/3D Models/` (somente leitura; 30 `PartDesign::Fillet` e 14 `Chamfer`).
