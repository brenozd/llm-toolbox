#!/bin/sh
# Localiza o FreeCADCmd (modo headless do FreeCAD) e repassa os argumentos.
# Nunca instala nada. Cascata: $FREECADCMD -> PATH -> AppImage -> flatpak -> snap.
# Uso: fc.sh [--version] <script.py> [argumentos...]  (os argumentos chegam em
# sys.argv do script) ou fc.sh <argumentos do FreeCADCmd...>
# Passe caminhos dentro de $HOME: no flatpak o sandbox nao ve o /tmp do host.
set -u

METHOD=
BIN=
HUMAN=

usage() {
	printf '%s\n' \
		"[fc.sh] FreeCADCmd nao encontrado. Ordem de busca: ${FREECADCMD:-nenhum}; PATH" \
		'  (FreeCADCmd, freecadcmd, FreeCAD-cmd); AppImage em ~/Applications,' \
		'  ~/.local/bin, ~/Downloads, ~/AppImages; flatpak org.freecad.FreeCAD' \
		'  (--command=FreeCADCmd); snap freecad.cmd.' \
		'Instale uma destas e rode de novo:' \
		'  flatpak install flathub org.freecad.FreeCAD' \
		'  snap install freecad' \
		'  export FREECADCMD=/caminho/FreeCADCmd   # binario ja instalado' \
		'Nada foi instalado automaticamente.' >&2
}

fc_run() {
	case "$METHOD" in
		# shortcut: o AppRun dos AppImage oficiais trata "cmd" como FreeCADCmd;
		# se o seu nao tratar, extraia o AppImage e use FREECADCMD
		appimage) exec "$BIN" cmd "$@" ;;
		flatpak) exec flatpak run --command=FreeCADCmd org.freecad.FreeCAD "$@" ;;
		snap) exec snap run freecad.cmd "$@" ;;
		*) exec "$BIN" "$@" ;;
	esac
}

detect() {
	if [ -n "${FREECADCMD:-}" ]; then
		[ -x "$FREECADCMD" ] || {
			echo "[fc.sh] FREECADCMD='$FREECADCMD' nao e um executavel." >&2
			exit 2
		}
		METHOD=env BIN=$FREECADCMD HUMAN="FREECADCMD=$FREECADCMD"
		return 0
	fi
	for n in FreeCADCmd freecadcmd FreeCAD-cmd; do
		if p=$(command -v "$n" 2>/dev/null); then
			METHOD=path BIN=$p HUMAN="PATH ($n)"
			return 0
		fi
	done
	for d in "$HOME/Applications" "$HOME/.local/bin" "$HOME/Downloads" "$HOME/AppImages"; do
		for f in "$d"/FreeCAD*.AppImage "$d"/freecad*.AppImage; do
			if [ -x "$f" ]; then
				METHOD=appimage BIN=$f HUMAN="AppImage $f"
				return 0
			fi
		done
	done
	if command -v flatpak >/dev/null 2>&1 && flatpak info org.freecad.FreeCAD >/dev/null 2>&1; then
		METHOD=flatpak HUMAN="flatpak org.freecad.FreeCAD --command=FreeCADCmd"
		return 0
	fi
	if command -v snap >/dev/null 2>&1 && snap list freecad >/dev/null 2>&1; then
		METHOD=snap HUMAN="snap freecad.cmd"
		return 0
	fi
	usage
	exit 2
}

show_version() {
	out=$(fc_run --version 2>&1) || {
		echo "[fc.sh] FreeCADCmd achado ($HUMAN) mas falhou em --version: $out" >&2
		exit 2
	}
	ver=$(printf '%s\n' "$out" | grep -o '[0-9][0-9]*\.[0-9][0-9]*\(\.[0-9][0-9]*\)\?' | head -1)
	[ -n "$ver" ] || {
		echo "[fc.sh] nao consegui ler a versao em: $out" >&2
		exit 2
	}
	echo "fc.sh: metodo=$METHOD ($HUMAN) versao=$ver"
	if awk -v v="$ver" 'BEGIN{split(v, a, "."); exit !(a[1] + 0 < 1)}'; then
		echo "[fc.sh] AVISO: FreeCAD $ver < 1.0 — a skill assume >= 1.0 (TNP e PartDesign)." >&2
	fi
}

case "${1:-}" in
	--version) detect; show_version; exit 0 ;;
	-h | --help) usage; exit 0 ;;
	'') usage; exit 2 ;;
esac

detect
# FreeCADCmd trata argumento solto como arquivo a abrir e o `--pass` entrega UM
# argumento ao script (2+ opcoes depois dele, como `--out ... --pairs ...`, fazem
# o parser do FreeCAD abortar com "unrecognised option"). Por isso vai um
# --pass por argumento: fc.sh <script.py> args...  (os scripts descartam --pass).
if [ "$#" -gt 1 ]; then
	case "$1" in
		*.py)
			script=$1
			shift
			n=$#
			i=0
			while [ "$i" -lt "$n" ]; do
				arg=$1
				shift
				set -- "$@" --pass "$arg"
				i=$((i + 1))
			done
			set -- "$script" "$@"
			;;
	esac
fi
fc_run "$@"
