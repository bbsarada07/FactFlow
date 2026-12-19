# FactFlow on the Oracle server

FactFlow runs next to AUREN on the same Oracle VM (Ubuntu, ARM). AUREN's Caddy serves HTTPS and forwards the
FactFlow address to the `web` container. Nothing else is published on the host.

| Container | What it is |
|---|---|
| `factflow-web-1` | The website (Next.js, port 3000 inside Docker). Forwards `/api` to the API |
| `factflow-api-1` | The API (FastAPI, port 8000 inside Docker only) |
| `factflow-db-1` | PostgreSQL 16, data in the `factflow_pgdata` volume |

## Files on the server

- Code: `~/factflow` (this repository, unpacked)
- Settings: `~/factflow/.env` (mode 600; never commit it). Holds the API keys, fresh secrets,
  `FACTFLOW_DOMAIN` and `POSTGRES_PASSWORD`.

## Deploy or update

From the repository on your computer:

```bash
git ls-files --cached --others --exclude-standard -z | tar --null -T - -czf /tmp/factflow-src.tgz
scp -i ~/.ssh/auren-oracle.key /tmp/factflow-src.tgz ubuntu@140.245.208.113:~/factflow-src.tgz
ssh -i ~/.ssh/auren-oracle.key ubuntu@140.245.208.113 \
  'cd ~/factflow && tar -xzf ~/factflow-src.tgz && rm ~/factflow-src.tgz && \
   sudo docker compose --env-file .env -f deploy/oracle/docker-compose.yml up -d --build'
```

## HTTPS

Live at **https://factflow.140-245-208-113.sslip.io** (sslip.io: a free name that points at the server's IP, no DNS
record needed). `Caddyfile.snippet` is the block AUREN's Caddy serves.

**Gotcha (found 2026-12-19):** AUREN's Caddy container mounts `~/auren/Caddyfile` as a single file. AUREN deploys
replace that file, so the running container keeps reading an OLDER copy, and `caddy reload` on the new file changes
nothing. FactFlow was added by loading *the container's live copy + the FactFlow block* through the admin API:

```bash
cd ~/auren && sudo docker exec auren-caddy-1 cat /etc/caddy/Caddyfile > /tmp/cf && cat ~/factflow/deploy/oracle/Caddyfile.snippet >> /tmp/cf
sudo docker cp /tmp/cf auren-caddy-1:/tmp/Caddyfile.factflow
sudo docker exec auren-caddy-1 caddy validate --config /tmp/Caddyfile.factflow --adapter caddyfile
sudo docker exec auren-caddy-1 caddy reload --config /tmp/Caddyfile.factflow --adapter caddyfile
```

`~/auren/Caddyfile` on disk also has the FactFlow block, so a restart of the Caddy container keeps FactFlow. A restart
also switches on the Cloudflare / X-Real-IP lines written there on 2026-10-29 that are not live yet: test AUREN after.

## Useful commands

```bash
cd ~/factflow
sudo docker compose -f deploy/oracle/docker-compose.yml ps
sudo docker compose -f deploy/oracle/docker-compose.yml logs api --tail 50
sudo docker compose -f deploy/oracle/docker-compose.yml restart api      # after editing .env
```

Database backup: `sudo docker compose -f deploy/oracle/docker-compose.yml exec -T db pg_dump -U factflow factflow | gzip > ~/backups/factflow-$(date +%F).sql.gz`

## Not switched on

- **WhatsApp:** off on this server (`WHATSAPP_INBOUND=webhook` with no `PUBLIC_BASE_URL`). Turning it on while another
  copy (Render) polls the same Twilio number would answer every message twice.
- **Redis / Celery:** not used; checks run inside the API.
