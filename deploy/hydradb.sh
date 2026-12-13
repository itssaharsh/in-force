set -eu
mkdir -p ~/hydra/store ~/hydra/secret
sudo test -f ~/hydra/secret/auth-token || (umask 077; openssl rand -hex 32 > ~/hydra/secret/auth-token)
[ -f ~/hydra/secret/client-token ] || { cp ~/hydra/secret/auth-token ~/hydra/secret/client-token; chmod 600 ~/hydra/secret/client-token; }
sudo chown -R 10001:10001 ~/hydra/store ~/hydra/secret/auth-token; sudo chmod 600 ~/hydra/secret/auth-token
docker rm -f hydradb 2>/dev/null || true
docker run -d --name hydradb --restart unless-stopped \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v ~/hydra/store:/data -v ~/hydra/secret/auth-token:/run/secrets/auth-token:ro \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:0.5.0 >/dev/null
for i in $(seq 30); do curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1 && echo READY && break; sleep 1; done
