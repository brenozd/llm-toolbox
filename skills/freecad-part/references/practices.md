# Boas e más práticas — com o acervo real como evidência

O acervo tem 60 `.FCStd` (51 fora de `Old/`), 68 planilhas em 48 arquivos, 1.850 aliases e 2.351 expressões `[ACERVO]`. Ele é a referência de **o que aconteceu**, não de o que fazer: 373 de 5.965 constraints são nomeadas (6%), e é justamente esse o problema.

## 1. Estrutura do projeto

`
<peca>/
  <peca>.FCStd       # fonte de verdade: geometria + planilhas
  spec.md            # função, interfaces, medidas, perfil FDM, log de revisão
  out/               # 3MF e saída do lint (fora do git)
`

Um `.FCStd` por peça, com os `Std Part`/`Body` dela dentro — é o layout que o `SKILL.md` prescreve e o único que o `fclint.py` assume. O acervo usa `<Projeto>/<doc>.FCStd` + `scripts/` + `reference/` (vários `Std Part` por documento); ao editar um projeto existente, siga o layout dele `[ACERVO]`. Entrega: caminho do `.FCStd`, da spec, do 3MF, lint em uma linha e pendências — sem commit.

## 2. TNP: a regra que organiza todas as outras

> "Avoid attaching sketches and custom datum geometry to generated geometry, that is any face, edge or vertex, of the model's solid. Attach them to standard planes/axes instead." — `[W-FEAT]`

- Sketch e datum **nos planos da origem** do Body, ou em datum preso a esses planos `[W-TNP]`.
- Datum sobre datum é aceitável ("since datum planes are very simple objects, the risks … is less"), mas corrente longa continua sendo risco `[W-TNP]`.
- `Face3`/`Edge7` em expressão ou em seleção de TechDraw antes do modelo estabilizar: não `[W-TNP]`.
- A 1.0 melhorou muito e **não** resolveu: "The TNP problem is not completely solved and further improvements will follow" `[W-REL10]`; bug residual de mapeamento de elementos `[ISSUE-17232]`.

**Evidência no acervo:** 211 anexos `sub="Face#"`, 12 `sub="Edge#"` e 136 `sub=""` só nos documentos inspecionados `[ACERVO]` — a assinatura do TNP é o índice de face colapsando. E `bathroom_hook` referencia sketch por posição (`Constraints[N]`, 2 ocorrências) em vez de por nome `[ACERVO]`.

## 3. Body, Part e Std Part

| Objeto | Papel | Regra dura |
|---|---|---|
| PartDesign Body | modela **um** sólido contíguo | "A Body ***MUST*** be a single contiguous solid" — toda feature tem de tocar a anterior `[W-FEAT]` |
| Std Part | container de montagem/organização | um objeto pertence a um único Part; não modela `[W-STD]` |

- **1 Body por peça**, e o Body tem de ser um sólido contíguo. Peça que só se toca por parafuso/cola não é um Body: são dois Bodies num `Std Part`.
- Todo `PartDesign::Body` leva `Label` com tipo **`bdy`** (`grip_body_bdy` → `naming.md`): sem isso o L01 acusa tipo desconhecido em toda peça "1 Body".
- Projeto de 2 peças = **1 `Std Part` + 2 Bodies + 1 `spec.md` + 2 `.3mf`** (um por Body, `export_3mf.py --piece <Label>`) + 1 lint. A spec é uma só: a tabela de Interfaces separa o que não pode se cruzar (G02) do que se interpenetra por projeto.
- **Não** existe regra "1 Body por documento": documento multi-peça com vários `Std Part` é correto (é o formato do acervo). Foi por isso que a regra de lint "mais de 1 Body por peça" saiu da v0.1 — não tem definição operacional estática.
- Não misturar Part (CSG) com PartDesign no mesmo Body: "It is also typically recommended that new users not mix them" `[W-FEAT]`.

## 4. Sketches

- Vários sketches simples > um sketch gigante: "A series of simple sketches is easier to manage than a single complex one" `[W-SKETCH]`.
- Perfil sempre fechado; sem isso o sketch não gera sólido `[W-SKETCH]`.
- Restrições geométricas primeiro, depois as dimensionais, trava por último `[W-SKETCH]`.
- **Toda constraint dimensional tem nome** — é o único jeito de referenciar por nome em vez de `Constraints[9]` (índice 0-based) `[W-EXPR]`. Geometria (coincidente, horizontal, vertical, simétrico) não se nomeia; `InternalAlignment` nunca.
- Fillet no sketch: evitar, aplicar como feature 3D `[W-SKETCH]` (ver `fillet.md`).
- Geometria de referência convertida em geometria comum é fonte de quebra silenciosa: manter como referência quando possível.

**Evidência:** `suport_garfo` 12/12 e `pino_pasta` 4/4 constraints dimensionais **sem nome** (100%) `[ACERVO]`; `power_strip_support` 17/25 `[ACERVO]`.

