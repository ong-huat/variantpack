#!/usr/bin/env python3
"""VariantPack MCP server（stdio，零依赖）。

让 AI Agent 直接调用 VariantPack：检查工程、跑冲突审计、生成生产包。
协议为 MCP 的 JSON-RPC 2.0 over stdio（每行一条 JSON 消息）。

启动：python3 -m variantpack.mcp_server
或：  python3 -m variantpack mcp

工具：
- variantpack_inspect：列器件与变体，不写文件
- variantpack_audit：只跑冲突审计，不写文件
- variantpack_generate：生成各变体 BOM/CPL/差异矩阵/审计报告到输出目录
"""
import json
import sys
from pathlib import Path

from .audit import audit, audit_summary
from .parser import extract_components, generate, parse_variants

SERVER_INFO = {"name": "variantpack", "version": "0.2.0"}
DEFAULT_PROTOCOL = "2025-03-26"

TOOLS = [
    {
        "name": "variantpack_inspect",
        "description": "解析嘉立创 EDA .eprj3 工程目录，列出 PCB 器件（位号/型号/LCSC/封装/坐标/角度/层）与装配变体，不写文件。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {"type": "string",
                                "description": "解压后的 .eprj3 工程目录路径"}
            },
            "required": ["project_dir"],
        },
    },
    {
        "name": "variantpack_audit",
        "description": "对工程跑变体冲突审计（重复位号、缺封装/坐标/LCSC、封装不一致、覆盖残留、未验证覆盖字段、全不装配变体），返回 findings，不写文件。error 表示生产包不可发厂。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {"type": "string",
                                "description": "解压后的 .eprj3 工程目录路径"}
            },
            "required": ["project_dir"],
        },
    },
    {
        "name": "variantpack_generate",
        "description": "生成 Basic 与每个装配变体的 BOM CSV、贴片坐标 CPL CSV、变体差异矩阵与审计报告（audit.md/audit.json）到输出目录，返回摘要。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {"type": "string",
                                "description": "解压后的 .eprj3 工程目录路径"},
                "out_dir": {"type": "string",
                            "description": "输出目录（默认 variantpack-out）"},
            },
            "required": ["project_dir"],
        },
    },
]


def _load(project_dir):
    project_dir = Path(project_dir)
    pcb_files = sorted(project_dir.rglob("*.epcb2"))
    if not pcb_files:
        raise FileNotFoundError(f"未找到 .epcb2: {project_dir}")
    return extract_components(pcb_files[0]), parse_variants(project_dir)


def call_tool(name, arguments):
    """执行一个工具，返回可 JSON 序列化的结果 dict。"""
    arguments = arguments or {}
    project_dir = arguments.get("project_dir")
    if not project_dir:
        raise ValueError("缺少必填参数 project_dir")
    if name == "variantpack_inspect":
        components, variants = _load(project_dir)
        return {"components": components, "variants": variants}
    if name == "variantpack_audit":
        components, variants = _load(project_dir)
        return audit_summary(audit(components, variants))
    if name == "variantpack_generate":
        return generate(project_dir, arguments.get("out_dir") or "variantpack-out")
    raise ValueError(f"未知工具: {name}")


def handle(message):
    """处理一条 JSON-RPC 消息；通知（无 id）返回 None。"""
    method = message.get("method", "")
    msg_id = message.get("id")
    if msg_id is None:  # 通知，如 notifications/initialized
        return None
    params = message.get("params") or {}
    try:
        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion", DEFAULT_PROTOCOL),
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            try:
                payload = call_tool(params.get("name", ""),
                                    params.get("arguments"))
                result = {
                    "content": [{"type": "text",
                                 "text": json.dumps(payload, ensure_ascii=False)}],
                    "structuredContent": payload,
                    "isError": False,
                }
            except Exception as exc:  # 工具级错误按 MCP 约定回 isError，不中断连接
                result = {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                }
        else:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32601, "message": f"未知方法: {method}"}}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32603, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(message)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
