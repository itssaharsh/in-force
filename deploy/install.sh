# Run on the server from ~/app, after hydradb.sh: starts the question service behind TLS.
set -eu
[ -f ~/site.env ] || (umask 077; printf 'SITE_KEY=%s\nHYDRADB_TOKEN=%s\n' "$(openssl rand -hex 24)" "$(cat ~/hydra/secret/client-token)" > ~/site.env)
sudo cp deploy/in-force.service /etc/systemd/system/ && sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
sudo systemctl daemon-reload && sudo systemctl enable --now in-force && sudo systemctl restart in-force && sudo systemctl reload caddy
for i in $(seq 120); do curl -fsS http://127.0.0.1:8000/api/health 2>/dev/null && exit 0; sleep 1; done
echo "The service did not start"; exit 1
