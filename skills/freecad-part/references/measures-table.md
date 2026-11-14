# Planilhas de medidas: `p_general`, `p_<comp>`, `d_<comp>`

Três planilhas por projeto, nunca uma. Colunas fixas, nesta ordem:

| Coluna | Conteúdo | Exemplo |
|---|---|---|
| `alias` | nome da célula no FreeCAD (inglês, `[a-z0-9_]`) | `wall_t` |
| `valor` | literal **com unidade** (`=1.2 mm`) ou fórmula começando com `=` | `=2*line_w` |
| `unidade` | `mm`, `-` (adimensional), `deg`, `text` — só para leitura humana e para o lint | `mm` |
| `origem` | `projeto`, `datasheet`, `medido`, `norma`, `derivado`, `heuristica`, `assumido` | `derivado` |
| `formula` | a fórmula em texto legível (e a fonte: seção/URL) | `n*line_w, n>=2 → derivation.md` |

Regras:

1. **Unidade no valor da célula**, não no alias e não só na coluna: `content="=1.2 mm"`. A wiki é explícita — "it is unwise to not enter the unit" `[W-SHEET]`. A coluna `unidade` existe para o lint (L10) e para humano; o número que o FreeCAD usa é o da célula.
2. **Nunca endereço de célula em expressão** (`<<p_lid>>.B2`, `<<Parameters>>.B3`). Sempre alias: `<<p_lid>>.lid_w`. Motivo: inserir uma linha desloca tudo em silêncio `[W-SHEET]`. Regra L03.
3. **Alias referenciado é alias que existe**: deletar célula apaga conteúdo, propriedade **e alias**, sem aviso `[W-SHEET]`. Regras L04 (órfão) e L05 (inexistente).
4. `p_` só tem entrada; `d_` só tem fórmula. Planilha que dirige o modelo **e** lê volume/massa dele é dependência circular — a wiki manda separar em duas `[W-SHEET]`, e o FreeCAD checa dependência por objeto, não por propriedade `[W-EXPR]`. Se precisar relatar volume, planilha separada de relatório (`r_<peca>`), fora do `d_`.

## `p_general` — perfil de impressão do projeto (L09)

Aliases mínimos, todos obrigatórios:

| alias | valor default (perfil sugerido) | unidade | origem / fonte |
|---|---|---|---|
| `nozzle` | `0.4 mm` | mm | pergunta ao usuário por projeto; 0,4 é o bico do perfil sugerido `[FDM §1` |
| `line_w` | `=1.2*nozzle` → `0.48 mm` | mm | largura de extrusão `w ≈ 1,0–1,2·d`, default do slicer 1,2·d `[FDM §1` (Polymaker Shell Walls, Prusa KB) |
| `layer_h` | `0.20 mm` | mm | `h = k·d`, `0,25 ≤ k ≤ 0,75` → 0,10–0,30 com d=0,4; 0,20 = k 0,5 `[FDM §1` |
| `material` | `PETG` | text | entrevista; string, não número |
| `tol_xy` | `0.30 mm` (PETG) | mm | tolerância dimensional por material `[FDM §2`: PLA 0,20 / PETG 0,30 / ABS-ASA 0,40 / PA-CF 0,20 / TPU 0,40 |
| `shrink` | `1.0` | - | fator, **não** percentual. PETG: 0,2–0,5% está dentro da tolerância da máquina — a regra é "não compense" `[FDM §9` |

Constantes estáveis do projeto (norma, não perfil) também moram em `p_general`, com `origem = norma`.

- `tol_xy` **não** é folga de ajuste. `tol_xy` é a incerteza da máquina (informativa, usada para checar folga); a folga construtiva é `c_<ajuste>` na planilha do componente (`c_slide`, `c_press`, `c_pass`), tabela em `derivation.md` `[FDM §2 vs §3` .
- `shrink` é o **fator** (`1.0` = não compensar; ABS a 0,8% → `1.008`), porque a fórmula é `L_CAD = L_alvo / shrink` — ver `derivation.md`.
- `p_general` é **por projeto**, não planilha-mãe compartilhada: `nozzle`/`layer_h`/`material` mudam por peça. Constante que se repete em todo projeto (ex. `u_h`, `rail_gap` nos 8 arquivos Homelab `[ACERVO]`) é candidata a planilha externa `=File#<<p_general>>.alias` — não a copiar célula `[W-SHEET]`.

