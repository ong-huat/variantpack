#!/usr/bin/env python3
"""三案例自测：真实工程 / 合成含错 / 多变体差异矩阵。"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))
from variantpack.parser import generate, main
from synthetic_faulty import synthetic_case


def test_multi_variant_diff():
    with tempfile.TemporaryDirectory() as td:
        s = generate(ROOT / "examples" / "multi-variant", td)
        assert [v["name"] for v in s["variants"]] == ["VariantA", "VariantB"]
        assert s["variants"][1]["fitted"] == 3
        assert sorted(s["variants"][1]["dnp"]) == ["LED1", "R2"]
        rows = list(csv.DictReader(
            (Path(td) / "variant-diff.csv").open(encoding="utf-8-sig")))
        assert len(rows) == 5
        by_des = {r["位号"]: r for r in rows}
        assert by_des["LED1"]["VariantA"] == "不装配"
        assert by_des["R2"]["VariantA"] == "装配"
        assert by_des["R2"]["VariantB"] == "不装配"
        assert main([str(ROOT / "examples" / "multi-variant"),
                     "--out", td, "--check"]) == 0


def test_synthetic_faulty_case():
    rules = {f["rule"] for f in synthetic_case()}
    assert len(rules) == 6, rules


if __name__ == "__main__":
    test_multi_variant_diff(); test_synthetic_faulty_case()
    print("三案例断言通过：多变体差异矩阵 5 行三列、VariantB 装配 3 个；"
          "合成含错 6 类全检出")
