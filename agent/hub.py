"""Hub: starts every MCP server in servers.json and merges their tools into one list.

Tool names are prefixed with their server ("inventory__search_product") so two servers
can never clash. Each server only gets the environment variables (keys) listed for it.
"""
import json
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULTS = {"KIRANA_DB": "data/kirana.db", "SHOP_NAME": "Gupta Stores", "SHOP_UPI_ID": "guptastores@demo"}


def _expand(value: str) -> str:
    return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), DEFAULTS.get(m.group(1), "")), value)


class Hub:
    def __init__(self, config: Path = ROOT / "servers.json"):
        self.config = config
        self.stack = AsyncExitStack()
        self.sessions: dict[str, ClientSession] = {}
        self.tools: dict[str, tuple[str, object]] = {}
        self.events: list[dict] = []

    async def start(self):
        for server, cfg in json.loads(self.config.read_text(encoding="utf-8")).items():
            command = sys.executable if cfg["command"] in ("python", "python3") else cfg["command"]
            args = [str(ROOT / a) if a.endswith(".py") else a for a in cfg.get("args", [])]
            env = {k: _expand(v) for k, v in cfg.get("env", {}).items()}
            params = StdioServerParameters(command=command, args=args, env=env, cwd=str(ROOT))
            read, write = await self.stack.enter_async_context(stdio_client(params))
            session = await self.stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            self.sessions[server] = session
            for tool in (await session.list_tools()).tools:
                self.tools[f"{server}__{tool.name}"] = (server, tool)
        return self

    def schemas(self, allowed) -> list[dict]:
        """Tools in the format Ollama expects, only the ones this role may use."""
        return [
            {"type": "function", "function": {
                "name": name, "description": tool.description or "", "parameters": tool.inputSchema}}
            for name, (_, tool) in self.tools.items() if allowed(name)
        ]

    def params(self, name: str) -> dict:
        return self.tools[name][1].inputSchema.get("properties", {})

    async def call(self, name: str, args: dict, actor: str = "agent", log: bool = True) -> dict:
        """Call a tool by its prefixed name. Returns parsed JSON (or {"text": ...})."""
        server, tool = self.tools[name]
        started = time.time()
        res = await self.sessions[server].call_tool(tool.name, args)
        text = "\n".join(c.text for c in res.content if getattr(c, "type", "") == "text")
        try:
            data = json.loads(text) if text else {}
        except json.JSONDecodeError:
            data = {"text": text}
        if res.isError:
            data = {"error": text or "tool error"}
        if log:
            self.log(actor, name, args, data, "error" if res.isError else "ok", started)
        return data

    def log(self, actor, name, args, result, status, started=None):
        self.events.append({
            "at": time.strftime("%H:%M:%S"), "actor": actor, "tool": name, "args": args,
            "result": json.dumps(result, ensure_ascii=False)[:400], "status": status,
            "ms": int((time.time() - started) * 1000) if started else None,
        })
        del self.events[:-200]

    async def close(self):
        await self.stack.aclose()
