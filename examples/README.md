# 三个可运行案例

## 案例 1：真实工程（555-practice）
嘉立创 EDA 专业版 4.1.128 导出的 555 练习板，含装配变体 VariantA（LED1 不装配）。

```bash
python3 -m variantpack examples/555-practice --out out1 --check
# 预期：退出码 0；out1/ 含 bom/cpl-Basic、bom/cpl-VariantA、variant-diff、audit.md/json
# Basic 5 器件/4 行 BOM；VariantA 装配 4 个、3 行 BOM、4 行 CPL；审计 0 冲突
```

## 案例 2：合成含错（synthetic_faulty.py）
合成数据（非真实工程），构造重复位号、缺 LCSC 编号、封装对不上、缺坐标、
变体覆盖不存在位号、未验证覆盖字段 6 类冲突。

```bash
python3 examples/synthetic_faulty.py
# 预期：打印 6 条 finding，6 类规则全检出
```

## 案例 3：多变体（multi-variant）
由案例 1 派生的合成示例（在真实 .evar 结构上追加 VariantB：R2、LED1 不装配；
VariantA 仍为 LED1 不装配），用于验证多变体差异矩阵一行一器件、一列一变体。

```bash
python3 -m variantpack examples/multi-variant --out out3 --check
# 预期：退出码 0；variant-diff.csv 含 Basic/VariantA/VariantB 三列、5 行器件
# VariantB 装配 3 个（U1/R1/C1）
```
