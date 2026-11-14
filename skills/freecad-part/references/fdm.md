# FDM: perfil, material, tolerância e orientação

A skill **pergunta por projeto** (material, bico, camada, orientação). O perfil abaixo é o sugerido, sempre oferecido como "(Recomendado)" — nunca aplicado em silêncio.

## Perfil sugerido

| Parâmetro | Valor | Por quê | Fonte |
|---|---|---|---|
| Impressora | Ender 3 V3 SE | mesa 220×220, direct drive | equipamento do usuário |
| Bico | `nozzle = 0.4 mm` | `h = 0,5·d` cai na faixa 0,25–0,75 | `[FDM §1]` |
| Camada | `layer_h = 0.20 mm` | `k = 0,5` (faixa 0,25–0,75) | `[FDM §1]` |
| Material | PETG | tenaz, HDT ~70 °C, sem câmara aquecida | `[FDM §2/§5]` |
| `tol_xy` | `0.30 mm` | tabela por material | `[FDM §2]` |
| `shrink` | `1.0` | PETG não compensa | `[FDM §9]` |

⚠️ **Aderência PETG em chapa PC**: a V3 SE sai de fábrica com chapa de aço revestida de PC, e PETG adere agressivamente nela. **Marcado como heurística de domínio — sem fonte nos relatórios-base**; confirmar no datasheet da chapa fornecida. Mitigação recomendada na spec: `chamfer_bed` + liberador (cola em bastão) ou chapa texturizada.

## Matriz material × tolerância × contração

Valores de partida, não garantia: varia com impressora, perfil e filamento. Antes de fechar tolerância crítica, cupom de calibração `[FDM §2/§10]`.

| Material | `tol_xy` (±mm) | Acima de 100 mm | `shrink` s | Compensar? | Fonte |
|---|---|---|---|---|---|
| PLA | 0,20 | ±0,3% | 0,3% | não | `[FDM §2/§9]` |
| PETG | 0,30 | ±0,4% | 0,4% | **não** | `[FDM §2/§9]` |
| ABS | 0,40 | ±0,6% | 0,8% | sim | `[FDM §2/§9]` |
| ASA | 0,40 | ±0,6% | 0,5–0,7% | sim | `[FDM §2/§9]` |
| PA-CF | 0,20 | ±0,3% | — | sim | `[FDM §2]` |
| Nylon PA12/PA6 | 0,3–0,5 | — | 1,5% | sim + secar | `[FDM §2/§9]` |
| TPU | 0,40 (0,5–1,0 flexível) | ±0,5% | 0,6–0,8% | não | `[FDM §2/§9]` |

Referência global: ±0,2 mm em features pequenas e ±0,3% acima de 100 mm (Bambu A1/P1S, camada 0,2) `[FDM §2]`. Feature externa sai **maior** ~1 largura de bico e furo sai **menor** pelo mesmo motivo `[FDM §2]` — é o que justifica o `+0,2 mm` de furo em `derivation.md`.

## Bico × camada × parede (d = 0,4 salvo indicação)

| `nozzle` | `line_w` (1,2·d) | `layer_h` útil (k 0,25–0,75) | parede mín. `2·d` | parede estrutural 3–4·w | Fonte |
|---|---|---|---|---|---|
| 0,25 | 0,30 | 0,06–0,19 | 0,50 | 0,90–1,20 | `[FDM §1/§4]` |
| 0,40 | 0,48 | 0,10–0,30 | 0,80 | 1,44–1,92 | `[FDM §1/§4]` |
| 0,60 | 0,72 | 0,15–0,45 | 1,20 | 2,16–2,88 | `[FDM §1/§4]` |
| 0,80 | 0,96 | 0,20–0,60 | 1,60 | 2,88–3,84 | `[FDM §1/§4]` |

A coluna "parede mín." usa `2·d` porque é assim que o relatório formula (com a premissa `w ≈ d`); com `w = 1,2·d` a parede mínima em `line_w` é `2·line_w` = 0,96 mm — é essa que vale como `wall_t` (`derivation.md` §1). As duas convenções não dão o mesmo número: escolha `line_w` e fique com ele.

Parede que não é múltiplo inteiro de `w` gera gap fill irregular `[FDM §4]`. Camada acima de `0,75·d` não funde de forma confiável (limite absoluto 0,80·d) `[FDM §1]`.

## Orientação — a decisão que mais muda a resistência

A peça é anisotrópica: forte no plano das camadas (XY), fraca através delas (Z) `[FDM §5]`.

| Material | Tração XY | Tração Z | Z/XY |
|---|---|---|---|
| PLA | 50–65 MPa | 30–40 MPa | 55–65% |
| **PETG** | 45–55 MPa | 25–35 MPa | **50–65%** |
| ABS | 40–50 MPa | 20–30 MPa | 45–60% |
| PA12 | 45–55 MPa | 30–40 MPa | 65–75% |
| PA-CF | 120–180 MPa | 30–40 MPa | 20–30% |

Faixa publicada na literatura: Z = 12–89% do XY — quem manda é máquina + perfil, não o material `[FDM §5]` (3D Printer on Demand). Peça carregada através das camadas fica 30–45% mais fraca `[FDM §5]`.

Regras `[FDM §5]`:

