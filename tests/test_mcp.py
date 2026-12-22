#!/usr/bin/env python3
"""VariantPack MCP server 自测：协议握手、工具列表、三个工具实调、错误路径。
可直接运行或用 pytest。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from variantpack.mcp_server import call_tool, handle  # noqa: E402

EXAMPLE = str(ROOT / "examples" / "555-practice")


def test_handshake_and_tools_list():
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"}})
    assert r["result"]["serverInfo"]["name"] == "variantpack"
    assert r["result"]["protocolVersion"] == "2025-03-26"
    assert handle({"jsonrpc": "2.0",
                   "method": "notifications/initialized"}) is None
    r = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in r["result"]["tools"]]
    assert names == ["variantpack_inspect", "variantpack_audit",
                     "variantpack_generate"]


def test_tools_on_example():
    info = call_tool("variantpack_inspect", {"project_dir": EXAMPLE})
    assert [c["designator"] for c in info["components"]] == \
        ["C1", "LED1", "R1", "R2", "U1"]
    assert info["variants"][0]["name"] == "VariantA"
    summary = call_tool("variantpack_audit", {"project_dir": EXAMPLE})
    assert summary["errors"] == 0 and summary["warnings"] == 0
    with tempfile.TemporaryDirectory() as td:
        s = call_tool("variantpack_generate",
                       {"project_dir": EXAMPLE, "out_dir": td})
        assert s["components"] == 5
        assert s["variants"] == [{"name": "VariantA", "fitted": 4,
                                  "dnp": ["LED1"]}]
        assert (Path(td) / "audit.json").exists()


def test_tool_error_is_iserror_not_crash():
    r = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "variantpack_audit",
                           "arguments": {"project_dir": "/nonexistent"}}})
    assert r["result"]["isError"] is True
    r = handle({"jsonrpc": "2.0", "id": 4, "method": "no/such"})
    assert r["error"]["code"] == -32601


def test_stdio_end_to_end():
    requests = "\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "variantpack_audit",
                    "arguments": {"project_dir": EXAMPLE}}},
    ]) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "variantpack.mcp_server"],
        input=requests, capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2]
    payload = replies[1]["result"]["structuredContent"]
    assert payload["errors"] == 0


if __name__ == "__main__":
    test_handshake_and_tools_list()
    test_tools_on_example()
    test_tool_error_is_iserror_not_crash()
    test_stdio_end_to_end()
    print("MCP 自测全部通过：握手、3 个工具、错误路径、stdio 端到端")
