# Issue #210 — remaining hypothesis criteria

Implements [#210](https://github.com/IA-SOC/Alpha/issues/210), US6/US8 and R6/R8,
on `feat/210-hypothesis-criteria-stage-1`, integrating main `ebb8088` with the
existing HY-08 increment `a53e0f0`. The original
[HY criteria](../sprint3/S3-US6-T01-hypothesis-criteria.md) and
[stage 1 record](issue-210-stage-1.md) are historical snapshots.

## Implementation decisions

These concrete rules implement the user's requested completion. They are
reviewable policy choices, not an assertion of a previously recorded team
agreement. Human PR review and integration remain the acceptance boundary.
No change to the input v1.0 envelope or required report fields is needed.

### HY-15 — originating observations, not rule counts

The bounded native profiles below require explicit origin metadata. Collector
IDs, export format, alert IDs, rule names, enrichment providers and scores do
not establish an independent producer.

| Profile | Producer identity | Original observation identity |
| --- | --- | --- |
| Windows, including Wazuh exports | `data.win.system.computer` + valid `providerGuid` | Computer + channel + numeric `eventRecordID` + timezone-aware `systemTime` |
| ECS originating events | `host.name` + `event.provider`, only with `event.kind=event` | Host + original `event.id` |

Values must be usable and consistent across nested, dotted and `_source`
representations. A missing or malformed identifier leaves origin unknown.
Windows provider names alone, Wazuh agent/manager/decoder identifiers, ECS
datasets and Elastic detection-alert metadata are insufficient. The two profiles
do not corroborate each other merely by using different formats.

Duplicate original-event identities, identical original payloads, and exact
copies of `event.original`/`full_log` collapse transitively. A copied event
with conflicting producer claims cannot contribute an independent producer.
Deduplication affects confidence only: all alerts, mappings, timeline entries,
original source values and evidence pointers remain present.

The starting level is high only for at least three distinct, origin-identified
observations from at least two producers within one supported profile and the
same existing correlation group. Two or more remaining observations start at
medium; one starts at low; none starts at insufficient. Unknown provenance
cannot justify high confidence. `confidence_basis` records unknown/conflicting
origin and collapsed copies. Metadata is supplied evidence, not authenticated
proof of an attack; this rubric is ordinal and uncalibrated.

### HY-16 — missing key fields

Host is required to scope every supported hypothesis. User is additionally
required for Credential Access, Lateral Movement and Privilege Escalation,
including ambiguous labels containing one of these tactics. The normalization
also reads explicit native Windows user fields without changing source values
or conflating them with collector IDs.

An explicit `host.id` or `user.id` also establishes field availability when
the display name is absent; it is retained as an ID, without changing the
correlation namespace or substituting a display name.

For any supporting alert with an unusable host, subtract one level. For a
relevant missing user, subtract another level. Missing means absent, null,
non-string, whitespace-only or the native unset marker `-`. Each field category
is penalized once per hypothesis, not once per alert or copied value. Existing
contradiction and timestamp deductions remain cumulative, with a floor at
insufficient and the existing synthetic cap at medium. Every deduction names
the field and affected alert IDs. A missing user does not penalize a process-only
Execution hypothesis. Insufficient hypotheses still produce no response action.

### HY-09/10 — alternatives and questions

All fourteen Enterprise tactic labels, combined native Wazuh labels and unknown
labels get a benign alternative and a question. Questions identify this
hypothesis's supporting alert IDs and name missing relevant fields. They ask
for evidence that distinguishes authorized activity from the candidate;
absence from the supplied alerts is never presented as proof that a telemetry
source does not exist. Existing rule candidates remain unconfirmed.

### HY-18 — global display order

Both within and across correlation groups, confidence is the primary key and
tactic the secondary key. The display tie-breaker starts with Initial Access,
then Execution, Persistence, Privilege Escalation, Defense Evasion, Credential
Access, Discovery, Lateral Movement, Collection, Command and Control,
Exfiltration, Impact, Reconnaissance and Resource Development. Unknown tactics
sort last. Combined labels use their earliest listed tactic without resolving
the ambiguity; exact ties retain stable input order. Ranks are reassigned once
after combining groups. This is a display policy, never an attack sequence.

## Local Aligo check

A bounded inspection streamed only the first 2,000 records of the first gzip
member of the local Wazuh ZIP and selected 12 unchanged alerts across observed
origin/decoder types, including adjacent Sysmon records. The sample exercises
native provenance and unsupported-origin handling; it does not label attacks
or prove independence, accuracy, representativeness or full-archive coverage.
The Fortigate ZIP was not needed for this Wazuh/native-provenance increment.

Original records and member/line mappings stay in the workspace's private-data
directory. Nothing from the client sample is committed, uploaded or sent to a
model. The optional regression reads a caller-provided local sample file via
`SOC_ALIGO_HY_SAMPLE`, capped at twenty records. Default CI uses synthetic cases.

## Verification

Fresh results and exact commands are recorded here after executing the final
implementation. They must remain separate from historical stage 1 counts and
from human acceptance or a change in workbook status.