## `p_<comp>` — entradas

Só o que vem de fora: medida de projeto, datasheet, paquímetro, requisito do usuário. Um alias por grandeza física, com sufixo de papel quando ambíguo (`lid_w`, `wall_t`, `hole_d`, `pin_d`). Nada derivável aqui — derivado vai para `d_`.

## `d_<comp>` — derivados

Só fórmula. Todo alias tem `formula` preenchida e `origem = derivado`. Bloco obrigatório de dress-up e parede:

| alias | valor | unidade | formula |
|---|---|---|---|
| `fillet_r_min` | `=max(2*line_w; 4*layer_h; 0.25*wall_t)` | mm | `fillet.md` R1/R2/R3 |
| `fillet_r_use` | `=round(fillet_r_min*10)/10` | mm | arredonda a 0,1 mm |
| `chamfer_45_leg` | `=2*line_w` | mm | `fillet.md` R4 |
| `chamfer_bed` | `0.4 mm` | mm | `[FDM §4` (0,3–0,5) |
| `wall_t` | `=2*line_w` | mm | `n·w`, `n ≥ 2` `[FDM §1/§4` |

Quem cria `d_`: o script de planilhas do template, na fase de planilhas — nunca à mão depois. Alterou `p_`? `d_` recalcula sozinho (é fórmula); alterou a **lista** de aliases? re-rodar o script.

## Formato de expressão no FreeCAD

- Separador de argumentos é `;` (não `,`): `max(2*line_w; 4*layer_h)` `[W-EXPR]`.
- Nome de objeto em expressão é `<<Label>>`; propriedade por ponto: `<<d_lid>>.fillet_r_use`.
- Constraint de sketch: `<<case_wall_sk>>.Constraints.wall_h` (nome, nunca `Constraints[9]`) `[W-EXPR]`.
- Referência externa: `=File#<<p_general>>.alias` — tolerada pelo lint, sem L05 falso `[W-SHEET]`.

## Migração: baseline medido

Em projeto existente (ver `SKILL.md` §Migração) o primeiro bloco de medidas não vem de decisão, vem de **medição do arquivo atual**:

```sh
scripts/fcmeasure.py <copia>.FCStd --json > <peca>/out/baseline.json
```

Transcreva para `p_<comp>` com `origem = medido` — `base_vol` (mm³), `base_bbox_x/y/z` (mm) — e trate como régua de fidelidade: a spec declara a divergência tolerada por grandeza (`±0` = geometria intocada; qualquer outro valor precisa de autorização do usuário, `assumido` quando for estimativa). Volume derivado de fórmulas (`d_`) **não** substitui essa medição: é comparação, não parâmetro.

## Planilha-espelho

Planilha com dezenas de aliases e zero expressões (`nas_case`: 0 expressões `[ACERVO]`) é legítima: serve de tabela de consulta. Ela acusa ~103 aliases órfãos por design, e é exatamente por isso que L04 é WARN e nasce desligada. Declare o papel em `p_general.sheet_role` (`driver` | `mirror` | `report`).

## Consulta cruzada

- nomes e prefixos: `naming.md`
- fórmulas por trás de cada alias: `derivation.md`
- checagem: `lint-rules.md` (L02, L03, L04, L05, L09, L10)

## Fontes

- `[W-SHEET]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Spreadsheet_Workbench.md
- `[W-EXPR]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md
- `[FDM §n]` — a URL de cada seção está em `fdm.md` ## Fontes (§1 fórmulas, §4 paredes, §2/§9 tolerância e shrink).
- `[ACERVO]` `/home/brenozd/Documents/3D Models/` (somente leitura) — contagens e casos reais, reproduzíveis com `scripts/fclint.py`.
