---
name: freecad-part
description: "Modela uma peça imprimível em FDM no FreeCAD do zero: entrevista, spec em mm, planilhas p_/d_ com alias, modelagem PartDesign, lint estático e geométrico (nomes, planilhas, unidades, múltiplos de camada, interferência, fillet) e export 3MF. Use for: \"modela essa peça no freecad\", \"peça em FreeCAD\", /freecad-part."
metadata:
  version: "0.1.0"
---

# freecad-part

Uma peça por vez, em 6 fases, **com gate de confirmação do usuário entre elas**
(entrevista → spec → planilhas → modelagem → lint → export). Não pule um gate:
sempre que este arquivo diz **gate**, faça a pergunta curta e espere o "ok".

Artefatos, todos dentro de `$HOME` (o flatpak não enxerga `/tmp` e o acervo é
somente leitura):

```
<peca>/
  <peca>.FCStd       # o modelo é a fonte de verdade: geometria + planilhas
  spec.md            # parâmetros, interfaces, perfil FDM, critérios, log de revisão
  out/               # 3MF exportado e saída do lint (fora do git)
```

## Arquivos da skill

| Caminho | O que é |
|---|---|
| `references/naming.md` | `Label`/`Name`, os 7 tipos (`sk pad pkt fil chm lcs dp`), aliases, planilhas |
| `references/measures-table.md` | colunas `alias/valor/unidade/origem/formula`, `p_general`/`p_<comp>`/`d_<comp>` |
| `references/derivation.md` | `line_w`, `wall_t`, `layer_h`, `D_furo`, insert, `shrink` |
| `references/fdm.md` | matriz material × bico × camada, orientação, overhang, tolerância |
| `references/fillet.md` | `fillet_r_min`, fillet × chamfer por orientação, ordem do dress-up |
| `references/practices.md` | TNP, Bowden × CoreXY/1 Body, estrutura, más práticas do acervo |
| `references/lint-rules.md` | **especificação do lint**: L01–L10 (estático), G01–G04 (geométrico), export, CLI |
| `scripts/fc.sh` | roda um script dentro do `FreeCADCmd` (já existe) |
| `scripts/fclint.py` | lint estático + orquestra o `--geom` (existe; `--selftest`) |
| `scripts/fcgeom.py` | lint geométrico, roda **dentro** do FreeCADCmd (existe) |
| `scripts/export_3mf.py` | export 3MF com nome de `p_general` (existe) |
| `templates/spec.md` | esqueleto da spec a copiar (existe) |
| `templates/build_sheets.py` | cria `p_general`/`p_<comp>`/`d_<comp>` com `Name == Label` (existe) |

Se um desses arquivos não existir na sua cópia, faça a fase à mão e diga no fim
que ela foi manual.

## Convenções (resumo — o detalhe está nas references)

- **Label** `<peca>_<funcao>_<tipo>`, `tipo` em `sk pad pkt fil chm lcs dp`;
  `fil` (fillet, raio) e `chm` (chanfro) são **tipos diferentes**; `Name`
  acompanha o `Label`, e o `Label` é único no documento → `naming.md`.
- **Planilhas**: prefixo é o tipo, não sufixo — `p_general`, `p_<comp>`,
  `d_<comp>`; planilha não leva `<peca>` no nome → `naming.md`.
- **Colunas**: `alias`, `valor`, `unidade`, `origem`, `formula`; a unidade vai na
  coluna **e** na célula (`=1.2 mm`) → `measures-table.md`.
- **Sem endereço de célula** (`<<p_general>>.B2`): só alias. **Constraint
  dimensional tem nome** (`Constraints.wall_h`) → `lint-rules.md`.
- **Fillet/chamfer só no fim**, com `d_<peca>.fillet_r_min` e `Fillet.Radius`
  por expressão; o raio é governado pela impressão, não pela mecânica →
  `fillet.md`.
