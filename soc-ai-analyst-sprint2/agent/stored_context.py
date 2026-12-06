"""Retrieve bounded, read-only context through the existing context MCP tools."""

from collections.abc import Awaitable, Callable
from copy import deepcopy
from typing import Any

from mcp.shared.exceptions import MCPError

from core.i18n import tr
from orchestrator.client import MalformedMcpResponse

MAX_OBSERVABLE_LOOKUPS = 20
OBSERVABLE_TYPES = {"ip", "domain", "url", "email", "sha256", "sha1", "md5"}
McpCall = Callable[[str, str, dict[str, Any]], Awaitable[Any]]


def _references(case: dict[str, Any]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    context = case.get("investigation_context")
    if not isinstance(context, dict):
        return {}

    references: dict[tuple[str, str], list[dict[str, Any]]] = {}

    def add(kind: Any, value: Any, reference: dict[str, Any]) -> None:
        if (
            not isinstance(kind, str)
            or kind not in OBSERVABLE_TYPES
            or not isinstance(value, str)
            or not value
        ):
            return
        key = (kind, value)
        values = references.setdefault(key, [])
        if reference not in values:
            values.append(reference)

    events = context.get("events")
    if isinstance(events, list):
        for event in events:
            if not isinstance(event, dict) or not isinstance(
                event.get("attributes"), list
            ):
                continue
            for attribute in event["attributes"]:
                if not isinstance(attribute, dict):
                    continue
                evidence = attribute.get("evidence")
                if not isinstance(evidence, dict):
                    continue
                add(
                    attribute.get("kind"),
                    evidence.get("value"),
                    {
                        "kind": "alert_field",
                        "alert_id": evidence.get("alert_id"),
                        "path": evidence.get("path"),
                        "value": evidence.get("value"),
                    },
                )

    iocs = context.get("ioc_evidence")
    if isinstance(iocs, list):
        for item in iocs:
            if not isinstance(item, dict):
                continue
            add(
                item.get("type"),
                item.get("indicator"),
                {
                    "kind": "submitted_enrichment",
                    "evidence_id": item.get("evidence_id"),
                    "source_path": item.get("source_path"),
                },
            )
    return references


def _valid_source(source: Any, table: str, record_id: str) -> bool:
    return (
        isinstance(source, dict)
        and isinstance(source.get("store"), str)
        and bool(source["store"])
        and source.get("table") == table
        and source.get("record_id") == record_id
        and isinstance(source.get("source_ref"), str)
        and bool(source["source_ref"])
    )


def _valid_ioc(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    record_id = item.get("record_id")
    observable = item.get("observable")
    return (
        isinstance(record_id, str)
        and bool(record_id)
        and isinstance(observable, dict)
        and isinstance(observable.get("type"), str)
        and isinstance(observable.get("value"), str)
        and isinstance(item.get("provider"), str)
        and ("raw_result" in item)
        and (item.get("raw_verdict") is None or isinstance(item["raw_verdict"], str))
        and (item.get("enriched_at") is None or isinstance(item["enriched_at"], str))
        and _valid_source(item.get("source"), "iocs", record_id)
    )


def _decode_case(
    response: Any, case_id: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    malformed = {
        "status": "malformed_response",
        "error": "Invalid lookup_case response",
    }
    if (
        not isinstance(response, dict)
        or not isinstance(response.get("status"), str)
        or response["status"] not in {"ok", "not_found", "unavailable"}
    ):
        return malformed, []
    status = response["status"]
    if status == "unavailable":
        if not isinstance(response.get("error"), str):
            return malformed, []
        return {"status": status, "case_id": case_id, "error": response["error"]}, []
    records = response.get("iocs")
    if not isinstance(records, list) or not all(_valid_ioc(item) for item in records):
        return malformed, []
    if status == "not_found":
        if response.get("case") is not None or records:
            return malformed, []
        return {"status": status, "case_id": case_id}, []

    stored_case = response.get("case")
    if (
        not isinstance(stored_case, dict)
        or stored_case.get("case_id") != case_id
        or not _valid_source(
            stored_case.get("source"), "cases", case_id
        )
    ):
        return malformed, []
    return {
        "status": "ok",
        "case_id": case_id,
        "record": deepcopy(stored_case),
    }, records


def _decode_iocs(
    response: Any, observable: dict[str, str]
) -> tuple[str, list[dict[str, Any]], str | None]:
    if (
        not isinstance(response, dict)
        or not isinstance(response.get("status"), str)
        or response["status"] not in {"ok", "unavailable"}
    ):
        return "malformed_response", [], "Invalid lookup_iocs response"
    if response["status"] == "unavailable":
        if not isinstance(response.get("error"), str):
            return "malformed_response", [], "Invalid lookup_iocs error"
        return "unavailable", [], response["error"]
    records = response.get("iocs")
    if not isinstance(records, list) or not all(_valid_ioc(item) for item in records):
        return "malformed_response", [], "Invalid lookup_iocs records"
    if any(item["observable"] != observable for item in records):
        return "malformed_response", [], "lookup_iocs returned a different observable"
    return ("matched" if records else "not_found"), records, None


def _store_ioc(
    records: dict[str, dict[str, Any]],
    item: dict[str, Any],
    retrieval_method: str,
    references: list[dict[str, Any]] | None = None,
) -> bool:
    record_id = item["record_id"]
    existing = records.get(record_id)
    if existing is not None:
        original = {
            key: value
            for key, value in existing.items()
            if key not in {"retrieved_by", "current_case_references"}
        }
        if original != item:
            return False
    record = records.setdefault(record_id, deepcopy(item))
    methods = record.setdefault("retrieved_by", [])
    if retrieval_method not in methods:
        methods.append(retrieval_method)
    current_references = record.setdefault("current_case_references", [])
    for reference in references or []:
        if reference not in current_references:
            current_references.append(deepcopy(reference))
    return True


def _note(status: str, omitted: int) -> str:
    base = tr(
        "El contexto almacenado es una referencia histórica separada; no confirma "
        "compromiso ni aumenta la confianza de las hipótesis.",
        "Stored context is separate historical reference; it does not confirm "
        "compromise or increase hypothesis confidence.",
    )
    if status in {"unavailable", "malformed_response", "partial"}:
        base += tr(
            " Parte de la consulta no estuvo disponible o tuvo una respuesta inválida.",
            " Part of the retrieval was unavailable or returned an invalid response.",
        )
    if omitted:
        base += tr(
            f" Se omitieron {omitted} consultas de observable "
            "por el límite de recuperación.",
            f" {omitted} observable lookups were omitted by the retrieval limit.",
        )
    return base


def _result(
    *,
    case_lookup: dict[str, Any],
    case_record: dict[str, Any] | None,
    records: dict[str, dict[str, Any]],
    observable_lookups: list[dict[str, Any]],
    omitted: int,
) -> dict[str, Any]:
    errors = any(
        item["status"] in {"unavailable", "malformed_response"}
        for item in [case_lookup, *observable_lookups]
    )
    malformed = any(
        item["status"] == "malformed_response"
        for item in [case_lookup, *observable_lookups]
    )
    has_results = case_record is not None or bool(records)
    if errors:
        status = "partial" if has_results else (
            "malformed_response" if malformed else "unavailable"
        )
    elif omitted:
        status = "partial"
    elif has_results:
        status = "ok"
    else:
        status = "not_found"
    return {
        "status": status,
        "case_lookup": case_lookup,
        "case": case_record,
        "observable_lookups": observable_lookups,
        "omitted_observable_lookup_count": omitted,
        "iocs": list(records.values()),
        "note": _note(status, omitted),
    }


async def retrieve_stored_context(
    case: dict[str, Any], call: McpCall
) -> dict[str, Any]:
    """Query only explicit case IDs and source-backed typed observable values."""
    context = case.get("investigation_context")
    if not isinstance(context, dict):
        context = {}
    case_id = case.get("submitted_case_id") or context.get("submitted_case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        case_lookup: dict[str, Any] = {"status": "not_requested"}
        case_record = None
        case_records: list[dict[str, Any]] = []
    else:
        try:
            response = await call("context", "lookup_case", {"case_id": case_id})
        except MalformedMcpResponse:
            response = {
                "status": "malformed_response",
                "error": "Invalid MCP response",
            }
        except (
            ExceptionGroup,
            MCPError,
            OSError,
            RuntimeError,
            TimeoutError,
            ValueError,
        ) as exc:
            response = {
                "status": "unavailable",
                "error": type(exc).__name__,
            }
        case_lookup, case_records = _decode_case(response, case_id)
        case_record = case_lookup.pop("record", None)

    records: dict[str, dict[str, Any]] = {}
    for item in case_records:
        if not _store_ioc(records, item, "case_id"):
            case_lookup = {
                "status": "malformed_response",
                "case_id": case_id,
                "error": "Conflicting records share an IoC record_id",
            }
            records.clear()
            case_record = None
            break

    identifiers = list(_references(case).items())
    requested = identifiers[:MAX_OBSERVABLE_LOOKUPS]
    omitted = len(identifiers) - len(requested)
    observable_lookups = []
    for (kind, value), references in requested:
        observable = {"type": kind, "value": value}
        try:
            response = await call(
                "context",
                "lookup_iocs",
                {"value": value, "observable_type": kind},
            )
        except MalformedMcpResponse:
            response = {
                "status": "malformed_response",
                "error": "Invalid MCP response",
            }
        except (
            ExceptionGroup,
            MCPError,
            OSError,
            RuntimeError,
            TimeoutError,
            ValueError,
        ) as exc:
            response = {"status": "unavailable", "error": type(exc).__name__}
        status, matches, error = _decode_iocs(response, observable)
        record_ids = []
        for item in matches:
            if not _store_ioc(records, item, "observable", references):
                status, error = "malformed_response", (
                    "Conflicting records share an IoC record_id"
                )
                break
            record_ids.append(item["record_id"])
        lookup = {
            "observable": observable,
            "status": status,
            "record_ids": record_ids,
            "current_case_references": deepcopy(references),
        }
        if error:
            lookup["error"] = error
        observable_lookups.append(lookup)

    return _result(
        case_lookup=case_lookup,
        case_record=case_record,
        records=records,
        observable_lookups=observable_lookups,
        omitted=omitted,
    )
