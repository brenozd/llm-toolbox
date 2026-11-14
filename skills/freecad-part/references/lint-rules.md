# Regras do lint v0.2 — estático (L), geométrico (G) e export

O lint da v0.2 tem **duas camadas**, e as duas fazem parte da entrega:

1. **Estático** (`scripts/fclint.py`): lê o `.FCStd` como zip + XML (`Document.xml`), somente leitura, sem GUI e sem FreeCAD. Códigos `L01`…`L10`.
2. **Geométrico** (`scripts/fcgeom.py`, rodado **dentro do `FreeCADCmd`** via `scripts/fc.sh`): abre o documento e mede forma. Códigos `G01`…`G04`.

O `export` (3MF) é da v0.1 também: `scripts/export_3mf.py`, via `fc.sh`, nome tirado de `p_general` (`<projeto>-<peca>-<material>-<bico>-<camada>.3mf`).

## CLI (contrato)

```
fclint.py <arquivo.FCStd|dir>... [--json] [--baseline FILE] [--update-baseline]
           [--geom [--pairs A:B,...]] [--orphans] [--selftest]
```

- exit `0` = nenhum FAIL · `1` = pelo menos um FAIL · `2` = erro de uso (argumento inválido, arquivo ilegível). WARN/INFO nunca mudam o exit.
- `--json` muda só o formato da saída (mesmo exit).
- `--geom` chama `fc.sh scripts/fcgeom.py <fcstd> --out <json em $HOME>` uma vez por arquivo, lê o JSON e **mescla** os findings `G*` no mesmo relatório/exit. `--pairs A:B,...` (Labels de sólidos) é repassado ao `fcgeom.py`: sem ele o G02 não acusa interferência (ver abaixo).
- `--baseline FILE` é ratchet: só FAIL que não está na baseline quebra o gate; `--update-baseline` regrava e **exige `--baseline FILE`** (exit 2 sem ele — nunca escreve no CWD, que pode ser o acervo). A chave é o **caminho completo resolvido** do `.FCStd`, não o basename: `v1/bob.FCStd` e `v2/bob.FCStd` são documentos distintos e um não mascara a regressão do outro.
- `--selftest` monta documentos sintéticos em `$HOME` e roda as regras sem depender do acervo.

Os dois wrappers que evitam redigitar a pipeline (é o caminho normal na fase 5/6):

```
fccheck.sh  <fcstd> [--pairs a:b[~N][,...]] [--baseline F] [--update-baseline] [--json] [--export]   # lint + --geom (+ 3MF) em UM comando
fcmeasure.py <fcstd> [--faces] [--section axis=valor] [--dist A:B] [--json]  # via fc.sh: bbox, volume, área, sólidos/faces
```

- `fccheck.sh` reusa `fclint.py --geom` e, com `--export`, `export_3mf.py --per-body` (1 Body = 1 `.3mf`); exit igual ao do `fclint.py`. Ele **avisa** (e o resultado não vale) quando o `.FCStd` muda durante a execução (mtime) ou quando existe documento aberto mais novo que o arquivo — sintoma clássico de save via MCP concorrente com lint.
- `fcmeasure.py` é o medidor: substitui sondagem geométrica à mão. `--faces` lista as faces planas por eixo (intervalos, para conferir separação de grooves), `--section axis=valor` corta o sólido num plano (`z=0`) e `--dist A:B` mede face a face. `--json` para a spec.

`fcgeom.py` roda **dentro do FreeCADCmd** — argv: `<fcstd> --out <json> [--pairs A:B,...]`; grava
`{"file", "freecad_version", "findings":[{"rule","severity","object","msg"}]}` com `severity` em `FAIL|WARN|INFO`.
Caminhos de entrada/saída sempre dentro de `$HOME` (o flatpak não vê `/tmp`).

Severidade: **FAIL** quebra o gate; **WARN** reporta e não bloqueia; **INFO** só informa (bbox, volume, versão).

## Camada estática (L)

Toda regra nasce do acervo e tem uma armadilha de falso positivo documentada — foi assim que a lista encolheu de 13 para 10 códigos.

