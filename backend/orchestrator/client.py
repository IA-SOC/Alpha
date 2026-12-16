"""
Orquestador (MCP Host/Client).

Recibe un caso, levanta los 4 MCP servers de la capa de negocio como
subprocesos (transporte stdio), y encadena las llamadas:

    map_to_mitre → build_case_timeline → generate_attack_hypothesis
        → build_incident_report

Este es el único componente que conoce el orden del pipeline. Cada server
es independiente y no sabe nada de los demás — así se puede reemplazar,
testear o escalar cada uno por separado.

Uso:
    python orchestrator/client.py data/sample_case_bruteforce.json
"""

import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.i18n import language  # noqa: E402

SERVERS = {
    "mitre": ROOT / "servers" / "mitre_server.py",
    "timeline": ROOT / "servers" / "timeline_server.py",
    "hypothesis": ROOT / "servers" / "hypothesis_server.py",
    "report": ROOT / "servers" / "report_server.py",
    "guard": ROOT / "servers" / "guard_server.py",
    "context": ROOT / "servers" / "context_server.py",
}
# MCP subprocesses get a minimal environment; forward only non-secret settings they
# need.
FORWARDED_ENV = ("CONTEXT_DB_PATH",)


class MalformedMcpResponse(ValueError):
    """The MCP tool did not return valid structured or JSON content."""


class McpToolClient:
    """Envoltorio delgado: abre una sesión MCP contra un server y llama una tool."""

    def __init__(self, script_path: Path):
        env = {key: os.environ[key] for key in FORWARDED_ENV if key in os.environ}
        # The language of the run that spawns the server, not the process-wide setting.
        env["REPORT_LANGUAGE"] = language()
        self.params = StdioServerParameters(
            command=sys.executable, args=[str(script_path)], env=env
        )

    async def open(self, stack: AsyncExitStack) -> ClientSession:
        read, write = await stack.enter_async_context(stdio_client(self.params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        return session

    async def call_session(
        self, session: ClientSession, tool_name: str, arguments: dict
    ):
        result = await session.call_tool(tool_name, arguments)
        if result.is_error:
            error_text = "; ".join(c.text for c in result.content if hasattr(c, "text"))
            raise RuntimeError(f"MCP tool '{tool_name}' failed: {error_text}")
        # MCPServer serializa el valor de retorno estructurado en structured_content;
        # es más confiable que reconstruirlo desde los bloques de texto (que
        # MCPServer puede partir en un TextContent por elemento si la tool
        # devuelve una lista).
        structured = result.structured_content
        if structured is not None and "result" in structured:
            return structured["result"]
        if structured is not None:
            return structured
        if not result.content or not hasattr(result.content[0], "text"):
            raise MalformedMcpResponse("MCP tool returned no JSON text")
        try:
            return json.loads(result.content[0].text)
        except (json.JSONDecodeError, TypeError) as exc:
            raise MalformedMcpResponse("MCP tool returned invalid JSON") from exc

    async def call(self, stack: AsyncExitStack, tool_name: str, arguments: dict):
        session = await self.open(stack)
        return await self.call_session(session, tool_name, arguments)


async def investigate(case: dict) -> dict:
    async with AsyncExitStack() as stack:
        mitre_client = McpToolClient(SERVERS["mitre"])
        timeline_client = McpToolClient(SERVERS["timeline"])
        hypothesis_client = McpToolClient(SERVERS["hypothesis"])
        report_client = McpToolClient(SERVERS["report"])

        mitre_mappings = await mitre_client.call(
            stack, "map_to_mitre", {"alerts": case["alerts"]}
        )
        timeline = await timeline_client.call(
            stack,
            "build_case_timeline",
            {"alerts": case["alerts"], "mitre_mappings": mitre_mappings},
        )
        hypothesis = await hypothesis_client.call(
            stack, "generate_attack_hypothesis", {"mitre_mappings": mitre_mappings}
        )
        report = await report_client.call(
            stack,
            "build_incident_report",
            {"case": case, "timeline": timeline, "hypothesis": hypothesis},
        )
        return report


def load_case(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    case_path = (
        sys.argv[1]
        if len(sys.argv) > 1
        else str(ROOT / "data" / "sample_case_bruteforce.json")
    )
    case = load_case(case_path)
    result = asyncio.run(investigate(case))
    print(json.dumps(result, indent=2, ensure_ascii=False))
