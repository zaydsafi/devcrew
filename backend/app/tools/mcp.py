"""Small MCP (Model Context Protocol) client over stdio.

Speaks newline-delimited JSON-RPC 2.0: initialize, notifications/initialized,
tools/list and tools/call. The server command is chosen by the local user.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Any


class McpError(RuntimeError):
    pass


async def _send(process: asyncio.subprocess.Process, message: dict[str, Any]) -> None:
    assert process.stdin is not None
    process.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
    await process.stdin.drain()


async def _read(process: asyncio.subprocess.Process, wanted_id: int | None, timeout: float) -> dict[str, Any]:
    assert process.stdout is not None
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise McpError("MCP server did not answer in time")
        line = await asyncio.wait_for(process.stdout.readline(), timeout=remaining)
        if not line:
            raise McpError("MCP server closed the connection")
        try:
            message = json.loads(line.decode("utf-8", errors="replace"))
        except Exception:
            continue
        if wanted_id is None:
            return message
        if message.get("id") == wanted_id:
            if "error" in message and message["error"]:
                raise McpError(f"MCP error: {str(message['error'])[:300]}")
            return message.get("result") or {}


async def _session(command: str, args: list[str], env: dict[str, str] | None, call: Any, timeout: float = 20.0) -> Any:
    merged = os.environ.copy()
    merged.update(env or {})
    try:
        process = await asyncio.create_subprocess_exec(
            command, *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, env=merged,
        )
    except FileNotFoundError:
        raise McpError(f"MCP command not found: {command}") from None
    try:
        await _send(process, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "DevCrew", "version": "0.7.0"}},
        })
        init = await _read(process, 1, timeout)
        await _send(process, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        return await call(process, init, timeout)
    except asyncio.TimeoutError:
        raise McpError("MCP server did not answer in time") from None
    finally:
        try:
            process.terminate()
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(process.wait(), timeout=3)
        except Exception:
            try:
                process.kill()
            except ProcessLookupError:
                pass


async def list_tools(command: str, args: list[str] | None = None, env: dict[str, str] | None = None, timeout: float = 20.0) -> dict[str, Any]:
    async def call(process: asyncio.subprocess.Process, init: dict[str, Any], timeout: float) -> dict[str, Any]:
        await _send(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        result = await _read(process, 2, timeout)
        tools = []
        for tool in result.get("tools") or []:
            if isinstance(tool, dict) and tool.get("name"):
                tools.append({
                    "name": str(tool["name"])[:120],
                    "description": str(tool.get("description") or "")[:600],
                    "inputSchema": tool.get("inputSchema") or {},
                })
        return {"server": (init.get("serverInfo") or {}), "protocol": init.get("protocolVersion", ""), "tools": tools}

    return await _session(command, list(args or []), env, call, timeout)


async def call_tool(command: str, tool: str, arguments: dict[str, Any] | None = None, args: list[str] | None = None, env: dict[str, str] | None = None, timeout: float = 60.0) -> dict[str, Any]:
    async def call(process: asyncio.subprocess.Process, init: dict[str, Any], timeout: float) -> dict[str, Any]:
        await _send(process, {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments or {}},
        })
        result = await _read(process, 3, timeout)
        content = result.get("content") or []
        texts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                texts.append(str(item.get("text") or ""))
        return {
            "tool": tool, "isError": bool(result.get("isError")),
            "text": "\n".join(texts)[:30_000], "content": content,
        }

    return await _session(command, list(args or []), env, call, timeout)