| Código | Regra | Sev. | Lê de | Armadilha de falso positivo |
|---|---|---|---|---|
| **L01** | `Label` fora do padrão de `naming.md`: tipo obrigatório fora dos 8 (`sk pad pkt fil chm lcs dp bdy`), lexema fora de `[a-z0-9_]`, começa com dígito, ou **label duplicado** no documento | FAIL | `<Property name="Label">` de todo objeto | classe fora da lista (`Mirrored`, `Pattern`, `Part::Feature`, `App::Link`) e planilha `p_*`/`d_*` → **WARN**, não FAIL. `PartDesign::Body` tem tipo próprio (`bdy`): Body sem `bdy` no label é WARN de tipo desconhecido, não de classe. Não inferir tipo pelo código para validar a classe |
| **L02** | `Spreadsheet::Sheet` com `Name != Label` | FAIL | `Label` + atributo `name` do objeto | planilha criada antes da convenção; é bug real (`Spreadsheet001`), corrija — não é ruído |
| **L03** | Expressão com **endereço de célula** (`<<Sheet>>.B2`, `$Sheet.B2`) | FAIL | `ExpressionEngine` → `expression` | alias válido não é endereço; referência externa `=File#<<p_general>>.alias` é alias, não endereço |
| **L04** | Alias definido e nunca usado (órfão) | WARN · **off por default** | `Cell alias` × todas as expressões | planilha-espelho (`nas_case`: 0 expressões, ~103 aliases por design) é legítima `[ACERVO]`; parâmetro ainda não ligado é estado normal ("medir na impressora") |
| **L05** | Alias usado e inexistente | FAIL | expressões `<<X>>.alias` × aliases de `X` | só vale quando `X` resolve para `Spreadsheet::Sheet`; `<<sketch>>.Constraints.nome` e `=File#<<Sheet>>.alias` **não** são alias, e `<<Sheet>>.B2` é **endereço de célula** (é o L03 que acusa — o L05 ignora o que tem cara de endereço). Exige mapa **Label→Name** antes de acusar |
| **L06** | Constraint dimensional sem `Name` | FAIL | `<Constrain Type=… Name="">` | usar whitelist de `Type` (abaixo) — heurística de "sem nome" acusa 130 de 150 constraints em `power_strip_support` em vez de 17 `[ACERVO]` |
| **L07a** | Referência entre sketches **por posição** (`Constraints[N]`, `Edge3`, `Face7`) | WARN | `expression` | referência **por nome** (`<<sk>>.Constraints.wall_h`) é o caminho correto e nunca gera finding. Índice é **0-based** `[W-EXPR]` |
| **L08** | Sketch/datum anexado a **face, aresta ou vértice** de geometria gerada | WARN | `AttachmentSupport` `<Link sub="…">` | normalizar antes: `sub` vem como `"XY_Plane."`, `"XY_Plane#."`, `"Face12"`, `"Face1541"`, `""`. Tirar `#`, ponto final e sufixo `NNN`; plano da origem = ok. Regra é de 1 nível (datum→datum→face não é pega) `[W-TNP]` |
| **L09** | `p_general` sem alias mínimo: `nozzle`, `line_w`, `layer_h`, `material`, `tol_xy`, `shrink` | FAIL | `p_general` | exige **presença**, nunca valor: `shrink = 1.0` é o correto para PETG `[FDM §9]` |
| **L10** | Valor numérico **sem unidade** | FAIL | `Cell content` | só linha de comprimento da coluna `unidade = mm`, só literal sem `=`. Texto (`material`), adimensional (`tol_xy` já é mm; `shrink`, contagem de furos) e fórmula que herda unidade **não** acusam `[W-SHEET]` |

**10 códigos** = `L01`…`L06`, `L07a`, `L08`…`L10`. A família L07 tem **só a variante `a`**; não existe L07b (referência por nome não é achado, é o caminho correto — por isso não há código para ela).

Antes de somar: `--baseline <json>` faz o papel de ratchet — só regressão *nova* quebra. `--legacy` foi descartado: 48 dos 60 arquivos são legados, então "modo legado" seria "lint desligado".

## Camada geométrica (G)

Roda só com `--geom`, via `fc.sh`; sem FreeCAD no host o `fclint.py` imprime
`geom não verificado: <motivo>` no stderr e **não** cria finding (não existe
código `G00`: o `G*` não verificado não é achado).

