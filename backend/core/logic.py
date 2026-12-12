"""
Lógica de negocio del agente, en funciones puras sobre dicts/listas (JSON-friendly).

Se separa de los MCP servers a propósito: cada servidor es solo un wrapper
delgado de protocolo alrededor de estas funciones. Así la lógica se puede
testear sin levantar ningún servidor MCP, y el protocolo se puede cambiar
sin tocar la lógica.

Es la misma lógica que en soc-agent/agent/*.py, adaptada a dicts en vez de
dataclasses para que viaje directo como argumentos/resultados de tools MCP.
"""
import re
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.i18n import tr

# ---------------------------------------------------------------------------
# Catálogo de reglas MITRE ATT&CK (ampliar con la guía real del cliente)
# ---------------------------------------------------------------------------
RULES = [
    {
        "match_any": ["brute_force", "failed_login", "multiple_auth_failures"],
        "technique_id": "T1110",
        "technique_name": "Brute Force",
        "tactic": "Credential Access",
    },
    {
        "match_any": ["lateral_movement", "smb_admin_share", "remote_exec"],
        "technique_id": "T1021",
        "technique_name": "Remote Services",
        "tactic": "Lateral Movement",
    },
    {
        "match_any": ["phishing", "suspicious_attachment", "credential_harvest"],
        "technique_id": "T1566",
        "technique_name": "Phishing",
        "tactic": "Initial Access",
    },
    {
        "match_any": ["data_exfiltration", "large_outbound_transfer", "dns_tunneling"],
        "technique_id": "T1041",
        "technique_name": "Exfiltration Over C2 Channel",
        "tactic": "Exfiltration",
    },
    {
        "match_any": ["psexec", "service_execution"],
        "technique_id": "T1569.002",
        "technique_name": "System Services: Service Execution",
        "tactic": "Execution",
    },
    {
        # vssadmin/wbadmin también cubren su uso legítimo: el mapeo es solo candidato.
        "match_any": ["shadow_copy_delet", "shadow_copies_delet", "vssadmin", "wbadmin",
                      "backup_catalog_delet"],
        "technique_id": "T1490",
        "technique_name": "Inhibit System Recovery",
        "tactic": "Impact",
    },
    {
        "match_any": ["file_encryption", "ransom_note", "ransomware"],
        "technique_id": "T1486",
        "technique_name": "Data Encrypted for Impact",
        "tactic": "Impact",
    },
]

TACTIC_TO_STAGE = {
    "Initial Access": "initial_access",
    "Execution": "progression",
    "Credential Access": "initial_access",
    "Lateral Movement": "progression",
    "Persistence": "progression",
    "Exfiltration": "impact",
    "Impact": "impact",
}

_ACTIONS_BY_TACTIC = {
    "Credential Access": [
        (
            "Forzar rotación de credenciales de las cuentas involucradas",
            "Require password changes for the accounts involved",
        ),
        (
            "Habilitar/reforzar MFA en los hosts afectados",
            "Enable or strengthen multi-factor authentication on the systems involved",
        ),
    ],
    "Lateral Movement": [
        (
            "Aislar los hosts involucrados de la red",
            "Isolate the systems involved from the network",
        ),
        (
            "Revisar reglas de segmentación entre los hosts afectados",
            "Review network segmentation rules between the systems involved",
        ),
    ],
    "Initial Access": [
        (
            "Bloquear el vector de entrada identificado (IP, dominio o archivo)",
            "Block the identified entry vector (IP address, domain, or file)",
        ),
    ],
    "Execution": [
        (
            "Revisar y deshabilitar los servicios creados recientemente en los hosts "
            "afectados",
            "Review and disable recently created services on the systems involved",
        ),
    ],
    "Exfiltration": [
        (
            "Bloquear las conexiones salientes hacia los destinos identificados",
            "Block outbound connections to the identified destinations",
        ),
        (
            "Notificar al equipo de respuesta a incidentes de exfiltración",
            "Notify the incident response team about suspected data exfiltration",
        ),
    ],
    "Impact": [
        (
            "Aislar inmediatamente los hosts afectados",
            "Immediately isolate the affected systems",
        ),
        (
            "Verificar integridad de backups antes de cualquier restauración",
            "Verify backup integrity before any restoration",
        ),
    ],
}


