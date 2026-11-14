# Spec — <peça>

`rev: A` · `projeto: <projeto>` · `modo: <novo | mcp | migracao>` · unidade: **mm** · alvo: **FDM**
Artefatos: `<projeto>/<peca>/<peca>.FCStd`, esta `spec.md`, `out/*.3mf`

Esta spec é a fonte de verdade dos parâmetros. `templates/build_sheets.py` só
transcreve as tabelas abaixo para `p_general`, `p_<comp>` e `d_<comp>` — se um
valor mudar aqui e não lá, a planilha está errada.

## Função

<uma frase: o que a peça faz, onde é usada e o que acontece se ela falhar>

Esforço: <carga estática / impacto / nada>. Exposição: <sol, UV, calor, umidade>.

Mecanismo de fixação: <o que prende a peça em quê, com que elemento (parafuso
M6 / insert / cola / encaixe elástico)>. Eixos: **encaixe = <X>**,
**aperto = <Y>**, **deslizamento = <Z>**. A força de aperto corre no eixo do
aperto; se o parafuso aperta noutro eixo, a folga do encaixe é o que segura.

## Interfaces

| Onde | Encaixa com | Valor nominal | Folga (`c_<ajuste>`) | Tipo |
| --- | --- | --- | --- | --- |
| furo Ø[`hole_d`] | parafuso M4 | datasheet 4,5 | `c_pass` | passante |
| canal [`rail_w`] | trilho | medido 20,2 | `c_slide` | deslizante |

`c_*` é a folga construtiva do encaixe (tabela em `references/derivation.md`);
`tol_xy` em `p_general` é a incerteza da impressora, não a folga. Encaixe
crítico → o entregável inclui cupom de teste com 2 folgas vizinhas.

Peças separadas que **não podem se cruzar** (o resto — parafuso, insert, link —
se interpenetra por projeto) são a lista do G02. Duas formas de par:

- `a:b` — folga obrigatória: qualquer intersecção é **FAIL**;
- `a:b~N` — intersecção **intencionada** tolerada até `N` mm³ (parafuso na
  rosca: meça com `fcmeasure.py --dist`) — acima de `N` é FAIL.

Passe os pares em `scripts/fccheck.sh <fcstd> --pairs "grip:bracket,grip:lid~8"`.
Parafuso/insert/rosca **nunca** como `a:b`.

| Par (`Label`) | Intenção | Tolerância |
| --- | --- | --- |
| `<peca_a>:<peca_b>` | não pode interferir | `0` |

## Medidas

Uma linha por célula de planilha. `valor` leva a unidade na própria célula
(`0.4 mm`) ou é fórmula começando com `=`; `unidade` é `mm`, `-`, `deg` ou
`text`; `origem` é `projeto`, `datasheet`, `medido`, `norma`, `derivado`, `heuristica` ou
`assumido`; `formula` cita a seção de `references/` que justifica o número.

Estas tabelas são transcritas uma vez por projeto, antes de modelar (mudou a
lista de aliases, rode de novo). Copie o script e edite **a cópia** — a skill é
read-only:

```
cp skills/freecad-part/templates/build_sheets.py <peca>/build_sheets.py
sh skills/freecad-part/scripts/fc.sh <peca>/build_sheets.py --pass "$HOME/<projeto>/<peca>/<peca>.FCStd"
```

O `--pass` é obrigatório: sem ele o FreeCADCmd trata o caminho como documento
para abrir. O script falha (exit 2) se o destino estiver fora de `$HOME`, se um
alias repetir, se uma expressão não avaliar ou se o `.FCStd` **já existir** (a
fase 3 roda antes da modelagem e nunca sobrescreve: apague de propósito).

### `p_general` — perfil de impressão e constantes

| alias | valor | unidade | origem | formula |
| --- | --- | --- | --- | --- |
| `nozzle` | 0.4 | mm | projeto | entrevista; perfil sugerido `fdm.md` |
| `line_w` | `=1.2*nozzle` | mm | derivado | `w ≈ 1.0–1.2·d` → `fdm.md` |
| `layer_h` | 0.20 | mm | projeto | `h = k·d`, k 0,5 → `fdm.md` |
| `material` | PETG | text | projeto | entrevista |
| `tol_xy` | 0.30 | mm | heuristica | PETG → `fdm.md` |
| `shrink` | 1.0 | - | heuristica | fator; 1.0 = não compensar → `derivation.md` |
| `sheet_role` | driver | text | derivado | `driver`/`mirror`/`report` → `measures-table.md` |

### `p_<comp>` — entradas medidas

| alias | valor | unidade | origem | formula |
| --- | --- | --- | --- | --- |
| `wall_n` | 2 | - | derivado | `n ≥ 2` perímetros → `fdm.md` |
| `lid_h` | 12.5 | mm | medido | paquímetro, borda a borda |
| `ins_od` | 4.0 | mm | datasheet | insert M3 heat-set, folha do fabricante |
| `c_press` | 0.1 | mm | derivado | ajuste prensado → `derivation.md` |

### `d_<comp>` — derivados

