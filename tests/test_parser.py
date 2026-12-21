#!/usr/bin/env python3
"""VariantPack 自测：555 样本（Basic + VariantA）。可直接运行或用 pytest。"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from variantpack.parser import (bom_rows, cpl_rows, extract_components,
                                generate, parse_variants, variant_components)

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "555-practice"


def test_components():
    comps = extract_components(EXAMPLE / "pcb" / "PCB1.epcb2")
    assert [c["designator"] for c in comps] == ["C1", "LED1", "R1", "R2", "U1"]
    assert len(bom_rows(comps)) == 4
    u1 = next(c for c in comps if c["designator"] == "U1")
    assert u1["manufacturer_part"] and u1["lcsc_part"] and u1["x_mm"] is not None


def test_variant():
    comps = extract_components(EXAMPLE / "pcb" / "PCB1.epcb2")
    variants = parse_variants(EXAMPLE)
    assert len(variants) == 1 and variants[0]["name"] == "VariantA"
    assert variants[0]["overrides"] == {"LED1": {"Add into BOM": "no"}}
    kept, dnp = variant_components(comps, variants[0])
    assert dnp == ["LED1"] and len(kept) == 4
    assert len(bom_rows(kept)) == 3
    assert [r["位号"] for r in cpl_rows(kept)] == ["C1", "R1", "R2", "U1"]


def test_generate():
    with tempfile.TemporaryDirectory() as td:
        s = generate(EXAMPLE, td)
        assert s["components"] == 5
        assert s["variants"] == [{"name": "VariantA", "fitted": 4, "dnp": ["LED1"]}]
        for name in ("bom-Basic.csv", "cpl-Basic.csv", "bom-VariantA.csv",
                     "cpl-VariantA.csv", "variant-diff.csv"):
            assert (Path(td) / name).exists(), name


if __name__ == "__main__":
    test_components(); test_variant(); test_generate()
    print("全部断言通过：Basic 5 器件/4 行 BOM；VariantA 装配 4、不装配 LED1、3 行 BOM、4 行 CPL；5 个输出文件齐全")