| Código | Regra | Sev. | Como mede | Armadilha de falso positivo |
|---|---|---|---|---|
| **G01** | Aliases `*_wall*` múltiplos de `line_w`; cotas em Z e `Pad.Length` múltiplos de `layer_h` | WARN (INFO quando não dá para verificar) | valor da planilha ÷ `line_w`/`layer_h`, tolerância `1e-3` | **depende da orientação declarada no `spec.md`**: só é múltiplo de camada o que está no eixo Z de impressão. Sem `p_general`, sem `line_w` ou sem o alias `orientation`, a parte correspondente não roda e sai **INFO** (não verificado ≠ não múltiplo). Arredondamento de `fillet_r_use` a 0,1 mm viola de propósito — está na lista de exceções (`chamfer_bed`, `fillet_r_use`) |
| **G02** | Interferência entre peças distintas: `Shape.common().Volume > tol` mm³ | FAIL **só nos pares declarados** | par a par, apenas entre os pares passados em `--pairs A:B,...` (Labels de `PartDesign::Body`/`Part::Feature` com sólido); `A:B~N` tolera até `N` mm³ e **acima disso é FAIL** | **sem `--pairs` não é FAIL**: sai um único INFO com a contagem de pares de sólidos com bbox sobreposta. Em assembly o parafuso e a peça se interpenetram por projeto — no `homelab_rack` o par-a-par dava 319 FAIL irrecuperáveis. Os pares a checar são os da tabela de Interfaces do `spec.md` (peças que a spec separa e que não podem se cruzar); parafuso/insert/rosca **nunca** entram como `A:B`, só como `A:B~N` com o `N` medido antes (rosca macho/fêmea do mesmo par nunca vira par do G02). `App::Link` repetiria o volume do alvo que já está no documento → o `fcgeom.py` **ignora** Link (conta e informa quantos no G04); link nunca é tratado como volume cheio (senão todo `lcs_*`/link vira interferência total). Par declarado que não resolve para dois sólidos = WARN |
| **G03** | `Fillet`/`Chamfer` com `Shape.isValid() == False`, ou valor efetivo ≠ pedido | WARN | `Shape.isValid()`, `Radius` (**Fillet**) / `Size` (**Chamfer**) na propriedade única, contagem de arestas | a propriedade muda com o tipo: `PartDesign::Chamfer` **não tem** `Radius`, tem `Size` — ler só `Radius` deixa o chanfro fora da comparação. Fillet/Chamfer podem ser únicos ou por aresta conforme a versão: **registre na saída** qual dos dois a versão detectada usa (`INFO`) antes de comparar. Raio efetivo limitado pela aresta vizinha é normal, não é erro |
| **G04** | bbox, volume do sólido e aviso de shrink | INFO | `BoundBox`, `Shape.Volume` | nada — é informação para a spec e para o faturamento de material |

O JSON do `fcgeom.py` é a única entrada do `--geom`: o `fclint.py` não abre geometria e o `fcgeom.py` não duplica regra estática.

## L06 — whitelist de `Type` (obrigatório)

Enum `Sketcher::ConstraintType`, índices observados no acervo `[ACERVO]`:

| Dimensional (exige nome) | Nunca nomeada (ignorar) |
|---|---|
| Distance `6`, DistanceX `7`, DistanceY `8`, Angle `9`, Radius `11`, Diameter `18`, Block `17` | Coincident `1`, Horizontal `2`, Vertical `3`, Parallel `4`, PointOnObject `13`, Symmetric `14`, **InternalAlignment `15`** |

Sem a whitelist, `power_strip_support` acusa 130/150; com ela, 17 — que é o número real `[ACERVO]`. `InternalAlignment` existe em todo sketch e nunca é nomeada: se entrar na lista, todo arquivo vira FAIL.

## Parsing: armadilhas do `Document.xml`

| Suposição errada | Realidade |
|---|---|
| elemento `Cells` | é **`Cell`** (singular), atributos minúsculos: `<Cell address="B4" content="=12.5 mm" alias="phone_holder_width"/>` `[ACERVO]` |
| `ConstraintList` com itens `Constraint` | o item é **`<Constrain …/>`**; o nome está em `Name=""` **presente e vazio** nas não nomeadas `[ACERVO]` |
| `path` de expressão sempre `.Constraints.nome` | nomeada → `.Constraints.wall_heigth` (com ponto); indexada → `Constraints[9]` (sem ponto). Regex `^\.Constraints\.` perde 100% das infrações de L03/L07a `[ACERVO]` |
| `<<Parameters>>` é Name | em expressão, `<<X>>` é **Label** → precisa do mapa Label→Name `[W-EXPR]` |
| `sub` sempre `XY_Plane` | aparece `XY_Plane.`, `YZ_Plane.`, `XY_Plane#.`, `XY_Plane001` `[ACERVO]` |

Schema varia entre 1.0 e 1.1: inspecionar os dois `.FCStd` mais antigos e o maior (`Old/gantry_support`, 24,7 MB) antes de confiar no parser.

## Export 3MF (v0.1)

`scripts/export_3mf.py`, rodado via `fc.sh`: `fc.sh scripts/export_3mf.py <fcstd> [--out DIR] [--piece LABEL]` (default: `out/` **ao lado do `.FCStd` do projeto** — nunca a pasta de entrada, que no acervo é somente leitura; `piece` = primeiro `PartDesign::Body`):

