#!/bin/sh
# Lint + geometria (+ export 3MF) em UM comando, com deteccao de corrida:
#
#   fccheck.sh <arquivo.FCStd> [--pairs a:b[~N],...] [--baseline F] [--update-baseline] [--json] [--export]
#
# Roda o fclint.py com --geom e repassa as opcoes; com --export roda tambem o
# export_3mf.py --per-body. Antes e depois de tudo compara o `stat` do .FCStd:
# se o mtime/tamanho/inode mudou no meio, o save (MCP/GUI) correu junto com a
# leitura e o resultado e de outra versao do modelo — avisa e sai 3. Tambem
# avisa quando existe FreeCAD GUI aberto que comecou DEPOIS do ultimo save
# (o documento em memoria e mais novo que o arquivo em disco).
#
# Exit: 0 sem FAIL, 1 FAIL no lint/export, 2 erro de uso, 3 corrida detectada.
# --pairs so para pecas que a spec separa; `a:b~8` tolera ate 8 mm3 de
# interferencia INTENCIONAL (parafuso na rosca) e acima disso vira FAIL.
set -u

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PY=${FCCHECK_PY:-python3}
# seam de teste: substitui o comando do lint (word-split) — ver test_fccheck.py
LINT=${FCCHECK_LINT:-$PY $HERE/fclint.py}
EXPORT=${FCCHECK_EXPORT:-sh $HERE/fc.sh $HERE/export_3mf.py}

usage() {
	printf '%s\n' \
		"uso: fccheck.sh <arquivo.FCStd> [--pairs a:b[~N],...] [--baseline F] [--update-baseline] [--json] [--export]" \
		'  --pairs a:b     par que o G02 verifica (pecas separadas na spec); a:b~N tolera N mm3' \
		'  --baseline F    ratchet: so regressao nova bloqueia' \
		'  --export        roda tambem o export_3mf.py --per-body' \
		'  exit: 0 ok, 1 FAIL, 2 uso, 3 o .FCStd mudou durante a execucao (refaca)' >&2
}

stamp() {
	# mtime+tamanho+inode: pega save concorrente mesmo com a mesma data por segundo
	stat -c '%Y:%s:%i' -- "$1" 2>/dev/null || stat -f '%m:%z:%i' -- "$1" 2>/dev/null || echo 0
}

newest_gui() {
	# "<pid> <epoch de inicio>" do FreeCAD GUI aberto (FreeCADCmd nao conta);
	# casa pelo comm (nome do executavel), nao pela linha de comando inteira:
	# qualquer shell que cite o caminho da skill em freecad-part casaria a toa
	for d in /proc/[0-9]*; do
		comm=$(cat "$d/comm" 2>/dev/null) || continue
		case $comm in
			FreeCAD | freecad) ;;
			*) continue ;;
		esac
		cmd=$(tr '\0' ' ' <"$d/cmdline" 2>/dev/null) || continue
		case $cmd in *FreeCADCmd* | *freecadcmd*) continue ;; esac
		printf '%s %s\n' "${d#/proc/}" "$(stat -c %Y "$d" 2>/dev/null || echo 0)"
	done
}

file=
lint_args=
export=0
while [ $# -gt 0 ]; do
	case $1 in
		--export) export=1; shift ;;
		-h | --help) usage; exit 0 ;;
		--pairs | --baseline)
			[ $# -ge 2 ] || { usage; exit 2; }
			lint_args="$lint_args $1 $2"
			shift 2
			;;
		--update-baseline | --json) lint_args="$lint_args $1"; shift ;;
		-*) usage; exit 2 ;;
		*) [ -z "$file" ] || { usage; exit 2; }; file=$1; shift ;;
	esac
done
[ -n "$file" ] || { usage; exit 2; }
[ -f "$file" ] || { echo "[fccheck] arquivo nao encontrado: $file" >&2; exit 2; }

before=$(stamp "$file")
# shellcheck disable=SC2086 # lint_args e uma lista de opcoes, nao um argumento
$LINT "$file" --geom $lint_args
rc=$?

if [ "$export" = 1 ]; then
	# shellcheck disable=SC2086
	$EXPORT "$file" --per-body
	erc=$?
	[ "$erc" -gt "$rc" ] && rc=$erc
fi

after=$(stamp "$file")
race=0
if [ "$before" != "$after" ]; then
	race=1
	printf '[fccheck] AVISO: %s mudou durante a execucao (%s -> %s): o save correu junto, refaca o check\n' \
		"$file" "$before" "$after" >&2
fi

mtime=$(stat -c %Y "$file" 2>/dev/null || echo 0)
newest_gui | while read -r pid started; do
	case $started in '' | *[!0-9]*) continue ;; esac
	[ "$started" -gt "$mtime" ] || continue
	printf '[fccheck] AVISO: FreeCAD GUI aberto (pid %s) iniciado DEPOIS do ultimo save: o documento em memoria pode ser mais novo que o arquivo — salve e rode de novo\n' "$pid" >&2
done

if [ "$race" = 1 ]; then
	exit 3
fi
[ "$rc" -ge 2 ] && exit 2
printf '[fccheck] %s: %s%s\n' "$file" "$([ "$rc" = 0 ] && echo ok || echo FAIL)" "$([ "$export" = 1 ] && echo ', export 3MF feito' || echo '')"
exit "$rc"
