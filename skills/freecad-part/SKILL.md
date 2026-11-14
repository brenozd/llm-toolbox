---
name: freecad-part
description: "Modela ou migra uma peça imprimível em FDM no FreeCAD: entrevista, spec em mm, planilhas p_/d_ com alias, modelagem PartDesign (ou via MCP em documento aberto), prova visual antes do lint, fccheck.sh (lint estático + geométrico + export 3MF). Use for: \"modela essa peça no freecad\", \"conserta/migra esse FCStd\", \"peça em FreeCAD\", /freecad-part."
metadata:
  version: "0.2.0"
---

# freecad-part

**Rode da raiz da skill** (`skills/freecad-part/`): todos os comandos abaixo usam caminho relativo (`scripts/…`, `references/…`).

Uma peça por vez, em 6 fases, **com gate de confirmação do usuário entre elas**. Não pule um gate — e todo gate é **registrado** (ver §Gates). Toda opção de `ask_user_question` tem **≤ 60 caracteres** (acima disso a ferramenta falha).

Artefatos, todos dentro de `$HOME` (o flatpak não enxerga `/tmp`; o acervo é somente leitura):

```
<peca>/
  <peca>.FCStd       # o modelo é a fonte de verdade: geometria + planilhas
  spec.md            # parâmetros, interfaces, perfil FDM, critérios, log de revisão e de gates
  out/               # 3MF exportado, lint.json e PNG de prova (fora do git)
```

## Escolha do modo

| Modo | Quando | Onde muda |
|---|---|---|
| **novo** (default) | não existe `.FCStd` | fases 1→6 |
| **MCP / documento aberto** | o usuário pede "o MCP do FreeCAD" ou já tem documento na GUI | §MCP antes das fases 4–6 |
| **migração** | existe um `.FCStd` que já é a peça | §Migração antes da fase 1 |

## Arquivos da skill

| Caminho | O que é |
|---|---|
| `references/naming.md` | `Label`/`Name`, os 8 tipos (`sk pad pkt fil chm lcs dp bdy`), aliases, planilhas |
| `references/measures-table.md` | colunas `alias/valor/unidade/origem/formula`, `p_general`/`p_<comp>`/`d_<comp>` |
| `references/derivation.md` | `line_w`, `wall_t`, `layer_h`, `D_furo`, insert, `shrink`, fórmulas |
| `references/fdm.md` | matriz material × bico × camada, orientação, overhang, tolerância |
| `references/fillet.md` | `fillet_r_min`, fillet × chamfer por orientação, ordem do dress-up |
| `references/thread.md` | rosca: enums (`M6x1.0`, `pitch-height-angle`), `ModelThread` + `Refine`, par macho/fêmea |
| `references/practices.md` | TNP, Bowden × CoreXY, Body × Std Part, más práticas do acervo |
| `references/lint-rules.md` | **especificação do lint e do export**: L01–L10, G01–G04, CLI |
| `scripts/fc.sh` | roda um script dentro do `FreeCADCmd` |
| `scripts/fccheck.sh` | **um comando**: lint + geométrico (+ `--export`), com aviso de arquivo alterado |
| `scripts/fcmeasure.py` | mede o `.FCStd`: bbox, volume, área, nº de sólidos/faces, seções e distâncias |
| `scripts/fclint.py` | lint estático + orquestra o `--geom`; `--baseline`, `--selftest` |
| `scripts/fcgeom.py` | lint geométrico, roda **dentro** do FreeCADCmd |
| `scripts/export_3mf.py` | export 3MF com nome de `p_general` |
| `templates/spec.md` | esqueleto da spec — **copie**, nunca edite o template |
| `templates/build_sheets.py` | **copie** para `<peca>/build_sheets.py` e edite a cópia |

Se um desses arquivos não existir na sua cópia, diga isso na entrega e faça só aquela fase à mão.

## Regras que não se negociam (detalhe nas references)

- `Label` `<peca>_<funcao>_<tipo>` (`sk pad pkt fil chm lcs dp bdy`), `Name` acompanha o `Label` → `naming.md`.
- Planilha por prefixo (`p_general`, `p_<comp>`, `d_<comp>`), alias nunca endereço de célula, toda constraint dimensional nomeada → `naming.md`, `lint-rules.md`.
- Fillet/chamfer no fim, raio por `d_<peca>.fillet_r_min`; perfil FDM é do projeto, nunca herdado → `fillet.md`, `fdm.md`.

## Fase 1 — Entrevista

Entreviste como em `skills/grilling/SKILL.md`: uma rodada por vez, opção recomendada marcada **(Recomendado)**. Fatos (datasheet, specs de parafuso, medidas do ambiente) são seus, buscados por subagente — não pergunte o que dá para descobrir. As decisões são do usuário.

