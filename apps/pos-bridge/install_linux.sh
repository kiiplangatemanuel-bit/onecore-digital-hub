#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/onecore-pos-bridge"
CONFIG_DIR="$HOME/.config/onecore-pos-bridge"
mkdir -p "$DEST" "$CONFIG_DIR" "$HOME/.config/systemd/user"
cp "$ROOT/bridge.py" "$ROOT/requirements.txt" "$DEST/"
python3 -m venv "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install --upgrade pip
"$DEST/.venv/bin/python" -m pip install -r "$DEST/requirements.txt"
if [[ ! -f "$CONFIG_DIR/config.json" ]]; then
  cp "$ROOT/config.example.json" "$CONFIG_DIR/config.json"
  chmod 600 "$CONFIG_DIR/config.json"
  echo "Config created at $CONFIG_DIR/config.json."
  echo "Edit it with the approved device token and printer profiles, then run this installer again."
  exit 0
fi
cat > "$HOME/.config/systemd/user/onecore-pos-bridge.service" <<EOF
[Unit]
Description=OneCore POS local hardware bridge
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$DEST
ExecStart=$DEST/.venv/bin/python $DEST/bridge.py --config $CONFIG_DIR/config.json
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now onecore-pos-bridge.service
echo "Bridge installed. Check: systemctl --user status onecore-pos-bridge.service"
