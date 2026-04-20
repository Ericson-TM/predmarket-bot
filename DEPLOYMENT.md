# Deployment

## Coolify (Production)

1. **GitHub Repo:** `github.com/Ericson-TM/predmarket-bot` (main branch, public).

2. **Coolify Application:**
   - New Application → Git Source → select `predmarket-bot` repo
   - Build Pack: Dockerfile
   - Port: none (no HTTP)

3. **Environment Variables** (via Coolify UI):
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   KALSHI_API_KEY=...
   CLAUDE_MODEL=claude-sonnet-4-6
   CLAUDE_DAILY_USD_CAP=2.00
   CLAUDE_MONTHLY_USD_CAP=50.00
   DB_PATH=/data/predmarket.db
   LOG_LEVEL=INFO
   ```

4. **Persistent Volume:**
   - Source: `predmarket_data`
   - Target: `/data`
   - Mode: rw

5. **Deploy** → monitor logs for `bot_starting` + `scheduler_started`.

## Backups

Coolify cronjob (daily 05:00 UTC):
```bash
docker exec predmarket-bot \
  sqlite3 /data/predmarket.db \
  ".backup /data/backup-$(date +%Y%m%d).db"
```

Retain 7 days, rotate manually or via second cronjob.

## Secrets Rotation

- **Anthropic API key:** regenerate in Anthropic console → update Coolify env → redeploy
- **Kalshi API key:** read-only permission; regenerate in Kalshi account → update → redeploy

## Monitoring

### Daily Check (5 min)
- Coolify → Logs → grep for `heartbeat` within last hour
- Check for recent `ERROR` level entries

### Weekly Check (30 min, Sunday)
- `SELECT COUNT(*) FROM match_candidates WHERE evaluated_at > datetime('now', '-7 days')`
- Spot-check 3-5 random matches for false positives
- Run `notebooks/opportunity_report.py` — trend check

## Incident Playbook

**"Bot silent for >24h":** Coolify logs → SIGKILL/OOM? → Redeploy.

**"Claude costs exploding":** grep logs for `budget_cap_reached` → check `match_candidates` count/day → lower `CLAUDE_DAILY_USD_CAP`.

**"No opportunities in N days":** query `markets` (collector running?) → query `match_candidates` (matcher running?) → review matcher batch size + confidence threshold.

## Rolling Back

```bash
# In Coolify UI → Application → Deployments → pick earlier deployment → Redeploy
```

SQLite migrations are forward-only additive; no rollback issue for Phase 0.