O bloco `wall_t`, `fillet_r_min`, `fillet_r_use`, `chamfer_45_leg` e
`chamfer_bed` é obrigatório e o `build_sheets.py` já cria; só acrescente o que
for específico da peça.

| alias | valor | unidade | origem | formula |
| --- | --- | --- | --- | --- |
| `wall_t` | `=2*<<p_general>>.line_w` | mm | derivado | `n·w` → `derivation.md` |
| `fillet_r_min` | `=max(2*<<p_general>>.line_w; 4*<<p_general>>.layer_h; 0.25*wall_t)` | mm | derivado | `fillet.md` R1–R3 |
| `fillet_r_use` | `=round(fillet_r_min*10)/10` | mm | derivado | arredonda a 0,1 mm |
| `chamfer_45_leg` | `=2*<<p_general>>.line_w` | mm | derivado | `fillet.md` R4 |
| `chamfer_bed` | 0.4 | mm | heuristica | 0,3–0,5 → `fdm.md` |
| `hole_d` | `=<<p_<comp>>.ins_od+2*<<p_<comp>>.c_press` | mm | derivado | insert: datasheet + 0,2 → `derivation.md` |

## Perfil FDM

| Item | Valor | Por quê |
| --- | --- | --- |
| material | <PETG / PLA / ABS-ASA / PA-CF / TPU> | <uso, temperatura, UV> |
| bico | <0.4> mm | <detalhe mínimo = 2×bico> |
| camada | <0.20> mm | `k = layer_h/nozzle` = <0.5> |
| orientação | <base no plano z=0, eixo X ao longo de …> | <anisotropia: Z é a direção fraca> |

Orientação: a carga principal corre **no plano XY** ou **atravessa as
camadas**? Se atravessa, `fillet` não resolve — reoriente a peça ou aumente
`wall_t` (`fillet.md` R1). Suportes: <nenhum / onde, e por quê>. Overhang
medido da vertical: <quantos graus>.

## Critérios de aceite

Verificados pelo lint — objetivo, bloqueia a entrega:

- `scripts/fccheck.sh <peca>.FCStd --baseline out/lint.json --export` → exit 0,
  0 FAIL (lint + geométrico + 3MF em um comando). Regras estáticas L01–L10
  (`references/lint-rules.md`): Label no padrão, `Name == Label` na planilha,
  sem endereço de célula, alias existente, constraint dimensional nomeada,
  `p_general` completo, valor com unidade.
- Geométricas G01–G04 (`--geom`, via `fc.sh`): múltiplos de `line_w`/`layer_h`,
  fillet/chamfer válidos com raio ≥ `fillet_r_min`, bbox/volume registrados; sem interferência
  entre as peças separadas desta spec (`--pairs` com os pares da tabela de
  Interfaces).
- Prova visual (`out/iso.png` + seções `fcmeasure.py --section`) mostrada e
  aprovada no Gate 4, antes do lint.
- `<assert>`: parede ≥ 2×bico, furo ≥ 2×bico, bbox = <x> × <y> × <z> mm e
  volume = <v> mm³ medidos com `fcmeasure.py`.

Julgados pelo revisor (subagente, sem medir):

- <a parede resiste ao esforço declarado na Função>
- <o caminho de carga não depende de camada colada em tração>
- <nenhuma aresta viva onde a mão encosta>
- <o insert tem material suficiente em volta (≥ 1×Ø de parede)>

## Log de revisão

`rev: A` — lint: 0 FAIL, 2 WARN (G01: `slot_w` não é múltiplo de `line_w`).
Revisor: "canto vivo no topo; parede OK". → raio 1,2 mm aprovado, `rev: B`.

## Log de gates

Uma linha por gate, escrita **antes** de seguir para a fase seguinte. Gate sem
linha = gate não confirmado (não avance).

```
gate 1 — OK do usuário (função/interfaces/perfil)
gate 2 — OK do usuário (12 aliases, 4 derivados)
gate 3 — OK do usuário
gate 4 — OK do usuário (out/iso.png + fcmeasure bbox <x>×<y>×<z>)
gate 5 — OK do usuário (0 FAIL, 2 WARN)
gate 6 — OK do usuário (<n> × .3mf)
```

## Migração (só em projeto existente)

- Original: `<caminho no acervo>` · md5 antes `<?>` / depois `<?>` (**intocado**).
- Cópia de trabalho: `<peca>/<peca>.FCStd`.
- Baseline medido: volume `<v>` mm³, bbox `<x>×<y>×<z>` mm, `<n>` sólidos
  (`out/baseline.json`).
- Fidelidade: intocável = <o quê>; pode mudar = <o quê>. Divergência tolerada:
  volume `<±0>` / bbox `<±0>`.
- Mapa `Name`/`Label` (antes → depois) e o que virou constraint nova:

| `Name` atual | `Label` atual | `Label` novo | Ação |
| --- | --- | --- | --- |
| `Sketch001` | `Sketch001` | `grip_wall_sk` | só `Label` (Name fica) |

- Dívida declarada: <ex. `wall_t` real 0.97 ≠ 0.96 — geometria preservada>.
