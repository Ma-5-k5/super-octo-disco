#!/usr/bin/env bash
# BIRD GAME 3 — установщик для Linux и macOS.
#   bash installer/install.sh            — с вопросами
#   bash installer/install.sh --yes      — всё по умолчанию
# Переменные для тихой установки: BG3_DIR, BG3_QUALITY (low/medium/high),
# BG3_WINDOW (windowed/borderless/fullscreen), BG3_AUDIO (1/0), BG3_SHORTCUT (1/0), BG3_LAUNCH (1/0).
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GAME="BIRD GAME 3"
VER="3.10"
YES=0
[[ "${1:-}" == "--yes" || "${1:-}" == "-y" ]] && YES=1

if [[ "$(uname -s)" == "Darwin" ]]; then
  OS=mac; DEF_DIR="$HOME/Applications/BirdGame3"
else
  OS=linux; DEF_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/bird-game-3"
fi

c_cyan=$'\e[36m'; c_green=$'\e[32m'; c_red=$'\e[31m'; c_dim=$'\e[2m'; c_off=$'\e[0m'
say()  { printf '%s\n' "$*"; }
step() { printf '\n%s== %s ==%s\n' "$c_cyan" "$*" "$c_off"; }
ok()   { printf '%s  ✓ %s%s\n' "$c_green" "$*" "$c_off"; }
die()  { printf '%s  ✗ %s%s\n' "$c_red" "$*" "$c_off" >&2; exit 1; }

ask() {   # ask "вопрос" "по умолчанию" → ответ
  local q="$1" def="$2" ans
  if [[ $YES == 1 ]]; then printf '%s' "$def"; return; fi
  read -r -p "$q [$def]: " ans </dev/tty || true
  printf '%s' "${ans:-$def}"
}
yesno() {  # yesno "вопрос" 1|0
  local def="$2" a
  a="$(ask "$1 (д/н)" "$([[ $def == 1 ]] && echo д || echo н)")"
  [[ "$a" =~ ^[дДyY1] ]] && echo 1 || echo 0
}

printf '%s%s%s v%s — установка (%s)\n' "$c_cyan" "$GAME" "$c_off" "$VER" "$OS"

