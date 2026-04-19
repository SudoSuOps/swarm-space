# Host seeds

Drop hosts into any `*_hosts.json` file (one per lane) using the schema below.
Current files: `btc_hosts.json`, `ai_hosts.json`, `cre_hosts.json`,
`macro_hosts.json`, `crypto_hosts.json`, `energy_hosts.json`.
`scripts/seed_hosts.py` upserts them into the `speakers` table — no Space ingest
needed. Rolling stats (`avg_signal_score`, `total_appearances`, …) stay 0
until the speaker actually shows up in an ingested Space.

```json
[
  {
    "handle": "APompliano",
    "display_name": "Anthony Pompliano",
    "aliases": ["Pomp"],
    "profile_url": "https://x.com/APompliano",
    "recurring_topics": ["bitcoin", "macro", "investing"],
    "narrative_bias": "btc-maximalist",
    "tags": ["host", "btc"],
    "notes": "Pomp Investments. Daily Pomp Letter."
  }
]
```

Required: `handle`. Everything else optional. `tags` lands in `aliases` as
prefixed entries (`tag:host`, `tag:btc`) so the existing schema doesn't need a
new column.
