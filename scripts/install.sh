#!/usr/bin/env bash
# Instala o PhoneDeck no macOS ou Linux: dependências + início automático no login.
#   ./scripts/install.sh              instala (ou atualiza) e abre a configuração
#   ./scripts/install.sh --uninstall  remove o início automático
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
OS="$(uname -s)"
LABEL="com.local.phonedeck"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT="$UNIT_DIR/phonedeck.service"

say() { printf '\n  %s\n' "$*"; }

if [[ "${1:-}" == "--uninstall" ]]; then
  # devolve a status line original das contas Claude com limites ativados
  [[ -x "$DIR/.venv/bin/python" ]] && "$DIR/.venv/bin/python" -m phonedeck.statusline --disable-all || true
  if [[ "$OS" == "Darwin" ]]; then
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
  else
    systemctl --user disable --now phonedeck.service 2>/dev/null || true
    rm -f "$UNIT" "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/phonedeck.desktop"
    systemctl --user daemon-reload 2>/dev/null || true
    pkill -f "python -m phonedeck" 2>/dev/null || true
  fi
  say "PhoneDeck removido do início automático. Suas configurações continuam em ~/.config/phonedeck."
  exit 0
fi

# 1) uv (gerenciador de Python da Astral): baixa o Python certo e as dependências.
if ! command -v uv >/dev/null 2>&1; then
  export PATH="$HOME/.local/bin:$PATH"
fi
if ! command -v uv >/dev/null 2>&1; then
  say "O PhoneDeck usa o uv (https://docs.astral.sh/uv) para instalar o Python e as dependências."
  if [[ -t 0 ]]; then
    read -r -p "  Instalar o uv agora? [S/n] " ans
    [[ "${ans:-S}" =~ ^[SsYy]$ ]] || { say "Instalação cancelada."; exit 1; }
  fi
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

say "Instalando dependências…"
(cd "$DIR" && uv sync --quiet)
PY="$DIR/.venv/bin/python"
PORT="$("$PY" -c 'from phonedeck.config import load_config; print(load_config()["port"])')"

# 2) Início automático
if [[ "$OS" == "Darwin" ]]; then
  mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
  cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$PY</string><string>-m</string><string>phonedeck</string></array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/phonedeck.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/phonedeck.log</string>
</dict>
</plist>
PL
  chmod 644 "$PLIST"  # o launchd recusa plists graváveis por outros usuários
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null && sleep 1 || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  LOG="$HOME/Library/Logs/phonedeck.log"
elif command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$UNIT_DIR"
  cat > "$UNIT" <<UN
[Unit]
Description=PhoneDeck (painel no celular)
After=network-online.target

[Service]
ExecStart=$PY -m phonedeck
WorkingDirectory=$DIR
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
UN
  chmod 644 "$UNIT"
  systemctl --user daemon-reload
  systemctl --user enable phonedeck.service >/dev/null
  systemctl --user restart phonedeck.service
  LOG="journalctl --user -u phonedeck -f"
else
  # Sem systemd de usuário (ex.: algumas distros/WSL): autostart da sessão gráfica + inicia agora.
  AUTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
  mkdir -p "$AUTO"
  printf '[Desktop Entry]\nType=Application\nName=PhoneDeck\nExec=%s -m phonedeck\nX-GNOME-Autostart-enabled=true\nNoDisplay=true\n' "$PY" > "$AUTO/phonedeck.desktop"
  pkill -f "python -m phonedeck" 2>/dev/null || true
  nohup "$PY" -m phonedeck >"$HOME/.config/phonedeck/phonedeck.log" 2>&1 &
  LOG="$HOME/.config/phonedeck/phonedeck.log"
fi

# 3) Espera subir e abre a configuração
URL="http://127.0.0.1:$PORT/setup"
for _ in $(seq 1 30); do
  curl -fs -o /dev/null "$URL" && break
  sleep 1
done

if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  say "Firewall (ufw) ativo: libere a porta para o celular com:  sudo ufw allow $PORT/tcp"
fi

say "PhoneDeck instalado e rodando."
say "Configuração e pareamento: $URL"
say "Logs: $LOG"
if [[ "$OS" == "Darwin" ]]; then open "$URL"; elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true; fi