1. Carga principal **no plano XY**; nunca tração pura no Z.
2. Superfície crítica de acabamento/precisão → para cima.
3. Eixo de furo de precisão → deitar no XY (furo horizontal redondo piora acima de ~8 mm → teardrop).
4. Overhang `< 45°` e pontes curtas.
5. Fibra de carbono **não** resolve Z: piora a razão.
6. Z encolhe mais que XY (PLA 0,4–0,8% em Z vs 0,2–0,5% em XY).

## Overhang, ponte e vão

| Parâmetro | Valor | Fonte |
|---|---|---|
| Overhang sem suporte | **≤ 45° da vertical** (máquina até 50°) | `[FDM §6]` (kernelcad, Monash) |
| Faixas | 0–45° ok · 45–60° suporte recomendado · 60–90° suporte obrigatório · 90° = ponte | `[FDM §6]` |
| Overhang não suportado | 1–2 mm | `[FDM §6]` |
| Ponte | `< 10 mm` rígido, `< 5 mm` para face inferior limpa | `[FDM §6]` |
| Vão 5×3 mm sem suporte | até 25 mm (Monash) | `[FDM §6]` |
| Teto de furo horizontal | teardrop com teto a 45° | `[FDM §6]` |

**O ângulo é medido da vertical**, não da mesa: escrever "45°" sem o eixo produz medida errada na bancada `[ACERVO]`.

## Empenamento (fenômeno diferente de contração)

ABS/ASA/PC/nylon: enclosure, brim, quebrar flats grandes com nervos/aberturas, e **fillet R ≥ 4 mm em cantos de base** `[FDM §9/§4]`. Fillet de canto externo XY em base grande e plana: R ≥ 4 mm `[FDM §4]`. PLA/PETG: raramente necessário.

## Checagens de bancada (não automáticas)

Cupom antes do lote: furo 4/6/8/10 mm + pino + parede + insert, medido com paquímetro `[FDM §8/§10]`. A skill entrega o `.FCStd` e o 3MF; a medida é do usuário.

## Consulta cruzada

- fórmulas e aliases: `derivation.md`
- raio de fillet e escolha fillet × chamfer: `fillet.md`
- where cada valor mora na planilha: `measures-table.md`

## Fontes

Fontes primárias por seção do perfil (`[FDM §n]` em todo o texto aponta para cá) — todas consultadas:

- **§1 fórmulas** (largura de extrusão, camada, topo/base) — https://wiki.polymaker.com/the-basics/3d-slicers/shell-walls · https://wiki.polymaker.com/the-basics/3d-slicers/quality-layer-height · https://help.prusa3d.com/article/layers-and-perimeters_1748
- **§2 tolerância por material** — https://www.rigidprints.co.uk/design-guide/tolerances-and-fits · https://iteraio.com/en/3d-printing/fdm-3d-printing/ · https://creallo.com/en/blog/posts/design-tolerance-fitting-vs-manufacturing
- **§3 folgas por ajuste** — https://www.rigidprints.co.uk/design-guide/tolerances-and-fits · https://speakcad.com/blog/3d-printing-clearance-how-much-gap-to-leave · https://help.makelab.com/help/article/what-clearance-should-i-give-two-fitting-parts · https://srx.pages.srx.digital/fabnix/docs/design-rules/
- **§4 paredes e espessura mínima** — https://kernelcad.com/blog/fdm-design-rules/ · https://srx.pages.srx.digital/fabnix/docs/design-rules/ · https://help.prusa3d.com/article/layers-and-perimeters_1748 · https://www.aon3d.com/hardware/dfam-guide/ · https://tactiles.eu/guidelines/5-2-wall-thickness/
- **§5 orientação e anisotropia** — https://layerx3d.in/blog/design-for-fdm-production-orientation-strength-layer-adhesion · https://3dprinterondemand.com/engineering/orientation · https://www.rigidprints.co.uk/design-guide/orientation-and-strength · https://www.osti.gov/servlets/purl/1607261
- **§6 overhang, ponte e vãos** — https://kernelcad.com/blog/fdm-design-rules/ · https://help.makelab.com/help/article/overhang-and-support-structure-guidelines-for-3d-printing · https://www.monash.edu/__data/assets/pdf_file/0011/1684847/Section-4-_-FDM-Printing-Modelling-Basics.pdf · https://ucrea.ca/resources/ · https://www.hydraresearch3d.com/design-rules
- **§7 heat-set inserts** — https://3d.merkezatolye.com/en/guide/heat-set-inserts/ · https://www.3dsizing.com/calculators/heat-set-insert-hole/ · https://www.flux.ai/p/blog/heat-set-inserts-hole-size-pcb-mounting · https://srx.pages.srx.digital/fabnix/docs/design-rules/
- **§8 compensação de furos** — https://kernelcad.com/blog/fdm-design-rules/ · https://srx.pages.srx.digital/fabnix/docs/design-rules/ · https://www.rigidprints.co.uk/design-guide/tolerances-and-fits
- **§9 shrink e empenamento** — https://printfarmcalc.com/reference/shrinkage/ · https://grandpacad.com/en/tools/material-shrinkage-calculator · https://machinistcalcs.com/guides/material-shrinkage/ · https://filament2print.com/en/blog/warping-contractions-3d-printing

`[ACERVO]` = `/home/brenozd/Documents/3D Models/` (somente leitura), contagens reproduzíveis com `scripts/fclint.py`.