- **Perfil FDM é por projeto** (perguntado na fase 1), nunca herdado de outro
  projeto → `fdm.md`.

## Fase 1 — Entrevista

Entreviste como em `skills/grilling/SKILL.md`: uma rodada por vez, com a opção
recomendada marcada **(Recomendado)**. Fatos (medidas do ambiente, datasheet de
insert, specs de parafuso) são seus, buscados por subagente — não pergunte o que
dá para descobrir. As decisões são do usuário.

Cubra, no mínimo:

1. **Função** da peça e o que ela não precisa fazer.
2. **Interfaces**: com o que a peça encaixa, com que folga, e se o encaixe é
   deslizante, pressionado ou passante (`c_slide`/`c_press`/`c_pass` → `derivation.md`).
3. **Medidas e origem**: o que é medido, o que é assumido (cada valor vira
   `medido`/`assumido` na spec).
4. **Perfil FDM deste projeto — obrigatório**: material, bico, altura de camada
   e orientação de impressão. Sugestão única, oferecida como
   **(Recomendado)**: Ender 3 V3 SE · bico 0.4 · camada 0.20 · PETG · apoiada na
   face maior. Se o usuário trocar qualquer item, o projeto inteiro usa o valor
   dele (`fdm.md`).
5. **Esforço e exposição**: carga principal no plano XY ou atravessando as
   camadas (muda a orientação), e onde a peça fica exposta (`fillet.md` R6).

**Gate 1**: repita em 5 linhas o que entendeu (função, interfaces, perfil
escolhido) e pergunte "ok?".

## Fase 2 — Spec

Copie `templates/spec.md` para `<peca>/spec.md` e preencha: função, interfaces,
tabela de medidas (`alias/valor/unidade/origem/formula`), perfil FDM da fase 1,
orientação declarada (é ela que habilita o G01 do lint) e critérios separados em
**o que o lint verifica** e **o que o revisor julga**. Unidade mm sempre; todo
parâmetro com origem `medido`/`assumido`. Nada de número sem procedência.

**Gate 2**: mostre a tabela de medidas e os critérios; pergunte "ok?".

## Fase 3 — Planilhas

`templates/build_sheets.py` (via `scripts/fc.sh`) cria as planilhas já com
`Name == Label`, aliases e unidades; rode-o e confira o `assert` do `Name`.
Ele **nunca sobrescreve** um `.FCStd` existente (exit 2): se o arquivo já existe,
apague de propósito antes — a fase 3 roda antes da modelagem, e reexecutá-la
depois apagaria a geometria da fase 4.

- `p_general`: `nozzle`, `line_w`, `layer_h`, `material`, `tol_xy`, `shrink` +
  constantes do projeto (`measures-table.md`).
- `p_<comp>`: entradas medidas. `d_<comp>`: só o que é derivado por fórmula.
- Furo de heat-set = datasheet + 0.2 mm; `shrink` PETG = `1.0` (`derivation.md`).
- `tol_xy` é a incerteza da máquina; folga de encaixe é `c_<ajuste>`.

**Gate 3**: mostre os aliases criados e as contas derivadas; pergunte "ok?".

## Fase 4 — Modelagem

1 Body por peça, PartDesign. Sketch e datum **nos planos da origem** (§2 do
`practices.md`), constraints geométricas antes das dimensionais, e **nomeie** as
dimensionais. Ordem: `Pad` → `Pocket` → … → `Fillet`/`Chamfer` no fim, com os
raios de `fillet.md` (côncavo com abertura para baixo = chanfro 45°, nunca
fillet).

Também vale para script: nada de `Face12`/`Edge7`, nada de endereço de célula.

**Gate 4**: diga o que o modelo tem (features, raios, folgas) e pergunte "ok?".

## Fase 5 — Lint (máximo 3 iterações)

