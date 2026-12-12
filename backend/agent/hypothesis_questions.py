"""Case-scoped benign alternatives and questions, including native tactics."""

from app.services.evidence import read_field
from core.i18n import tr

IDENTITY_TACTICS = {"Credential Access", "Lateral Movement", "Privilege Escalation"}


def tactics(label: str) -> list[str]:
    return list(
        dict.fromkeys(part.strip() for part in label.split("|") if part.strip())
    )


def has_entity(value) -> bool:
    return isinstance(value, str) and value.strip() not in ("", "-")


def _has_key(alert, field):
    if has_entity(alert.get(field)):
        return True
    # Preserve explicit IDs as IDs; do not change correlation namespaces.
    found = read_field(alert.get("raw", {}), f"{field}.id", "")
    return (
        bool(found)
        and all(has_entity(value) for _, value in found)
        and len({value for _, value in found}) == 1
    )


def missing_key_fields(support: list[dict], tactic: str) -> dict[str, list[str]]:
    required = ["host"]
    if IDENTITY_TACTICS.intersection(tactics(tactic)):
        required.append("user")
    return {
        field: [
            alert.get("id") or tr("soporte sin referencia", "unreferenced support")
            for alert in support
            if not _has_key(alert, field)
        ]
        for field in required
        if any(not _has_key(alert, field) for alert in support)
    }


def questions(label: str, support: list[dict], alternatives: dict, unknowns: dict):
    extra = {
        "Reconnaissance": (
            "Inventario o comprobación de exposición autorizados.",
            "Authorized inventory or exposure checking.",
            "Confirmar el alcance y autorización del inventario.",
            "Confirm inventory scope and authorization.",
        ),
        "Resource Development": (
            "Preparación legítima de infraestructura o cuentas.",
            "Legitimate preparation of infrastructure or accounts.",
            "Verificar titularidad y propósito de los recursos observados.",
            "Verify ownership and purpose of the observed resources.",
        ),
        "Persistence": (
            "Instalación o configuración autorizada de software.",
            "Authorized software installation or configuration.",
            "Contrastar el mecanismo observado con cambios autorizados.",
            "Compare the observed mechanism with authorized changes.",
        ),
        "Privilege Escalation": (
            "Elevación administrativa autorizada.",
            "Authorized administrative elevation.",
            "Confirmar permisos previos y aprobación de la elevación.",
            "Confirm previous permissions and elevation approval.",
        ),
        "Defense Evasion": (
            "Cambio autorizado de configuración de seguridad.",
            "Authorized security configuration change.",
            "Contrastar la modificación con la política y el cambio aprobado.",
            "Compare the modification with policy and the approved change.",
        ),
        "Discovery": (
            "Diagnóstico o inventario autorizado del sistema.",
            "Authorized system diagnostics or inventory.",
            "Confirmar el propósito y autorización de las consultas observadas.",
            "Confirm the purpose and authorization of the observed queries.",
        ),
        "Collection": (
            "Recopilación autorizada para respaldo o soporte.",
            "Authorized collection for backup or support.",
            "Confirmar qué datos se recopilaron y con qué autorización.",
            "Confirm what data was collected and its authorization.",
        ),
        "Command and Control": (
            "Conexión legítima de administración o monitorización.",
            "Legitimate administration or monitoring connection.",
            "Verificar el destino, proceso y propósito de la conexión.",
            "Verify the destination, process, and purpose of the connection.",
        ),
    }
    benign, pending = [], []
    for tactic in tactics(label) or [""]:
        if tactic in alternatives:
            benign.extend(alternatives[tactic])
            pending.extend(unknowns[tactic])
        else:
            alt_es, alt_en, ask_es, ask_en = extra.get(
                tactic,
                (
                    "Actividad administrativa autorizada que activó la regla.",
                    "Authorized administrative activity that triggered the rule.",
                    "Confirmar propósito y autorización para discriminar alternativas.",
                    "Confirm purpose and authorization to distinguish alternatives.",
                ),
            )
            benign.append(tr(alt_es, alt_en))
            pending.append(tr(ask_es, ask_en))
    ids = ", ".join(alert["id"] for alert in support)
    context = tr(
        f"Alertas de esta hipótesis: {ids or 'ninguna sin marcar como legítima'}",
        f"Alerts in this hypothesis: {ids or 'none not marked legitimate'}",
    )
    pending = [f"{context}. {item}" for item in pending]
    for field, alert_ids in missing_key_fields(support, label).items():
        pending.append(
            tr(
                f"Falta {field} en alertas {', '.join(alert_ids)}; "
                "solicitarlo para discriminar alternativas.",
                f"Missing {field} in alerts {', '.join(alert_ids)}; "
                "request it to distinguish alternatives.",
            )
        )
    return list(dict.fromkeys(benign)), list(dict.fromkeys(pending))
