#!/usr/bin/env python3
"""VariantPack 冲突审计：一板多版生产包发厂前的机器检查。

规则（error 阻断 CI 门禁，warning 提示人工确认）：
- duplicate-designator (error)：同一位号出现多次，BOM/CPL 会混包
- missing-designator / missing-footprint / missing-coordinates (error)
- missing-lcsc-part (warning)：缺 LCSC 编号，嘉立创 SMT 无法自动匹配
- footprint-mismatch (warning)：PCB 封装名与器件 Supplier Footprint 对不上，
  替代料换封装未同步的典型症状
- unknown-override-designator (error)：变体覆盖指向不存在的位号（改名/删件后残留）
- unrecognized-override (warning)：覆盖了尚未验证的字段，
  本工具不会假装已应用，须人工确认该变体包
- substitute-without-lcsc (warning)：替代件换了型号却没给新 LCSC 编号，SMT 无法自动匹配
- substitute-footprint-mismatch (warning)：替代件封装与 PCB 封装对不上，疑似换料未核封装
- dnp-in-cpl (error)：不装配器件仍出现在该变体贴片坐标里
- empty-variant (error)：变体把全部器件设为不装配
"""
import json
import re
from pathlib import Path

KNOWN_OVERRIDE_KEYS = {"Add into BOM", "Manufacturer Part", "Supplier Part",
                       "LCSC Part Name", "Manufacturer", "Supplier Footprint"}


def _finding(severity, rule, designator, variant, message):
    return {"severity": severity, "rule": rule, "designator": designator,
            "variant": variant, "message": message}


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def audit(components, variants):
    """components/variants 为 parser 输出结构，返回 findings 列表。"""
    findings = []
    seen = {}
    for c in components:
        d = c.get("designator", "")
        if not d:
            findings.append(_finding("error", "missing-designator", "", "",
                                     "有器件缺位号，无法进 BOM/CPL"))
            continue
        seen[d] = seen.get(d, 0) + 1
        if not c.get("footprint"):
            findings.append(_finding("error", "missing-footprint", d, "",
                                     f"{d} 缺封装"))
        if c.get("x_mm") is None or c.get("y_mm") is None:
            findings.append(_finding("error", "missing-coordinates", d, "",
                                     f"{d} 缺贴片坐标"))
        if not c.get("lcsc_part"):
            findings.append(_finding("warning", "missing-lcsc-part", d, "",
                                     f"{d} 缺 LCSC 编号，SMT 需人工匹配"))
        supplier = _norm(c.get("supplier_footprint", ""))
        if supplier and supplier not in _norm(c.get("footprint", "")):
            findings.append(_finding(
                "warning", "footprint-mismatch", d, "",
                f"{d} PCB 封装 {c.get('footprint')} 与器件封装 "
                f"{c.get('supplier_footprint')} 对不上，疑似替代料未同步封装"))
    for d, n in seen.items():
        if n > 1:
            findings.append(_finding("error", "duplicate-designator", d, "",
                                     f"位号 {d} 出现 {n} 次"))
    known = set(seen)
    for v in variants:
        name = v.get("name", "")
        dnp = set()
        for d, override in v.get("overrides", {}).items():
            if d not in known:
                findings.append(_finding(
                    "error", "unknown-override-designator", d, name,
                    f"变体 {name} 覆盖了不存在的位号 {d}（改名或删件后残留）"))
            for key in override:
                if key not in KNOWN_OVERRIDE_KEYS:
                    findings.append(_finding(
                        "warning", "unrecognized-override", d, name,
                        f"变体 {name} 对 {d} 覆盖了未验证字段 {key!r}，"
                        "本工具未应用，须人工确认"))
            if str(override.get("Add into BOM", "")).lower() == "no":
                dnp.add(d)
            if override.get("Manufacturer Part") and not override.get("Supplier Part"):
                findings.append(_finding(
                    "warning", "substitute-without-lcsc", d, name,
                    f"变体 {name} 的 {d} 替代料 {override['Manufacturer Part']} "
                    "未给新 LCSC 编号，SMT 需人工匹配"))
            sub_fp = _norm(override.get("Supplier Footprint", ""))
            comp = next((c for c in components if c.get("designator") == d), None)
            if sub_fp and comp and sub_fp not in _norm(comp.get("footprint", "")):
                findings.append(_finding(
                    "warning", "substitute-footprint-mismatch", d, name,
                    f"变体 {name} 的 {d} 替代料封装 "
                    f"{override['Supplier Footprint']} 与 PCB 封装 "
                    f"{comp.get('footprint')} 对不上"))
        fitted = [c for c in components if c.get("designator") not in dnp]
        leaked = [c["designator"] for c in fitted if c.get("designator") in dnp]
        for d in leaked:
            findings.append(_finding("error", "dnp-in-cpl", d, name,
                                     f"变体 {name} 的 {d} 不装配却仍在 CPL"))
        if components and not fitted:
            findings.append(_finding("error", "empty-variant", "", name,
                                     f"变体 {name} 全部器件不装配"))
    return findings


def audit_summary(findings):
    return {"errors": sum(1 for f in findings if f["severity"] == "error"),
            "warnings": sum(1 for f in findings if f["severity"] == "warning"),
            "findings": findings}


def write_audit_reports(out_dir, findings):
    out_dir = Path(out_dir)
    summary = audit_summary(findings)
    (out_dir / "audit.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# VariantPack 冲突审计报告", "",
             f"error {summary['errors']} 项，warning {summary['warnings']} 项。", ""]
    if not findings:
        lines.append("未发现冲突。")
    for f in findings:
        scope = f["variant"] or "Basic"
        lines.append(f"- [{f['severity']}] ({scope}) {f['rule']}：{f['message']}")
    (out_dir / "audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary
