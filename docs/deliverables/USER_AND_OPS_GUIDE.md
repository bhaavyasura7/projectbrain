# ProjectBrain: User, Deployment & Recovery Runbook

## 1. Local Development Startup
1. API & PostgreSQL stack (preserves `projectbrain_db` volume):
   ```bash
   docker compose up -d
   ```
   Wait for `/health/ready` (`{"status":"ready"}`) at `http://127.0.0.1:8000/health/ready`.
2. Next.js frontend (`http://localhost:3000`):
   ```bash
   cd apps/web && npm run dev
   ```
3. Standalone zero-backend demo: open [ProjectBrain.html](../../ProjectBrain.html) directly in a browser (`npm run offline` rebuilds it).

## 2. Production TLS Override (`compose.prod.yaml`)
- Uses `deploy/Caddyfile` with `caddy:2.8-alpine` (`HSTS`, `nosniff`, `DENY` frame policy, `/api/*` stripped cleanly to `api:8000`, `PB_LOCAL_KEY=""`, `PB_INSECURE_LOCAL_COOKIE=0`).
- Validate configuration before deployment:
  ```bash
  docker compose -f compose.yaml -f compose.prod.yaml config --quiet
  ```

## 3. Verification, Benchmarks & Evaluation
- **Full isolated test suite** (disposable `pgvector` tmpfs PostgreSQL, never modifies live containers or volumes):
  ```bash
  bash scripts/verify-docker.sh
  ```
- **Offline extraction, delegation & monitoring baselines (`B0`, `B1`, `B2`):**
  ```bash
  python eval/run_baselines.py --cases eval/dev/scenarios.json
  ```
- **Offline component ablations (`-validator`, `-optimizer`, `-verified-graph`):**
  ```bash
  python eval/run_ablations.py --cases eval/dev/scenarios.json
  ```
- **NFR-03 10-user PostgreSQL 17 load benchmark** (pass `PB_TEST_POSTGRES_URL` inside isolated Compose):
  ```bash
  python -m pytest -s tests/benchmark_postgres.py
  ```

## 4. Backup, Restore & Retention (`B23`, `T20`)
- **Verified database backup** (creates compressed `.dump` + `.sha256` under `.local-backups/` with `0600` permissions and checks `pg_restore --list`):
  ```bash
  bash scripts/backup-db.sh
  ```
- **Verified restore** (refuses overwriting default live `compose.yaml` DB unless `--confirm-live` is passed explicitly):
  ```bash
  bash scripts/restore-db.sh --file .local-backups/projectbrain-YYYYMMDDTHHMMSSZ.dump --confirm-live
  ```
- **Source retention cleanup** (dry-run by default; requires `--apply --confirm-prune` to invoke `memory.purge_source`):
  ```bash
  docker compose exec api python -m projectbrain.retention
  ```

## 5. P1 / P2 Capability Flags (All Default OFF except Core `.ics` & Digest)
Set environment flags explicitly on the API service before an `Owner` can toggle them under **Settings → Integrations**:
- P1: `PB_ENABLE_GITHUB=1` (+ `PB_GITHUB_WEBHOOK_SECRET`), `PB_ENABLE_PLANE=1` (+ `PB_PLANE_BASE_URL`, `PB_PLANE_API_KEY`), `PB_ENABLE_SPEECH=1`.
- P2: `PB_ENABLE_MEETILY=1`, `PB_ENABLE_KHOJ=1`, `PB_ENABLE_GCAL=1`, `PB_ENABLE_CAPTURE=1`, `PB_ENABLE_VSCODE=1`, `PB_ENABLE_PWA=1`, `PB_ENABLE_MCP=1`, `PB_ENABLE_BOT=1`.

## 6. Final Demonstration Checklist ([ACCEPTANCE.md](../specification/ACCEPTANCE.md))
1. Two projects, roles, skills, capacity; verify cross-project 404 isolation.
2. Create Requirement, ADR, Test case; draft tasks from scope plan; Lead approves.
3. Preview OR-Tools CP-SAT delegation with eligibility reasons; Lead approves, assignee accepts.
4. Paste/import consented standup; correct an ambiguity; verify exact quote citation.
5. Replay signed GitHub webhook/fixture with duplicate and failed CI; verify `Done` stays blocked until QA evidence passes.
6. Delay an upstream task; reject one replan alternative, approve another.
7. Edit task to make pending proposal stale; revoke a member and confirm no unauthorized write.
8. Present measured baseline/ablation & PostgreSQL benchmark outputs honestly alongside known human/paid-model open items.