- nome `<projeto>-<peca>-<material>-<bico>-<camada>.3mf`, tudo lido de `p_general` + o nome do arquivo;
- formatação **determinística**: `bico` e `camada` sempre com o mesmo número de decimais do perfil (`0.4`, `0.20`, nunca `0.40000001` nem `0.2`); `material` sem espaço nem acento (`PETG`, `PLA`, `ABS`);
- nada de sobrescrever em silêncio: arquivo existente com nome igual é regravado, nome diferente é arquivo novo;
- rodar sem `--out` sobre um `.FCStd` do acervo escreveria `out/` dentro do acervo: passe `--out` sempre que a entrada não for o `.FCStd` do próprio projeto;
- o 3MF não é fonte de verdade — se ele e o `.FCStd` divergirem, o `.FCStd` ganha.

## Goldens (contra o acervo, somente leitura)

Rodar sobre os **60** sem excluir `Old/`; relatório separado dos 51. O diretório é `Old/` maiúsculo — `old/` não exclui nada em FS case-sensitive.

| Arquivo | Expectativa |
|---|---|
| `Power Strip Support/power_strip_support.FCStd` | **≥ 3** L03 |
| `Homelab Rack/homelab_rack.FCStd` | **2** L02 (`Spreadsheet`→`p_general`, `Spreadsheet001`→`p_cabinet`); não existe `Spreadsheet002` — o survey está desatualizado `[ACERVO]` |
| `Sogra/suport_garfo.FCStd` / `pino_pasta.FCStd` | L06 = **12/12** e **4/4** das dimensionais (o arquivo tem 110 constraints; 12 são dimensionais) |
| `bathroom_hook/bathroom_hook.FCStd` | **2** L07a (número exato, não "≥1") |
| `Homelab Rack/nas_case.FCStd` | 0 expressões → L04 (mesmo ligada) acusa ~103; é o controle **negativo** |
| `homelab_rack` | nenhum L01 **FAIL** em `lcs_*`/`j_*` (teste de não-regressão da convenção; uma classe fora da lista é WARN) |
| `homelab_rack` com `--geom` | **nenhum G02 FAIL sem `--pairs`**: a contagem de sobreposições sai como um único INFO (peças declaradas separadas, que não podem se cruzar, só são checadas quando passadas em `--pairs`) |

Reconciliação: contar **por arquivo** (nome → nº de aliases/expressões), não só o total — total igual com erros compensados passa. Totais do acervo: 68 planilhas, 1.850 aliases, 2.351 expressões, 373/5.965 constraints nomeadas `[ACERVO]`.

## Cortadas da v0.1

| Regra | Por que saiu |
|---|---|
| L11 planilha driver que lê o modelo (ciclo) | decidível só pelo prefixo `d_`, valor ~0 e teste caro; o FreeCAD não avisa porque checa dependência por objeto `[W-EXPR]` |
| L12 mais de 1 Body por peça | "peça" não tem definição operacional estática; a regra de domínio é Body = sólido contíguo, não 1 Body/doc. Reprovaria todo documento multi-peça `[ACERVO]` |
| L13 fillet/chamfer antes de pad | não é erro: fillet entre pads que não se tocam é legítimo e a ordem vive em `Group` aninhado; falso positivo estrutural. A ordem correta é prescrita em `fillet.md` |

## Consulta cruzada

- o padrão de nome que L01/L02 verificam: `naming.md`
- os aliases mínimos que L09 exige e a unidade que L10 exige: `measures-table.md`
- por que L07a/L08 são WARN: `practices.md` §2
- o que G01 (múltiplos) e G03 (fillet/chamfer) esperam do perfil: `fdm.md` e `fillet.md`

## Fontes

- `[ACERVO]` `/home/brenozd/Documents/3D Models/` (somente leitura) — contagens e fatos do schema, reproduzíveis rodando `scripts/fclint.py` sobre os 60 `.FCStd`.
- `[W-EXPR]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md
- `[W-SHEET]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Spreadsheet_Workbench.md
- `[W-TNP]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Topological_naming_problem.md
- `[W-NAME]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Object_name.md
- `[W-FEAT]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Feature_editing.md
- `[FDM §9]` https://printfarmcalc.com/reference/shrinkage/ · https://filament2print.com/en/blog/warping-contractions-3d-printing
- 3MF: formato 3D Manufacturing Format (consórcio 3MF); o FreeCAD exporta por `Import`/`Export` com `ImportGui`/`Mesh` — sem página de wiki estável além de https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Import_Export.md