1. **Função** da peça e o que ela não precisa fazer.
2. **Interfaces**: com o que encaixa, com que folga, deslizante/pressionado/passante (`c_slide`/`c_press`/`c_pass` → `derivation.md`).
3. **Mecanismo de fixação e montagem** (não é dimensão): que força a peça faz, em que direção, com que elemento (parafuso, insert, cola, encaixe elástico) — e qual eixo **aperta** × qual eixo **encaixa** × qual eixo **desliza**. É o item que mais volta como retrabalho.
4. **Medidas e origem**: o que é medido, o que é assumido (vira `medido`/`assumido` na spec).
5. **Perfil FDM deste projeto — obrigatório**: material, bico, camada e orientação. Recomendado: Ender 3 V3 SE · bico 0.4 · camada 0.20 · PETG · apoiada na face maior (`fdm.md`).
6. **Esforço e exposição**: carga no plano XY ou atravessando as camadas, e onde a peça fica exposta (`fillet.md` R6).
7. **Projeto existente?** (se §Migração) O que é **intocável** e o que pode mudar: a geometria atual é fidelidade obrigatória ou é ponto de partida? Sem essa resposta, a migração preserva tudo.

**Gate 1**: repita em 5 linhas o que entendeu (função, interfaces, mecanismo, perfil) e pergunte "ok?".

## Fase 2 — Spec

Copie `templates/spec.md` para `<peca>/spec.md` e preencha: função, mecanismo de fixação, interfaces, tabela de medidas (`alias/valor/unidade/origem/formula`), perfil FDM, orientação declarada (é ela que habilita o G01), critérios separados em **o que o lint verifica** e **o que o revisor julga**. Unidade mm sempre; nada de número sem procedência.

**Gate 2**: mostre a tabela de medidas e os critérios; pergunte "ok?".

## Fase 3 — Planilhas

Copie `templates/build_sheets.py` para `<peca>/build_sheets.py`, edite **a cópia** (a skill é read-only) e rode via `scripts/fc.sh`; confira o `assert` do `Name`. Ele **nunca sobrescreve** um `.FCStd` existente (exit 2) — na migração, a fase 3 é manual (§Migração). Conteúdo das planilhas: `measures-table.md`.

**Gate 3**: mostre os aliases criados e as contas derivadas; pergunte "ok?".

## Fase 4 — Modelagem

1 Body por peça (`Label` com tipo `bdy`), PartDesign. Sketch e datum **nos planos da origem** (§2 de `practices.md`); geométricas antes das dimensionais, e **nomeie** as dimensionais: cota que não existe (raio fixado por geometria, retângulo cotado só por lados) tem de ser **criada** como constraint nomeada, não só renomeada. Ordem: `Pad` → `Pocket` → … → `Fillet`/`Chamfer` no fim. Roscas e knurl: `thread.md`.

Também vale para script: nada de `Face12`/`Edge7`, nada de endereço de célula.

### Gate 4 — prova antes de pedir "ok"

Mostre ao usuário, **antes de qualquer lint**, no mínimo:

1. **prova visual**: PNG isométrico em `<peca>/out/iso.png` (se houver GUI/MCP: `FreeCADGui…saveImage`; se não houver, uma **seção por eixo** com `scripts/fcmeasure.py --section z=0`, `x=0`, `y=0` + as vistas discutidas) — imagem que o usuário consegue abrir, não descrição;
2. **prova dimensional**: `scripts/fcmeasure.py <fcstd> --faces --dist A:B` com as cotas que a spec promete (volume, bbox, folgas).

Feche com uma frase explícita de eixos: "eixo do encaixe = X, eixo do aperto = Y, eixo do deslizamento = Z — confere?". Gate 4 sem imagem/seção **não aconteceu**.

## Fase 5 e 6 — verificação e export (uma rodada, um comando)

```sh
# passo 0, uma vez, depois do Gate 4: fixa o ruído de hoje como baseline
scripts/fccheck.sh <peca>/<peca>.FCStd --baseline <peca>/out/lint.json --update-baseline

# a rodada: estático + geométrico + export, com os pares que a spec separa
scripts/fccheck.sh <peca>/<peca>.FCStd --baseline <peca>/out/lint.json \
    --pairs "grip:bracket,grip:lid~8" --export
```

O `fccheck.sh` faz lint + geométrico (+ export) em **um** comando, numa passada só, e **avisa** quando o `.FCStd` mudou durante a execução (mtime) ou existe documento aberto mais novo — se avisar, salve e rode de novo; o resultado anterior não vale. Sem FreeCAD no host o `--geom` imprime `geom não verificado` no stderr e não cria finding: diga que a camada geométrica não rodou, isso não conta como aprovado.

`--pairs` só aceita pares que **a spec separa**:

- `a:b` — não pode interferir: qualquer intersecção é **FAIL** (duas peças que se montam justapostas);
- `a:b~N` — interferência **intencional** tolerada até `N` mm³ (parafuso dentro da rosca, insert no furo): acima de `N` é **FAIL**.

**Nunca declare parafuso/insert/rosca como `a:b`** — eles se interpenetram por projeto e o exemplo positivo gera um FAIL irrecuperável (§`lint-rules.md` G02). Sem `--pairs` o G02 só informa quantos sólidos têm bbox sobreposta.

Corrija o FAIL de maior peso e repita, no máximo 3 iterações, gravando **uma linha por rodada** no log da `spec.md` (formato em `templates/spec.md`). Três iterações sem passar: entregue a melhor versão e diga o que ficou.

