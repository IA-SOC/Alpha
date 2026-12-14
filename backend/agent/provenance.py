"""Bounded native origin profiles for HY-15; collectors are not producers."""

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from uuid import UUID

from app.services.evidence import read_field


def source_provenance(raw: dict, alert_id: str, prefix: str) -> dict:
    fields = []
    conflict = False

    def value(path, *, integer=False):
        nonlocal conflict
        found = read_field(raw, path, prefix)
        fields.extend(
            {"alert_id": alert_id, "path": pointer, "value": deepcopy(item)}
            for pointer, item in found
        )
        usable = [
            str(item).strip()
            for _, item in found
            if (isinstance(item, str) or (integer and isinstance(item, int)))
            and not isinstance(item, bool)
            and str(item).strip()
        ]
        if found and (len(usable) != len(found) or len(set(usable)) != 1):
            conflict = True
            return None
        return usable[0] if usable else None

    computer = value("data.win.system.computer")
    channel = value("data.win.system.channel")
    record = value("data.win.system.eventRecordID", integer=True)
    event_time = value("data.win.system.systemTime")
    guid = value("data.win.system.providerGuid")
    # Provider name is retained for inspection, never an alternative producer ID.
    value("data.win.system.providerName")
    producer, event = None, None
    if all((computer, channel, record, event_time)):
        try:
            parsed = datetime.fromisoformat(event_time.replace("Z", "+00:00"))
            if parsed.tzinfo is None or not record.isdecimal():
                raise ValueError("Unusable original-event identity")
            event = (
                "windows",
                computer,
                channel,
                str(int(record)),
                parsed.astimezone(timezone.utc).isoformat(),
            )
            if guid:
                producer = ("windows", computer, str(UUID(guid)))
        except (ValueError, OverflowError):
            pass
    else:
        kind = value("event.kind")
        host = value("host.name")
        provider = value("event.provider")
        original_id = value("event.id")
        if host and original_id:
            # A renamed provider cannot make a copied original ID independent.
            event = ("ecs", host, original_id)
        if kind == "event" and host and provider and original_id:
            producer = ("ecs", host, provider)

    original = value("event.original") or value("full_log")
    original_digest = None
    if original:
        try:
            original = json.dumps(json.loads(original), sort_keys=True)
        except (ValueError, TypeError):
            pass
        original_digest = hashlib.sha256(original.encode()).hexdigest()
    # Exact copies with different wrapper alert IDs remain one observation.
    view = {key: item for key, item in raw.items() if key != "alert_id"}
    digest = hashlib.sha256(json.dumps(view, sort_keys=True).encode()).hexdigest()
    if conflict:
        producer, event = None, None
    return {
        "producer": producer,
        "event": event,
        "original_digest": original_digest,
        "digest": digest,
        "source_fields": fields,
    }


def corroboration(support: list[dict]) -> dict:
    """Collapse transitive copies before counting observations and producers."""
    groups = []
    for index, alert in enumerate(support):
        provenance = alert.get("provenance", {})
        keys = {
            (name, tuple(item) if isinstance(item, (list, tuple)) else item)
            for name in ("event", "original_digest", "digest")
            if (item := provenance.get(name)) is not None
        } or {("unknown", index)}
        producers = (
            {tuple(provenance["producer"])} if provenance.get("producer") else set()
        )
        merged = []
        for group_keys, group_producers in groups:
            if keys & group_keys:
                keys |= group_keys
                producers |= group_producers
            else:
                merged.append((group_keys, group_producers))
        # A bridge may now join an earlier group too.
        while any(keys & other_keys for other_keys, _ in merged):
            remaining = []
            for other_keys, other_producers in merged:
                if keys & other_keys:
                    keys |= other_keys
                    producers |= other_producers
                else:
                    remaining.append((other_keys, other_producers))
            merged = remaining
        groups = [*merged, (keys, producers)]
    known = [next(iter(producers)) for _, producers in groups if len(producers) == 1]
    profiles = {}
    for producer in known:
        profiles.setdefault(producer[0], []).append(producer)
    # Without a shared origin identifier, Windows and ECS views may be exports
    # of the same producer. Different profile/format names cannot corroborate.
    high_profiles = [
        values
        for values in profiles.values()
        if len(values) >= 3 and len(set(values)) >= 2
    ]
    return {
        "observations": len(groups),
        "known_observations": len(known),
        "producers": len(set(known)),
        "unknown_observations": len(groups) - len(known),
        "copies": len(support) - len(groups),
        "high_corroboration": bool(high_profiles),
    }