class _LocalizedActions(dict):
    """Dict-compatible action catalogue evaluated when a tactic is read."""

    def get(self, key, default=None):
        values = _ACTIONS_BY_TACTIC.get(key)
        return default if values is None else [tr(es, en) for es, en in values]

    def __getitem__(self, key):
        values = _ACTIONS_BY_TACTIC[key]
        return [tr(es, en) for es, en in values]


ACTIONS_BY_TACTIC = _LocalizedActions(_ACTIONS_BY_TACTIC)

TACTIC_ORDER = [
    "Initial Access",
    "Execution",
    "Credential Access",
    "Lateral Movement",
    "Persistence",
    "Exfiltration",
    "Impact",
]


def _alert_signals(alert: Dict[str, Any]) -> List[str]:
    """Nombre de regla y tags en minúsculas, con todo lo no alfanumérico como "_".

    Así "Volume Shadow Copy Deletion" o "Tactic: Lateral Movement" coinciden
    con patrones escritos como shadow_copy_delet o lateral_movement.
    """
    signals = [alert.get("rule_name") or ""] + list(alert.get("tags") or [])
    return [re.sub(r"[^a-z0-9]+", "_", str(s).lower()) for s in signals]


SOURCE_WAZUH = "wazuh_rule_mitre"
SOURCE_CATALOG = "local_catalog"
SOURCE_MIXED = "mixed"


