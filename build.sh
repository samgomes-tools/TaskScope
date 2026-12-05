#!/usr/bin/env bash
# Gera dist/TaskScope-<versão>-x86_64.AppImage
#
# Usa um ambiente virtual próprio (build/venv): não instala nada no Python do sistema
# (no Arch o pip do sistema é bloqueado — erro "externally-managed-environment").
# Requisitos: python3 (com o módulo venv, já incluso no Arch), curl (só se faltar o appimagetool).
set -euo pipefail
cd "$(dirname "$0")"

erro() { echo -e "\n\033[1;31mERRO:\033[0m $*" >&2; exit 1; }
passo() { echo -e "\n\033[1;36m==>\033[0m $*"; }

PYTHON="${PYTHON:-python3}"          # permite escolher outra versão: PYTHON=python3.13 ./build.sh
command -v "$PYTHON" >/dev/null || erro "$PYTHON não encontrado. No Arch: sudo pacman -S python"
VERSION=$("$PYTHON" -c "import re;print(re.search(r'\"(.+?)\"', open('taskscope/__init__.py').read()).group(1))")
BUILD=build
VENV="$BUILD/venv"

# ---------------------------------------------------------------- ambiente virtual
if [ ! -x "$VENV/bin/python" ]; then
  passo "Criando ambiente virtual em $VENV"
  mkdir -p "$BUILD"
  "$PYTHON" -m venv "$VENV" || erro "não foi possível criar o ambiente virtual (módulo venv)."
fi
PY="$VENV/bin/python"
passo "Instalando dependências no ambiente virtual (PySide6, psutil, PyInstaller)"
"$PY" -m pip install --quiet --upgrade pip || erro "falha ao atualizar o pip (verifique a internet)."
"$PY" -m pip install --quiet --upgrade PySide6-Essentials psutil pyinstaller \
  || erro "falha ao instalar as dependências. Se o seu Python for muito novo para o PySide6,
       instale um Python compatível (ex.: sudo pacman -S python313 ou pyenv) e rode:
       PYTHON=python3.13 ./build.sh"

# ---------------------------------------------------------------- PyInstaller
passo "Empacotando com PyInstaller"
rm -rf "$BUILD/dist" "$BUILD/work" "$BUILD/TaskScope.AppDir"
"$PY" -m PyInstaller --noconfirm --clean --windowed --name taskscope \
  --distpath "$BUILD/dist" --workpath "$BUILD/work" --specpath "$BUILD" \
  --exclude-module tkinter --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml \
  --exclude-module PySide6.QtQuick --exclude-module PySide6.QtOpenGL --exclude-module PySide6.QtPdf \
  --log-level WARN main.py || erro "o PyInstaller falhou (veja as mensagens acima)."

# ---------------------------------------------------------------- AppDir
passo "Montando o AppDir"
APPDIR="$BUILD/TaskScope.AppDir"
mkdir -p "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$BUILD/dist/taskscope" "$APPDIR/usr/lib-taskscope"
cp packaging/taskscope.desktop "$APPDIR/taskscope.desktop"
cp packaging/taskscope.desktop "$APPDIR/usr/share/applications/"
QT_QPA_PLATFORM=offscreen "$PY" - "$APPDIR" <<'PY'
import sys
from PySide6.QtWidgets import QApplication
app = QApplication([])
from taskscope.ui.icons import app_icon
pm = app_icon().pixmap(256, 256)
d = sys.argv[1]
pm.save(f"{d}/taskscope.png")
pm.save(f"{d}/usr/share/icons/hicolor/256x256/apps/taskscope.png")
PY
[ -f "$APPDIR/taskscope.png" ] || erro "não foi possível gerar o ícone do app."
ln -sf taskscope.png "$APPDIR/.DirIcon"
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib-taskscope/taskscope" "$@"
RUN
chmod +x "$APPDIR/AppRun"

# ---------------------------------------------------------------- appimagetool
TOOL=$(command -v appimagetool || true)
if [ -z "$TOOL" ]; then
  if [ -x tools/appimagetool ]; then
    TOOL=tools/appimagetool
  else
    passo "Baixando o appimagetool"
    command -v curl >/dev/null || erro "curl não encontrado. No Arch: sudo pacman -S curl"
    mkdir -p tools
    curl -fL --progress-bar -o tools/appimagetool \
      https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage \
      || erro "falha ao baixar o appimagetool."
    chmod +x tools/appimagetool
    TOOL=tools/appimagetool
  fi
fi

passo "Gerando o AppImage"
mkdir -p dist
OUT="dist/TaskScope-${VERSION}-x86_64.AppImage"
# APPIMAGE_EXTRACT_AND_RUN=1: roda o appimagetool sem precisar de FUSE
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$OUT" \
  || erro "o appimagetool falhou (veja as mensagens acima)."
echo -e "\n\033[1;32mPronto:\033[0m $OUT"
