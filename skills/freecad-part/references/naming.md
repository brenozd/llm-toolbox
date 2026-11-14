# Nomenclatura de objetos, Labels e aliases

Regra: **`Label` é o nome humano (inglês), `Name` é o interno e não é renomeável.**
A árvore mostra o `Label` — "whenever a new object is created, it is a good practice to change the `Label` to a more descriptive string" `[W-NAME]`.

`
<peca>_<funcao>_<tipo>        ex.: lamp_case_wall_sk      (Label, inglês, minúsculo)
`

Palavras em inglês; o texto desta reference está em português. Placeholders (`peca`, `funcao`, `tipo`) descrevem; nunca viram label em português (`peca_lateral`, `suporte`, `Luminária` = errado).

## Lexema (L01)

| Regra | Detalhe | Fonte |
|---|---|---|
| Alfabeto | `[a-z0-9_]+` apenas | `[W-NAME]`: `Name` aceita só `[_0-9a-zA-Z]` |
| Primeiro char | letra (nunca dígito, nunca `_`) | `[W-NAME]`: "cannot start with a number" |
| Maiúscula/acento/hífen | proibido — normalizar para ASCII: `á→a`, `ç→c`, `-→_`, e descartar `#`, `.`, `"`, espaço | `[W-NAME]` restringe o `Name`; derivar `Name` do `Label` exige a normalização |
| Unicidade | `Label` único no documento (FAIL se duplicado) | `[W-EXPR]`: "If you want to use labels they must be unique" |
| Segmentos | 2 a 4, separados por `_`; o **lexema do tipo** é obrigatório, em qualquer posição | prefixo (`lcs_rail_right_front`) e sufixo (`rail_right_lcs`) passam iguais |
| Peça em todos | o segmento `peca` aparece em todo objeto da peça; **exceção: toda planilha `p_*` e `d_*`** (`p_general`, `p_<comp>`, `d_<comp>` — o prefixo já diz o papel, `<peca>` ali é redundante e estoura o limite de 4 segmentos) | expressão por `<<Label>>` só é segura com label único `[W-EXPR]` |
| Repetição | dress-up repetido no mesmo elemento ganha ordinal de 2 dígitos: `case_corner_01_fil`, `case_corner_02_fil` | `[W-EXPR]`: label único é o que permite expressão por nome |
| Tipo desconhecido | classe que não está na tabela abaixo → **WARN** (não FAIL) | `[W-NAME]`: a classe não restringe o `Label` |

Precedente real de normalização no acervo: `luva_de_terminal_3-4in_x_3in_x_115mm` (hífen, começa com `l`) e `Luminária` (acento) não sobrevivem como `Name` sem higienizar `[W-NAME]`.

## Os 8 tipos

| Código | Significado | Classe FreeCAD típica | Exemplo de Label |
|---|---|---|---|
| `bdy` | corpo do PartDesign (container do sólido) | `PartDesign::Body` | `case_lid_bdy` |
| `sk` | sketch | `Sketcher::SketchObject` | `case_wall_sk` |
| `pad` | feature aditiva de sólido | `PartDesign::Pad`, `::Revolution`, `::AdditivePipe` | `case_lid_pad` |
| `pkt` | feature subtrativa de sólido | `PartDesign::Pocket`, `::Hole`, `::Groove` | `case_port_pkt` |
| `fil` | fillet (raio) | `PartDesign::Fillet` | `case_corner_01_fil` |
| `chm` | chamfer (chanfro) | `PartDesign::Chamfer` | `case_bed_chm` |
| `lcs` | sistema de coordenadas local / datum point | `Part::LocalCoordinateSystem`, `PartDesign::CoordinateSystem` | `lcs_rail_right_front` |
| `dp` | datum plane / linha / ponto de referência | `Part::DatumPlane`, `PartDesign::Plane` | `dp_bed_ref` |

- `fil` ≠ `chm`: no acervo há 30 `PartDesign::Fillet` e 14 `PartDesign::Chamfer` `[ACERVO]`. Um código só faz o label mentir.
- `bdy` existe porque todo `PartDesign::Body` precisa de label próprio: sem o tipo, o Body cai em "tipo desconhecido" e o L01 emite um **WARN permanente** em toda peça "1 Body por peça". Label do Body é `<peca>_<funcao>_bdy` (`grip_body_bdy`); o Body não tem geometria, o `pad`/`pkt` dentro dele tem.
- **Fora da lista v0.1** (`Mirrored`, `MultiTransform`, `PolarPattern`, `Part::Feature`, `App::Link`, `BaseFeature`) → L01 WARN, nunca FAIL.
- Não existe tipo de planilha: planilha é prefixo (`p_`/`d_`), nunca `<peca>_<funcao>_sp`.

## Planilhas: prefixo, não sufixo

| Label | Papel | Conteúdo |
|---|---|---|
| `p_general` | perfil de impressão do projeto — **único label sem `peca`** | `nozzle`, `line_w`, `layer_h`, `material`, `tol_xy`, `shrink` + constantes do projeto |
| `p_<comp>` | entradas do componente (`p_lid`, `p_rail`) | medidas de projeto, do datasheet ou medidas na peça real |
| `d_<comp>` | derivados do componente (`d_lid`) | só fórmula, lendo `p_general` e `p_<comp>` |

`Name` de planilha **não é renomeável**: nasce no `Name`, e o FreeCAD sufixa em colisão (`Spreadsheet`, `Spreadsheet001`) em vez de falhar. Por isso: criar com o nome final e `assert sheet.Name == "p_lid"` logo depois — é a única defesa `[ACERVO]`. Precedente do bug: `homelab_rack` tem `Spreadsheet`→`p_general` e `Spreadsheet001`→`p_cabinet` `[ACERVO]`.

## Assembly

Joint/assembly segue convenção de fato do acervo (11 arquivos com assembly): `j_<a>_to_<b>`, ex. `j_door_to_cabinet` `[ACERVO]`. É prefixo, não sufixo — mais um motivo para L01 não exigir ordem.

## Consulta cruzada

- colunas de planilha e unidades: `measures-table.md`
- fórmulas que geram os aliases: `derivation.md`
- checagem automática de tudo isto: `lint-rules.md` (L01, L02, L04, L05)

## Fontes

- `[W-NAME]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Object_name.md
- `[W-EXPR]` https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md
- `[ACERVO]` `/home/brenozd/Documents/3D Models/` (somente leitura) — convenções de fato, contagens e casos reais; reproduzível com `scripts/fclint.py`.