## 5. Planilhas e expressões

- Referência **por alias**, nunca por endereço: "best practice is to give the cell an alias name and use that" `[W-SHEET]`. Endereço quebra ao inserir linha — e `power_strip_support` tem 3 expressões por endereço (`<<Parameters>>.B1`, `.B2`, `.B3`) convivendo com o resto por nome `[ACERVO]`.
- Unidade em toda célula de comprimento: "it is unwise to not enter the unit" `[W-SHEET]`.
- Planilha **driver** ≠ planilha que **lê o modelo**: "you should not have a spreadsheet which contains both cells whose values are used to specify parameters to the model, and cells whose values use output from the model" `[W-SHEET]`. O FreeCAD checa dependência por objeto, não por propriedade, então ele **não** avisa `[W-EXPR]`.
- Não usar *Hide dependency of binding* para driblar: "can be dangerous because broken dependencies can damage your FreeCAD file" `[W-SHEET]`.
- Deletar célula apaga conteúdo, propriedade e alias, sem aviso `[W-SHEET]`.
- Custo aceito: editar planilha força recompute do modelo `[W-SHEET]`.
- Name == Label na planilha desde a criação; o FreeCAD sufixa `001` em vez de falhar. Precedente: `homelab_rack` tem `Spreadsheet`→`p_general` e `Spreadsheet001`→`p_cabinet` `[ACERVO]`.

## 6. Dress-up

Fillet e chamfer no **fim** da árvore, depois de todos os pads/pockets: "Use dress ups, like fillets and chamfers, as late in the feature tree as possible" `[W-FEAT]`. Meio da árvore quebra quando a montante muda. Raio e orientação: `fillet.md`.

## 7. Más práticas vistas no acervo

| Má prática | Efeito | Onde |
|---|---|---|
| Depender de `Sketch001`/`Pad002` como documentação | ilegível em 6 meses, quebra em assembly (renumeração `NNN` destrói esquema de part number) `[DEVTALK]` | regra geral |
| Planilha chamada `Spreadsheet` com Label `p_general` | lint L02, referência por label fica obscura | `homelab_rack` |
| Expressão por endereço de célula | desloca ao inserir linha, sem aviso | `power_strip_support` (3) |
| Constraint dimensional sem nome | obriga `Constraints[N]`, que é posicional | `suport_garfo`, `pino_pasta` |
| Sketch anexado a face gerada | TNP: quebra silenciosa ao editar a montante | 211 ocorrências |
| Planilha-espelho sem papel declarado | 103 aliases "órfãos" por design | `nas_case` (0 expressões) |
| Fillet/chamfer no meio da árvore | quebra ao mudar dimensão a montante | ver L13 cortada em `lint-rules.md` |

## 8. Entrega (export)
- `<projeto>-<peca>-<material>-<nozzle>-<layer>.3mf`; decimal com ponto e valor como está no alias (`0.4`, `0.20` → **`0.2`**: evitar `"0.20"` no nome, formate com 2 casas só quando o valor tiver), material sem espaço nem acento `[ACERVO]`.
- O nome do 3MF do acervo antigo (`<doc>-<Body>.3mf`, 86 arquivos) é **outro** padrão: não há reconciliação possível com entrega velha — vale só para entrega nova.
- Antes de exportar: lint estático limpo e `Body` correto (não um feature sob o Body).

## 9. Projeto existente (migração)

Editar um `.FCStd` que já é a peça é outro trabalho: o acervo é **somente leitura** e o modelo atual é a referência de fidelidade.

- Copie para `<peca>/` no `$HOME` e registre o `md5sum` do original antes/depois — original intocado é prova, não promessa.
- Levante volume e bbox **antes** de tocar (`fcmeasure.py --json`): é a régua contra a qual a migração se justifica.
- Layout do acervo (`<Projeto>/<doc>.FCStd` + `scripts/` + `reference/`, vários `Std Part`) é o que vale ao editar projeto existente; a estrutura de §1 é a de projeto novo.
- Escrever no acervo só na pasta de destino que o usuário confirmou, em arquivos novos.

## 10. Fontes

`[ACERVO]` `/home/brenozd/Documents/3D Models/` (somente leitura) — 60 `.FCStd`, contagens reproduzíveis com `scripts/fclint.py` ·
`[W-FEAT]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Feature_editing.md ·
`[W-TNP]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Topological_naming_problem.md ·
`[W-STD]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Std_Part.md ·
`[W-SKETCH]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Sketcher_Workbench.md ·
`[W-SHEET]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Spreadsheet_Workbench.md ·
`[W-EXPR]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md ·
`[W-REL10]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Release_notes_1.0.md ·
`[ISSUE-17232]` https://github.com/FreeCAD/FreeCAD/issues/17232 ·
`[DEVTALK]` https://devtalk.freecad.org/t/feature-request-object-name-conflict-resolution/7113