def map_alerts_to_mitre(alerts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Alertas -> lista de técnicas MITRE ATT&CK candidatas, con evidencia.

    Si la alerta trae `wazuh_mitre` (rule.mitre nativo de Wazuh) se usa eso;
    solo las alertas sin él caen al catálogo local de palabras clave.
    """
    evidence_by_technique: Dict[str, List[str]] = defaultdict(list)
    source_by_technique: Dict[str, Dict[str, str]] = defaultdict(dict)
    info_by_technique: Dict[str, Dict[str, Any]] = {}

    for alert in alerts:
        native = alert.get("wazuh_mitre") or []
        if native:
            candidates = [{**t, "source": SOURCE_WAZUH} for t in native]
        else:
            signals = _alert_signals(alert)
            candidates = [
                {**rule, "source": SOURCE_CATALOG}
                for rule in RULES
                if any(p in s for p in rule["match_any"] for s in signals)
            ]
        for item in candidates:
            evidence_by_technique[item["technique_id"]].append(alert["id"])
            source_by_technique[item["technique_id"]][alert["id"]] = item["source"]
            # Wazuh gana si la misma técnica llega por las dos vías.
            if (
                item["technique_id"] not in info_by_technique
                or item["source"] == SOURCE_WAZUH
            ):
                info_by_technique[item["technique_id"]] = item

    mappings = []
    for technique_id, alert_ids in evidence_by_technique.items():
        rule = info_by_technique[technique_id]
        alert_sources = source_by_technique[technique_id]
        sources = set(alert_sources.values())
        confidence = min(0.5 + 0.15 * len(alert_ids), 0.95)
        mappings.append(
            {
                "technique_id": technique_id,
                "technique_name": rule["technique_name"],
                "tactic": rule["tactic"],
                "supporting_alert_ids": list(dict.fromkeys(alert_ids)),
                "confidence": round(confidence, 2),
                "mapping_source": next(iter(sources))
                if len(sources) == 1
                else SOURCE_MIXED,
                "alert_mapping_sources": alert_sources,
                "ambiguous": rule.get("ambiguous", False),
            }
        )

    return sorted(mappings, key=lambda m: m["confidence"], reverse=True)


def _utc_instant(timestamp: Any) -> Optional[datetime]:
    """Instante comparable, o None si falta, es inválido o no tiene zona horaria."""
    try:
        parsed = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else None


def build_timeline(
    alerts: List[Dict[str, Any]], mappings: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Alertas + mapeo MITRE -> línea de tiempo con etapa por evento.

    Los eventos con hora UTC utilizable van primero, por instante (empates en
    orden de entrada); después, aparte y en orden de entrada, los que no la tienen.
    """
    alert_to_tactic = {}
    for mapping in mappings:
        for alert_id in mapping["supporting_alert_ids"]:
            alert_to_tactic.setdefault(alert_id, mapping["tactic"])

    dated = sorted(
        (a for a in alerts if _utc_instant(a["timestamp"])),
        key=lambda a: _utc_instant(a["timestamp"]),
    )
    undated = [a for a in alerts if not _utc_instant(a["timestamp"])]

    events = []
    for alert in dated + undated:
        tactic = alert_to_tactic.get(alert["id"])
        stage = TACTIC_TO_STAGE.get(tactic, "progression")
        description = alert.get("rule_name", "")
        if alert.get("host"):
            description += tr(f" en host {alert['host']}", f" on host {alert['host']}")
        if alert.get("user"):
            description += tr(
                f" (usuario: {alert['user']})", f" (user: {alert['user']})"
            )

        events.append(
            {
                "alert_id": alert["id"],
                "timestamp": alert["timestamp"],
                "description": description,
                "stage": stage,
            }
        )

    return events


def generate_hypothesis(mappings: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Técnicas MITRE -> hipótesis de ataque rankeada con confianza agregada."""
    if not mappings:
        return {
            "summary": tr(
                "No se detectaron patrones que coincidan con técnicas MITRE ATT&CK "
                "conocidas.",
                "No patterns matching known MITRE ATT&CK techniques were detected.",
            ),
            "mitre_techniques": [],
            "confidence": 0.0,
            "evidence_alert_ids": [],
        }

    ordered = sorted(
        mappings,
        key=lambda m: (
            TACTIC_ORDER.index(m["tactic"]) if m["tactic"] in TACTIC_ORDER else 99
        ),
    )
    steps = [
        tr(
            f"{m['technique_name']} ({m['technique_id']}, táctica: {m['tactic']})",
            f"{m['technique_name']} ({m['technique_id']}, tactic: {m['tactic']})",
        )
        for m in ordered
    ]
    summary = (
        tr("Secuencia de ataque sugerida: ", "Suggested attack sequence: ")
        + " → ".join(steps)
        + "."
    )

    all_evidence = sorted({aid for m in mappings for aid in m["supporting_alert_ids"]})
    confidence = round(sum(m["confidence"] for m in mappings) / len(mappings), 2)

    return {
        "summary": summary,
        "mitre_techniques": ordered,
        "confidence": confidence,
        "evidence_alert_ids": all_evidence,
    }


def _blast_radius(
    alerts_by_id: Dict[str, Dict[str, Any]], evidence_alert_ids: List[str]
) -> List[str]:
    hosts, users = set(), set()
    for alert_id in evidence_alert_ids:
        alert = alerts_by_id.get(alert_id)
        if not alert:
            continue
        if alert.get("host"):
            hosts.add(alert["host"])
        if alert.get("user"):
            users.add(alert["user"])
    return sorted(hosts) + sorted(tr(f"usuario:{u}", f"user:{u}") for u in users)


def _recommended_actions(hypothesis: Dict[str, Any]) -> List[str]:
    actions = []
    for technique in hypothesis["mitre_techniques"]:
        for action in ACTIONS_BY_TACTIC.get(technique["tactic"], []):
            if action not in actions:
                actions.append(action)
    return actions


def generate_report(
    case: Dict[str, Any], timeline: List[Dict[str, Any]], hypothesis: Dict[str, Any]
) -> Dict[str, Any]:
    """Ensambla el reporte final de incidente."""
    alerts_by_id = {a["id"]: a for a in case["alerts"]}

    case_summary = tr(
        f"Caso {case['case_id']}: {len(case['alerts'])} alertas correlacionadas "
        f"analizadas. "
        f"Confianza de la hipótesis principal: {hypothesis['confidence']:.0%}.",
        f"Case {case['case_id']}: {len(case['alerts'])} correlated alerts analyzed. "
        f"Top hypothesis confidence: {hypothesis['confidence']:.0%}.",
    )

    return {
        "case_id": case["case_id"],
        "case_summary": case_summary,
        "timeline": timeline,
        "hypothesis": hypothesis,
        "blast_radius": _blast_radius(alerts_by_id, hypothesis["evidence_alert_ids"]),
        "recommended_actions": _recommended_actions(hypothesis),
    }
