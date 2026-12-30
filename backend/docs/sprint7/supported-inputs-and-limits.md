# Supported inputs and known limits

One page to quote from when someone asks what the system supports. Every statement points to a file, an issue or a PR.

> Supports Wazuh and Elastic alerts with their original identifier. Raw firewall logs were not part of what we tested.

## What it supports

| Input | Detail | Evidence |
| --- | --- | --- |
| Schema | Incident case input v1.0 | [`incident-case-input-v1.0.schema.json`](../incident-case-input-v1.0.schema.json) |
| Sources | Wazuh alerts and Elastic alerts in ECS format | [`examples/`](../../examples/), #70 |
| Size | Up to 50 alerts per case, set by `MAX_ALERTS_PER_CASE` | [`app/core/config.py`](../../app/core/config.py) |
| Identifier | Every alert brings its own: `/id` in Wazuh, `/event/id` in Elastic. Without it the whole case is rejected with VR-10 | [`app/services/case_service.py`](../../app/services/case_service.py) |
| Enrichment | IoC results already in the case, in the documented v1.0 wrapper. VirusTotal and MISP results inside Wazuh alerts go through an adapter | [US3 adapter](../sprint4/US3-SIEM-enrichment.md) |

The Elastic profile we tested is detection-style alerts with a descriptive rule name.

## How it classifies

1. MITRE ATT&CK techniques that Wazuh already put in the alert go first.
2. Without them, a small keyword catalog looks for a match. It covers seven techniques: T1021, T1041, T1110, T1486, T1490, T1566 and T1569.002.
3. Gemini gives a second opinion next to the report. It never changes the findings, and an analyst has the last word.

The catalog is `RULES` in [`core/logic.py`](../../core/logic.py) and the Gemini policy is in [issue-184-gemini-policy.md](issue-184-gemini-policy.md).

## Outside what we tested

| Limit | Why | Evidence |
| --- | --- | --- |
| Raw firewall logs | The Fortigate sample has no `event.id`, the catalog has no firewall rules and the model doesn't get IPs or ports. An opt-in step can add a derived id so the rows get in, but that doesn't make the analysis useful for them | [Derived ids](derived-ids-for-raw-logs.md), #267, #273 |
| Accuracy on real cases | The client has no ground-truth labels, so there is no accuracy number | #245 |
| Real n8n output | We only checked the documented v1.0 wrapper | [US3 adapter](../sprint4/US3-SIEM-enrichment.md) |
| Live SIEM connection | Cases come in as JSON. Nothing queries Elastic or Wazuh | #267 |
| 50 alerts with Gemini | The 50 alert run was measured without Gemini: 7.12 s median on `9e330e0` | #215 |
| Several backend workers | One worker, investigations run one after another. Tested with up to 15 cases at once | [Concurrent review](concurrent-review.md) |
| Login | The name on the first screen is not a login and the API has no authentication, so keep it on your own machine | [frontend README](../../../frontend/README.md) |
| Container deployment | The containers are for one machine. No Kubernetes, cloud or HTTPS setup | [`docker-compose.yml`](../../../docker-compose.yml), #265 |

## Client data scope

On 9 December the client told us that the Fortigate logs are correlation context and not alerts, and that there are no labels. Two ideas came out of that conversation and neither one is built:

- cases that mix endpoint alerts with firewall events
- reading alerts in chunks straight from the SIEM indices