Export: **1 Body = 1 arquivo `.3mf`** — o `--export` do `fccheck.sh` já exporta todos os Bodies (`export_3mf.py --per-body`); se preferir um por vez, `scripts/fc.sh scripts/export_3mf.py <fcstd> --piece <Label>`. Limpe `out/*.3mf` antes de cada rodada, senão sobra 3MF velho na entrega. Nome e caminho: `lint-rules.md` §Export.

**Gate 5** (lint): mostre uma linha — `0 FAIL, 2 WARN (…)` — e o que sobrou de WARN; pergunte "ok?".
**Gate 6** (export): mostre nome + caminho de **cada** `.3mf`; pergunte "ok?" antes de fechar.

## Gates — como registrar (gates 5/6 não podem ser pulados)

Gate pulado é gate reprovado. Emende a linha no `spec.md` **antes** de seguir para a fase seguinte, uma por gate:

```
gate 4 — OK do usuário (PNG out/iso.png + fcmeasure bbox 31.78×24.69×30.00)
gate 5 — OK do usuário (0 FAIL, 2 WARN G03)
gate 6 — OK do usuário (2 × .3mf)
```

Gate sem linha no log = não confirmado: repita a pergunta em vez de avançar.

## MCP / documento aberto (quando o usuário pede o MCP do FreeCAD)

- Modelar via `execute_python` no documento vivo é permitido; **`fccheck.sh`, `fcmeasure.py`, `export_3mf.py` leem o arquivo salvo**, nunca a memória do FreeCAD.
- **Sempre `doc.save()` na mesma chamada MCP que alterou o modelo**, e só então rode `fccheck.sh`/`fcmeasure.py` — em sequência, **nunca no mesmo bloco paralelo do save** (o lint leria o arquivo anterior e você repetiria o resultado antigo).
- Save concorrente a lint/export é sempre bug: um escritor por arquivo.
- Sem MCP disponível, trabalhe no arquivo e rode `scripts/fc.sh` nele; não tente pilotar a GUI.
- Screenshot por MCP falha com frequência: a prova do Gate 4 cai para seção/dimensional (`fcmeasure.py`).

## Migração de projeto existente

O `.FCStd` já existe e já é a peça. A entrevista continua (fase 1), mas a fase 3 é manual e a fase 4 é renomear/corrigir, não remodelar.

1. **Copie** o `.FCStd` para `<peca>/` dentro de `$HOME` e trabalhe só na cópia. Original **read-only**: registre o `md5sum` antes e depois e confirme que não mudou.
2. **Baseline antes de tocar**: `scripts/fcmeasure.py <copia> --json` → volume, bbox e nº de sólidos/faces, anotados na spec (§Migração). É a régua de fidelidade: depois da migração, volume e bbox não podem divergir além do que o usuário autorizou.
3. **Mapa `Name`/`Label`**: liste todos os objetos e cole na spec antes de renomear. `Name` não é renomeável — renomear só o `Label` é barato e faz o L01 passar; recriar para `Name == Label` é caro e muda expressões. Pergunte qual dos dois o usuário quer.
4. **Cota inexistente**: onde a geometria está fixa por construção e não por cota (arco `R37`, retângulo 22×10), **crie** a constraint dimensional e nomeie — o L06 exige nome em toda dimensional; o que legitimamente não é cota vai no log da spec.
5. **`wall_t`/`fillet_r_min`**: só normalize **com consentimento explícito** — mudar o valor muda a geometria e o volume. Default da migração é preservar a geometria e registrar a divergência como dívida.
6. **Planilhas**: `build_sheets.py` recusa `.FCStd` existente (exit 2) → crie `p_general`/`p_<comp>`/`d_<comp>` dentro do documento existente e confira `Name == Label`.
7. **Entrega**: o resultado vai para a cópia em `$HOME/<peca>/`. Escrever em `/home/brenozd/Documents/3D Models/` é permitido **somente** na pasta de destino que o usuário confirmou, e ainda assim em arquivos novos — nunca sobrescrevendo o original.

## Entrega

Até 15 linhas: caminhos do `.FCStd`, da `spec.md` e do(s) `.3mf`, o lint em uma linha, o perfil FDM usado (para conferir contra o slicer), o log dos gates e o que ficou pendente (peça assumida, camada geométrica não rodada, cupom de teste, dívida de `wall_t` na migração). **Sem commit, sem tag, sem CHANGELOG.**

## Requisitos

FreeCAD `>= 1.0` com `FreeCADCmd` — `scripts/fc.sh` procura `$FREECADCMD`, PATH, AppImage, flatpak e snap, e **nunca instala**. Python 3 stdlib só para o lint estático. Arquivos trocados com o FreeCAD sempre por caminho dentro de `$HOME`, passado como argumento.

CLI de cada ferramenta (`fclint.py`, `fcgeom.py`, `fccheck.sh`, `fcmeasure.py`, `export_3mf.py`), severidade por regra e detalhe de G01–G04: `references/lint-rules.md`.