```sh
python3 scripts/fclint.py <peca>/<peca>.FCStd --geom
# com pares declarados na tabela de Interfaces do spec.md (só eles vão ao G02):
python3 scripts/fclint.py <peca>/<peca>.FCStd --geom --pairs "Body:lid,Body:clip"
```

Estático (L01–L10) + geométrico (G01–G04) via `fc.sh`; exit `0` limpo, `1` FAIL,
`2` erro de uso. Corrija o FAIL de maior peso, rode de novo, e a cada iteração
grave **uma linha** no log da `spec.md`:

```
rev B — fclint: 0 FAIL, 2 WARN (G01 z_body 57.5 não múltiplo de 0.20, L08
Face12). → z_body arredondado; sketch reancorado no plano da origem.
```

`--pairs` só importa para o G02: sem ele o `fcgeom.py` **não acusa** interferência
(em assembly o parafuso atravessa a peça por projeto) e devolve um INFO com a
contagem de sólidos com bbox sobreposta. Sem FreeCAD no host o `--geom` imprime
`geom não verificado` no stderr e não cria finding — diga que a camada geométrica
não rodou; isso não conta como aprovado.

Três iterações sem passar: entregue a melhor versão, diga o que ficou e por quê.

**Gate 5**: mostre o lint em uma linha; pergunte "ok?".

## Fase 6 — Export

```sh
scripts/fc.sh scripts/export_3mf.py <peca>/<peca>.FCStd --out <peca>/out
```

O default de `--out` já é o `out/` ao lado do `.FCStd` do projeto (nunca a pasta
de entrada), mas passe explícito: rodar sobre um `.FCStd` do acervo sem `--out`
escreveria dentro do acervo. O nome vem de `p_general` + o nome do arquivo:
`<projeto>-<peca>-<material>-<bico>-<camada>.3mf`, com bico/camada no formato
determinístico (`0.4`, `0.20`) e material sem espaço (`PETG`). O `.FCStd` é a
fonte de verdade: se o 3MF divergir, reexporte — não edite o 3MF.

**Gate 6**: mostre o nome e o caminho do `.3mf` gerado; pergunte "ok?" antes de
fechar a entrega.

## Entrega

Diga, em até 15 linhas: caminho do `.FCStd`, da `spec.md` e do `.3mf`, o lint em
uma linha, o perfil FDM usado (para o usuário conferir contra o slicer) e o que
ficou pendente (peça assumida, camada geométrica não rodada, cupom de teste).
**Sem commit, sem tag, sem CHANGELOG** — e nunca escreva em
`/home/brenozd/Documents/3D Models/`.

## Contrato de CLI (as três ferramentas)

```
fclint.py <arquivo.FCStd|dir>... [--json] [--baseline FILE] [--update-baseline] [--geom [--pairs A:B,...]] [--selftest]
                                    # extra: --orphans liga L04 (WARN, off por default)
fcgeom.py <fcstd> --out <json em $HOME> [--pairs A:B,...]   # roda DENTRO do FreeCADCmd, via fc.sh
export_3mf.py <fcstd> [--out DIR] [--piece LABEL]  # via fc.sh; DIR default = out/ ao lado do .FCStd
```

`fclint.py`: exit `0` ok, `1` FAIL, `2` erro de uso; `--geom` chama
`fc.sh scripts/fcgeom.py <fcstd> --out <json em $HOME>` e **mescla** os findings
`G*`; `--update-baseline` só funciona junto de `--baseline FILE` (a chave é o
caminho completo do `.FCStd`, nunca o basename). Detalhe de cada regra:
`references/lint-rules.md`.

## Requisitos

FreeCAD `>= 1.0` com `FreeCADCmd` — `scripts/fc.sh <script.py> [args]` procura
`$FREECADCMD`, PATH, AppImage, flatpak e snap, e **nunca instala**. Python 3
stdlib só (o lint estático não precisa de FreeCAD). Troque arquivos com o
FreeCAD sempre por caminho dentro de `$HOME`, passado como argumento.
