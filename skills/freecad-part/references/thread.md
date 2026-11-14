# Rosca: Hole com rosca, macho, e quando modelar

Tudo aqui foi **verificado no binário 1.1.4** (`scripts/fc.sh --version` → `flatpak … 1.1.4`) rodando documentos sintéticos sob `$HOME`. Números medidos num pad Ø20 × 10 mm com furo Ø6 × 10 mm passante.

**Símbolos:** `P` = passo · `D` = diâmetro nominal · `line_w`/`layer_h` = bico/camada · `clr` = `CustomThreadClearance`.

## 1. Os enums reais (a causa dos 6 turnos perdidos)

`PartDesign::Hole`, depois de `ThreadType != None` (o `ThreadSize` só existe **depois** disso — antes ele é `['---']`):

| propriedade | valores exatos (copiados do binário) |
|---|---|
| `ThreadType` | `None`, `ISOMetricProfile`, `ISOMetricFineProfile`, `UNC`, `UNF`, `UNEF`, `NPT`, `BSP`, `BSW`, `BSF`, `ISOTyre` |
| `ThreadSize` (ISO) | `M1x0.25` … `M5x0.8`, `M6x1.0`, `M8x1.25`, `M10x1.5`, `M12x1.75` … `M68x6.0` — **sempre com o passo**: `M6x1` **não** existe → `ValueError: 'M6x1' is not part of the enumeration` |
| `ThreadClass` | `4G`, `4H`, `5G`, `5H`, `6G`, `6H`, `7G`, `7H`, `8G`, `8H` (default `4G`) |
| `ThreadFit` | `Medium`, `Fine`, `Coarse` |
| `ThreadDepthType` | `Hole Depth`, `Dimension`, `Tapped (DIN76)` |
| `ThreadDirection` | `Right`, `Left` |
| `HoleCutType` | `None`, `Counterbore`, `Countersink`, `Counterdrill` |
| `DrillPoint` | `Flat`, `Angled` (com `DrillPointAngle`, default 118°) |
| `DepthType` | `Dimension`, `ThroughAll`, `UpToLast`, … |

`PartDesign::Helix` (Additive/Subtractive) — `Mode` é **minúsculo**, e `Pitch-Height-Angle` (caixa de título) é inválido:

`Mode` = `pitch-height-angle`, `pitch-turns-angle`, `height-turns-angle`, `height-turns-growth`.

Não existem neste binário: `PartDesign::Thread`, `PartDesign::AdditiveThread`, `PartDesign::SubtractiveThread`, `PartDesign::ThreadProfile`, `Part::Thread` (todos `is not a document object type`). `ThreadProfile` é **addon** (mwganson 1.98, `Part::Helix` por baixo), presente aqui em `~/.var/app/org.freecad.FreeCAD/data/FreeCAD/Mod/ThreadProfile` — só GUI, não é workbench do FreeCAD stock: em `FreeCADCmd` faça `Part::Helix`/`Part.makeThread`.

## 2. Receita mínima (fêmea) — o que a spec chama de "furo roscado"

```python
h = body.newObject("PartDesign::Hole", "hole")
h.Profile = sk                 # sketch com o círculo; Hole corta no -normal → use Reversed ou anexe o sketch na face
h.Diameter = 6.0; h.Depth = 10.0
h.ThreadType = "ISOMetricProfile"
h.ThreadSize = "M6x1.0"
h.Threaded = True              # NÃO vem True só de escolher Size (medido: fica False)
h.ModelThread = True           # False = cosmética, não sai no 3MF
```

Ordem importa: `ThreadType` → `ThreadSize` → `Threaded` → `ModelThread` → `recompute()`. `ModelThread` é caro (malha de hélice por furo) e pode deixar o `Shape` inválido/auto-intersectado: toggle `Refine` na feature e recomputar antes de acusar defeito (`fccheck.sh` avisa).

### Cosméticas vs. modelada — medido (Ø6, prof. 10)

| config | volume removido | Ø efetivo | bbox Z |
|---|---|---|---|
| sem rosca | 282,743 mm³ | 6,000 | 0,000 … 10,000 |
| `Threaded=True`, `ModelThread=False` | 196,350 mm³ | **5,000** = `D − P` (furo de broca) | 0,000 … 10,000 |
| `ModelThread=True` | 232,232 mm³ | 5,438 | **−0,562 … 10,124** |

Três consequências que custam retrabalho:

1. **Cosmética mexe na geometria** (furo vira Ø5,0), mas **não gera filete**: o 3MF sai com furo liso. Rosca "de verdade" no arquivo impresso = `ModelThread=True`.
2. `ModelThread` **transborda as faces**: ~`P/2` além de cada ponta (aqui 0,56 mm). Peça com altura crítica muda de bbox — confira com `fcmeasure.py` antes do export.
3. `Hole` corta no sentido −normal do sketch. Sketch no `XY_Plane` sem `Reversed=True` põe a rosca **fora** do sólido (medido: `zmin = −0,999`, nada removido).

### Folga de rosca impressa — o botão que funciona

