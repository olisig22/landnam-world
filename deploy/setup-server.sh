#!/bin/bash
# One-time setup of Landnám on dataservice. Safe to run again.
# Run it as user "ploi" (Ploi -> Scripts). It does NOT touch the crypto agent; it only reads two lines
# from its .env: the Anthropic key (so the first test world can run on Claude) and where the web folder is.
set -e
P="$HOME/projects/landnam"; mkdir -p "$P/data" "$HOME/.ssh"
[ -f "$HOME/.ssh/landnam" ] || ssh-keygen -q -t ed25519 -C "dataservice landnam" -f "$HOME/.ssh/landnam" -N ""
python3 -m venv "$P/venv" && "$P/venv/bin/pip" install -q tomli || echo "(no venv; using system python)"
if [ ! -f "$P/data/.env" ]; then
  CA="$HOME/projects/crypto-agent/data/.env"
  KEY=$(grep -m1 '^ANTHROPIC_API_KEY=' "$CA" 2>/dev/null | cut -d= -f2-)
  WEB=$(grep -m1 '^CRYPTO_AGENT_WEB=' "$CA" 2>/dev/null | cut -d= -f2-)
  { echo "ANTHROPIC_API_KEY=$KEY"; echo "LANDNAM_EXPORT_DIR=$(dirname "${WEB:-$HOME/dataservice.is/public/x}")/landnam"; } > "$P/data/.env"
  chmod 600 "$P/data/.env"
fi
cat > "$P/tick.sh" <<'EOS'
#!/bin/bash
P="$HOME/projects/landnam"; mkdir -p "$P/data"
exec 9>"$P/data/.lock"; flock -n 9 || exit 0
export GIT_SSH_COMMAND="ssh -i $HOME/.ssh/landnam -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
[ -d "$P/repo/.git" ] || git clone -q git@github.com:olisig22/landnam.git "$P/repo" >>"$P/data/landnam.log" 2>&1 || exit 0
exec bash "$P/repo/deploy/supervisor.sh"
EOS
chmod +x "$P/tick.sh"
# "|| true": with an empty crontab grep finds nothing and would otherwise end this group before the echo
( crontab -l 2>/dev/null | grep -v 'projects/landnam/tick.sh' || true; echo "* * * * * $P/tick.sh" ) | crontab -
bash "$P/tick.sh" || true
echo; echo "Web folder: $(grep LANDNAM_EXPORT_DIR "$P/data/.env" | cut -d= -f2-)"
echo "Anthropic key found: $([ -n "$(grep -m1 '^ANTHROPIC_API_KEY=.' "$P/data/.env")" ] && echo yes || echo NO)"
echo; echo "LAST STEP - add this line as a deploy key on github.com/olisig22/landnam (Settings -> Deploy keys):"
cat "$HOME/.ssh/landnam.pub"