# ── вопросы ────────────────────────────────────────────────────────────────
DIR="${BG3_DIR:-$(ask "Папка установки" "$DEF_DIR")}"
DIR="${DIR/#\~/$HOME}"
case "$DIR" in /*) ;; *) DIR="$PWD/$DIR" ;; esac
[[ "$DIR" == "$SRC"* ]] && die "Выберите папку вне распакованного архива"

if [[ -z "${BG3_QUALITY:-}" ]]; then
  q="$(ask "Графика: 1 — низкие, 2 — средние, 3 — высокие" "2")"
  case "$q" in 1) QUALITY=low ;; 3) QUALITY=high ;; *) QUALITY=medium ;; esac
else QUALITY="$BG3_QUALITY"; fi
if [[ -z "${BG3_WINDOW:-}" ]]; then
  w="$(ask "Окно: 1 — оконный, 2 — без рамки, 3 — полный экран" "2")"
  case "$w" in 1) WINDOW=windowed ;; 3) WINDOW=fullscreen ;; *) WINDOW=borderless ;; esac
else WINDOW="$BG3_WINDOW"; fi
AUDIO="${BG3_AUDIO:-$(yesno "Подготовить музыку и звуки сейчас?" 1)}"
SHORTCUT="${BG3_SHORTCUT:-$(yesno "Добавить в меню приложений / ярлык?" 1)}"
LAUNCH="${BG3_LAUNCH:-$(yesno "Запустить игру после установки?" 1)}"

# ── 1. Python ──────────────────────────────────────────────────────────────
step "1/5 Python"
PY=""
for cand in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    v="$("$cand" -c 'import sys;print("%d.%d"%sys.version_info[:2])' 2>/dev/null || true)"
    case "$v" in 3.10|3.11|3.12|3.13) PY="$(command -v "$cand")"; break ;; esac
  fi
done
if [[ -z "$PY" ]]; then
  say "  Подходящий Python 3.10–3.13 не найден."
  cmd=""
  if [[ $OS == mac ]]; then
    command -v brew >/dev/null && cmd="brew install python@3.12"
  elif command -v apt-get >/dev/null; then cmd="sudo apt-get install -y python3 python3-venv python3-pip"
  elif command -v dnf >/dev/null; then cmd="sudo dnf install -y python3 python3-pip"
  elif command -v pacman >/dev/null; then cmd="sudo pacman -S --needed python python-pip"
  elif command -v zypper >/dev/null; then cmd="sudo zypper install -y python3 python3-pip"
  fi
  [[ -z "$cmd" ]] && die "Установите Python 3.12 с python.org и запустите установщик снова."
  [[ "$(yesno "Выполнить: $cmd ?" 1)" == 1 ]] || die "Без Python установка невозможна."
  eval "$cmd"
  PY="$(command -v python3.12 || command -v python3)"
fi
ok "Python $("$PY" -c 'import sys;print(sys.version.split()[0])') — $PY"

# ── 2. окружение и библиотеки ──────────────────────────────────────────────
step "2/5 Окружение и библиотеки"
mkdir -p "$DIR/game"
LOG="$DIR/install.log"
: > "$LOG"
if [[ ! -x "$DIR/venv/bin/python" ]]; then
  if ! "$PY" -m venv "$DIR/venv" >>"$LOG" 2>&1; then
    if [[ $OS == linux ]] && command -v apt-get >/dev/null; then
      v="$("$PY" -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
      say "  Нужен пакет python$v-venv."
      [[ "$(yesno "Выполнить: sudo apt-get install -y python$v-venv ?" 1)" == 1 ]] || die "Без venv установка невозможна."
      sudo apt-get install -y "python$v-venv"
      "$PY" -m venv "$DIR/venv" >>"$LOG" 2>&1 || die "Не удалось создать окружение (см. $LOG)"
    else
      die "Не удалось создать окружение (см. $LOG)"
    fi
  fi
fi
VPY="$DIR/venv/bin/python"
"$VPY" -m pip install --upgrade pip --progress-bar off --disable-pip-version-check >>"$LOG" 2>&1 || true
say "  Ursina, Panda3D, NumPy, Pillow… (несколько минут)"
if ! "$VPY" -m pip install --progress-bar off --disable-pip-version-check -r "$SRC/requirements.txt" 2>&1 | tee -a "$LOG" | grep -E "^(Successfully|ERROR)" ; then
  :
fi
"$VPY" -c "import ursina, numpy, PIL" 2>>"$LOG" || die "Библиотеки не установились (см. $LOG)"
ok "библиотеки установлены"

# ── 3. файлы игры ──────────────────────────────────────────────────────────
step "3/5 Файлы игры → $DIR/game"
for f in main.py data.py save.py audio.py models.py world.py entities.py abilities.py ai.py battle.py ui.py \
         display.py requirements.txt; do
  cp -f "$SRC/$f" "$DIR/game/$f"
done
mkdir -p "$DIR/game/installer"
cp -f "$SRC/installer/postinstall.py" "$DIR/game/installer/"
[[ -f "$DIR/game/save.json" ]] && ok "сохранение найдено — оставлено как есть"
ok "файлы скопированы"

# ── 4. проверка, настройки, иконка, звук ───────────────────────────────────
step "4/5 Проверка и настройки первого запуска"
args=(--check --icon --quality "$QUALITY" --window "$WINDOW")
[[ "$AUDIO" == 1 ]] && args+=(--audio)
PYTHONIOENCODING=utf-8 "$VPY" "$DIR/game/installer/postinstall.py" "${args[@]}" 2>>"$LOG" | grep -v "^ALSA\|^AL lib\|:audio\|:device" || true

# ── 5. запуск и ярлыки ─────────────────────────────────────────────────────
step "5/5 Запуск и ярлыки"
cat > "$DIR/bird-game-3" <<SH
#!/usr/bin/env bash
cd "$DIR/game" && exec "$DIR/venv/bin/python" "$DIR/game/main.py" "\$@"
SH
chmod +x "$DIR/bird-game-3"
cat > "$DIR/uninstall.sh" <<SH
#!/usr/bin/env bash
# Удаление $GAME
read -r -p "Удалить $GAME из $DIR? Копия save.json будет сохранена в ~/bird-game-3-save.json (д/н) " a
[[ "\$a" =~ ^[дДyY] ]] || exit 0
[[ -f "$DIR/game/save.json" ]] && cp -f "$DIR/game/save.json" "\$HOME/bird-game-3-save.json"
rm -f "$HOME/.local/share/applications/bird-game-3.desktop" "$HOME/.local/bin/bird-game-3"
rm -rf "$HOME/Applications/BIRD GAME 3.command"
rm -rf "$DIR"
echo "Готово."
SH
chmod +x "$DIR/uninstall.sh"
ok "запуск: $DIR/bird-game-3"
if [[ "$SHORTCUT" == 1 ]]; then
  if [[ $OS == linux ]]; then
    mkdir -p "$HOME/.local/share/applications" "$HOME/.local/bin"
    ln -sf "$DIR/bird-game-3" "$HOME/.local/bin/bird-game-3"
    cat > "$HOME/.local/share/applications/bird-game-3.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=$GAME
Comment=Пернатые войны Магистральска
Exec="$DIR/bird-game-3"
Path=$DIR/game
Icon=$DIR/game/icon.png
Terminal=false
Categories=Game;ActionGame;
DESK
    command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
    ok "ярлык в меню приложений и команда bird-game-3"
  else
    mkdir -p "$HOME/Applications"
    printf '#!/bin/bash\nexec "%s"\n' "$DIR/bird-game-3" > "$HOME/Applications/BIRD GAME 3.command"
    chmod +x "$HOME/Applications/BIRD GAME 3.command"
    ok "ярлык: ~/Applications/BIRD GAME 3.command"
  fi
fi
printf '\n%sГотово!%s %s установлена в %s\n' "$c_green" "$c_off" "$GAME" "$DIR"
say "${c_dim}Удаление: $DIR/uninstall.sh${c_off}"
if [[ "$LAUNCH" == 1 ]]; then
  ( "$DIR/bird-game-3" >/dev/null 2>&1 & )
fi
