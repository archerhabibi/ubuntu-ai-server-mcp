#!/usr/bin/env bash
set -euo pipefail
if [[ $EUID -ne 0 ]]; then echo "Run as root: bash install.sh"; exit 1; fi
DOMAIN="mcp2.88promax.ir"
apt-get update
apt-get install -y python3-venv python3-pip curl ca-certificates gnupg debian-keyring debian-archive-keyring apt-transport-https openssl

id mcp >/dev/null 2>&1 || useradd --system --create-home --home-dir /opt/server-mcp --shell /usr/sbin/nologin mcp
install -d -o mcp -g mcp /opt/server-mcp/app
install -d -o mcp -g mcp /var/log/server-mcp
cp -a app/. /opt/server-mcp/app/
cp requirements.txt /opt/server-mcp/
python3 -m venv /opt/server-mcp/venv
/opt/server-mcp/venv/bin/pip install --upgrade pip
/opt/server-mcp/venv/bin/pip install -r /opt/server-mcp/requirements.txt
chown -R mcp:mcp /opt/server-mcp

if [[ ! -f /etc/server-mcp.env ]]; then
  TOKEN="$(openssl rand -hex 32)"
  cat >/etc/server-mcp.env <<EOF
MCP_BEARER_TOKEN=${TOKEN}
MCP_PUBLIC_HOST=${DOMAIN}
MCP_BIND_HOST=127.0.0.1
MCP_BIND_PORT=8000
MCP_ALLOWED_FILE_ROOTS=/etc/nginx,/etc/apache2,/var/log/nginx,/var/log/apache2,/opt/apps
MCP_ALLOWED_SERVICES=nginx,apache2,mysql,mariadb,postgresql,redis-server
EOF
  chmod 600 /etc/server-mcp.env
  echo "Generated token saved in /etc/server-mcp.env (do not paste it into public chats)."
fi

install -d -m 0755 /etc/apt/keyrings
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /etc/apt/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list
apt-get update
apt-get install -y caddy
install -m 0644 Caddyfile /etc/caddy/Caddyfile

install -m 0644 server-mcp.service /etc/systemd/system/server-mcp.service
systemctl daemon-reload
systemctl enable --now server-mcp
systemctl enable --now caddy
systemctl reload caddy

echo
echo "Installed. Check:"
echo "  systemctl status server-mcp --no-pager"
echo "  systemctl status caddy --no-pager"
echo "  curl -fsS https://${DOMAIN}/healthz"
echo "MCP endpoint: https://${DOMAIN}/mcp"
