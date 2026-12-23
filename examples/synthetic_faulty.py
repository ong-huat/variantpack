#!/usr/bin/env python3
"""案例 2（合成含错）：构造 6 类冲突，演示审计检出。合成数据，非真实工程。

运行：python3 examples/synthetic_faulty.py
预期：打印 6 条 finding（重复位号/缺 LCSC/封装对不上/缺坐标/
覆盖不存在位号/未验证覆盖字段），退出码 0。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from variantpack.audit import audit


def _comp(d, **kw):
    base = {"designator": d, "footprint": "R0603", "supplier_footprint": "0603",
            "lcsc_part": "C1", "x_mm": 1.0, "y_mm": 2.0}
    base.update(kw)
    return base


def synthetic_case():
    comps = [_comp("R1"), _comp("R1"),
             _comp("R2", lcsc_part=""),
             _comp("U1", footprint="QFN-32", supplier_footprint="SOIC-8"),
             _comp("C1", x_mm=None)]
    variants = [{"name": "Alt", "overrides": {
        "R9": {"Add into BOM": "no"},
        "R2": {"Supplier Part": "C999"}}}]
    return audit(comps, variants)


if __name__ == "__main__":
    findings = synthetic_case()
    for f in findings:
        print(f"[{f['severity']}] {f['rule']}: {f.get('message', f)}")
    print(f"共 {len(findings)} 条冲突（预期 6 类全检出）")
