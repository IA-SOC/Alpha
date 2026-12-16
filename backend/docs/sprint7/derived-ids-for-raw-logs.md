# Derived identifiers for raw Elastic exports

Some Elastic exports (for example raw Fortigate firewall logs) lost the document `_id`,
so almost no row carries `event.id` and intake rejects them with VR-10. The backend
still requires the original identifier; nothing is inferred at intake.

## Opt-in adapter step

```
python -m app.services.siem_samples --elastic rows.json \
  --derive-elastic-ids <label> --case-id <id> --submitted-at <utc> --output case.json
```

- Adds `event.id` only to rows that have none. Every existing value is kept.
- The id is `derived-` plus 16 hex characters of a SHA-256 over the label, the row
  position and the row content, so it is stable for the same input and unique even for
  identical rows.
- A row whose `event.id` exists but is not a non-empty string is rejected, never
  overwritten.
- The positions that received a derived id are written to the `*.mapping.json` sidecar
  under `derived_elastic_ids`, so a reviewer can tell derived ids from native ones.
- Without the flag the behaviour is unchanged: rows without a native id are rejected.

## What this does not do

It makes raw logs enter the program. It does not make the analysis useful for them:
the model context still excludes IPs, ports and countries, and the deterministic MITRE
catalog has no firewall rules. Those are separate decisions (see issue #267).
