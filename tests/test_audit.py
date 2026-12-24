#!/usr/bin/env python3
"""冲突审计自测：真实 555 样本零冲突 + 合成含错工程逐规则检出。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from variantpack.audit import audit
from variantpack.parser import extract_components, main, parse_variants

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "555-practice"


def _comp(d, **kw):
    base = {"designator": d, "footprint": "R0603", "supplier_footprint": "0603",
            "lcsc_part": "C1", "x_mm": 1.0, "y_mm": 2.0}
    base.update(kw)
    return base


def test_real_sample_clean():
    comps = extract_components(EXAMPLE / "pcb" / "PCB1.epcb2")
    assert audit(comps, parse_variants(EXAMPLE)) == []
    assert main([str(EXAMPLE), "--out", "/tmp/variantpack-audit-test",
                 "--check"]) == 0


def test_synthetic_faults():
    comps = [_comp("R1"), _comp("R1"),                      # 重复位号
             _comp("R2", lcsc_part=""),                     # 缺 LCSC
             _comp("U1", footprint="QFN-32",
                   supplier_footprint="SOIC-8"),            # 封装对不上
             _comp("C1", x_mm=None)]                        # 缺坐标
    variants = [{"name": "Alt", "overrides": {
        "R9": {"Add into BOM": "no"},                       # 不存在的位号
        "R2": {"Custom Field": "x"}}}]                      # 未验证字段
    rules = {f["rule"] for f in audit(comps, variants)}
    assert rules == {"duplicate-designator", "missing-lcsc-part",
                     "footprint-mismatch", "missing-coordinates",
                     "unknown-override-designator", "unrecognized-override"}, rules


def test_empty_variant():
    comps = [_comp("R1")]
    variants = [{"name": "None", "overrides": {"R1": {"Add into BOM": "no"}}}]
    findings = audit(comps, variants)
    assert [f["rule"] for f in findings] == ["empty-variant"]
    assert findings[0]["severity"] == "error"


def test_substitute_rules():
    comps = [_comp("R1"), _comp("R2")]
    ok = [{"name": "Alt", "overrides": {"R1": {
        "Manufacturer Part": "RC0603FR-0710KL", "Supplier Part": "C25804",
        "Supplier Footprint": "0603"}}}]
    assert audit(comps, ok) == []  # 换料齐全不误报
    bad = [{"name": "Alt", "overrides": {
        "R1": {"Manufacturer Part": "RC0805FR-0710KL"},        # 缺新 LCSC
        "R2": {"Supplier Footprint": "0805"}}}]                # 封装对不上
    rules = {f["rule"] for f in audit(comps, bad)}
    assert rules == {"substitute-without-lcsc",
                     "substitute-footprint-mismatch"}, rules


if __name__ == "__main__":
    test_real_sample_clean(); test_synthetic_faults(); test_empty_variant()
    test_substitute_rules()
    print("审计断言通过：真实样本 0 冲突、--check 退出码 0；"
          "合成含错工程 6 类规则全检出；全不装配判 error；替代件两规则检出且齐全不误报")