| ajuste | volume removido | leitura |
|---|---|---|
| `ThreadFit` = `Fine`/`Medium`/`Coarse` | 232,232 mm³ nos três | **não muda geometria** na 1.1.4 — é anotação de tolerância, não folga |
| `UseCustomThreadClearance=True`, `clr=0.10` | 238,580 mm³ | abre o filete |
| `clr=0.25` | 251,712 mm³ | ~meio caminho do furo liso |
| `clr=0.60` | 283,726 mm³ | ≈ furo liso Ø6 (rosca praticamente some) |

`CustomThreadClearance` é **a** folga. Ponto de partida para FDM: `clr = 0.30 mm` em PLA, `0.35–0.40` em PETG (furo impresso sai ~0,25 mm menor e feature externa ~1 `line_w` maior, `fdm.md` §2 — as duas folgas se somam); o número final é do **cupom** (`fdm.md` §8/§10), não da tabela.

## 3. Macho (parafuso) em script

`Part.makeThread(pitch, depth, height, radius)` — **posicional**, não aceita keyword (`TypeError: … takes no keyword arguments`):

```python
male = Part.makeThread(1.0, 0.613, 8.0, 3.0)          # M6x1.0, 8 mm de rosca
male = male.fuse(Part.makeCylinder(3.0 - 0.613, 8.0))  # haste = R − depth
```

Filete ISO 60°: `depth ≈ 0.613·P` (M6 → 0,613; M8x1.25 → 0,766). Volume e validade conferidos: M6 × 8 mm = 156,2 mm³, `isValid() = True`. Para cabeça estriada (knurl) use `AdditiveHelix` com `Mode="pitch-height-angle"` ou `Part::Helix` + sweep — o passo e a altura andam juntos (`Height = Turns·Pitch`).

## 4. Quando modelar (o que a spec decide)

| caso | o que fazer | fonte |
|---|---|---|
| `≥ M5` e o parafuso é impresso ou é o único ajuste | **rosca modelada nos dois lados** (`ModelThread` na fêmea, `makeThread` no macho) | `derivation.md:47`, `[FDM §1/§8]` |
| `< M5` | **não** modelar: furo piloto (macho `0.90·D`, autoatarraxante `0.96·D`) ou insert | `derivation.md:47,49` |
| insert de heat-set | furo = datasheet **+0,2** (`M3: 4,0→4,2`; `M5×9,5: 6,4→6,6`), profundidade `L+0,9` | `derivation.md:49-60` |
| parafuso metálico em peça impressa, uso repetido | insert, não rosca impressa (rosca impressa afrouxa em ~10 ciclos) | `[FDM §7]` |
| parafuso comprado passante | furo folgado `+0,30 mm` no Ø, sem rosca | `derivation.md:33` |

Eixo: rosca **em Z de impressão** (filete deitado é o pior caso possível — o fundo do filete vira ponte). Rosca horizontal só com a peça deitada de propósito e cupom.

## 5. A armadilha do G02 com par macho/fêmea

O parafuso **penetra na rosca por projeto**. Medido (macho M6 × 8 mm numa fêmea M6 modelada):

| macho | `common` com a fêmea |
|---|---|
| `makeThread(1.0, 0.613, 8.0, 3.0)` + haste | **12,68 mm³** |
| `makeThread(1.0, 0.45, 8.0, 3.0)` + haste | 10,32 mm³ |
| haste lisa Ø6 (sem filete) | **39,61 mm³** |
| haste lisa Ø5.9 | 33,40 mm³ |

Ou seja: **declarar `--pairs "corpo:parafuso"` produz FAIL garantido** (foi o `FAIL G02 … 8.130 mm3` que desligou o G02 pela sessão inteira). A forma correta é a interferência **intencional**:

```
fccheck.sh peca.FCStd --pairs "corpo:parafuso~30"      # tolera até 30 mm³, FAIL acima
```

`~N` diz "esse par se sobrepõe de propósito até N mm³". Calibre `N` com a folga escolhida: par modelado com `clr=0,30` fica na casa de 10–15 mm³ → `~20`; haste lisa dentro de rosca modelada ≈ 40 mm³ → `~50`; **acima do N declarado o FAIL é real** (rosca errada, parafuso de outro tamanho, folga zero). Par que a spec separa de verdade (tampa × corpo) continua `a:b` sem `~`.

## Fontes

- **verificado no binário 1.1.4** — enums, volumes, `common`, `Part.makeThread`, addon ThreadProfile instalado (todos os números desta página).
- https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/PartDesign_Hole.md — semântica de `Threaded` (diâmetro menor) e `Model Thread`.
- https://freecad.github.io/SourceDoc/dd/dd0/classPartDesign_1_1Hole.html — lista de propriedades de `PartDesign::Hole`.
- https://github.com/mwganson/ThreadProfile · https://wiki.freecad.org/ThreadProfile_Workbench — addon, não stock.
- https://github.com/FreeCAD/FreeCAD/pull/4274 — origem do `ModelThread` (rosca real para impressão).
- `[FDM §n]` — URLs em `fdm.md` `## Fontes` (§1/§2 furo e tolerância, §7 insert, §8 compensação).
