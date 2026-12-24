# VariantPack — 一板多版装配包生成与冲突审计

#嘉立创EDA AI生态热身赛

一块 PCB 兼容多个产品版本（基础版 / 低配版 / 替代料版）时，嘉立创 EDA 有装配变量功能，但每个变体的 BOM、贴片坐标仍要逐个导出、手工同步，极易混包。VariantPack 直接解析 `.eprj3` 工程文件（`.esch2` / `.epcb2` / `.evar`），一键生成每个变体的生产包，并审计变体定义冲突。

零依赖 Python（标准库），离线可跑，不依赖大模型。

## 当前状态（2026-12-24，立项审核通过后正式开发）

已用真实工程样本（嘉立创 EDA 专业版 4.1.128 导出的 555 练习板，含装配变体 VariantA）验证：

- 解析 PCB 器件：位号、型号、LCSC 编号、封装、坐标（mil→mm）、角度、层
- 解析 `.evar` 装配变体：变体名、每位号属性覆盖（如 `Add into BOM=no` 即不装配）
- 生成 Basic 与各变体的 BOM CSV、贴片坐标 CPL CSV、变体差异矩阵 CSV
- 自测：Basic 5 器件 / 4 行 BOM；VariantA 装配 4 个、LED1 不装配、3 行 BOM、4 行 CPL
- 冲突审计（2026-12-21 新增）：重复位号、缺封装/坐标、缺 LCSC 编号、封装与器件对不上、变体覆盖不存在位号、未验证覆盖字段、全不装配变体；输出 audit.md / audit.json，`--check` 为 CI 门禁（有 error 退出码 2）。真实样本 0 冲突，合成含错工程 6 类规则全检出

- MCP server（2026-12-22 新增）：stdio 零依赖，`python3 -m variantpack mcp` 启动，
  供 AI Agent 调用 `variantpack_inspect` / `variantpack_audit` / `variantpack_generate`
  三个工具；协议握手、工具实调、错误路径与 stdio 端到端均有自测

- 三案例固化（2026-12-22 本地）：真实工程 / 合成含错脚本 / 多变体派生示例，见 `examples/README.md`；
  顺带修复多变体差异矩阵（旧写法每变体追加整表、列对不齐直接崩，现一行一器件一列一变体）

- 替代件覆盖（2026-12-24 新增）：变体对同位号覆盖 Manufacturer Part / Supplier Part /
  LCSC Part Name / Manufacturer / Supplier Footprint 时，该变体 BOM/CPL 换用新料、
  坐标与 PCB 封装不动，差异矩阵标注「替代料 <型号>」；审计新增两条规则——换型号
  没给新 LCSC 编号、替代料封装与 PCB 封装对不上，均 warning。覆盖键与 DEVICE
  属性同名（Add into BOM 已由真实样本验证）；替代件以合成 .evar 样本自测，
  真实 EDA 替代件工程样本尚未取得，不假装已实测。

## 快速开始

```bash
git clone https://github.com/ong-huat/variantpack.git
cd variantpack
python3 -m variantpack examples/555-practice --out out
# out/ 下生成 bom-Basic.csv、cpl-Basic.csv、bom-VariantA.csv、cpl-VariantA.csv、variant-diff.csv
python3 -m pytest tests/ -q   # 或 python3 tests/test_parser.py
```

输入是你自己的工程时，把路径换成解压后的 `.eprj3` 工程目录即可。

## 目标验收表（草案，随开发更新）

| # | 目标 | 验收方式 | 状态 |
|---|---|---|---|
| 1 | 解析 .eprj3 工程器件清单（位号/型号/LCSC/封装/坐标/角度/层） | 555 样本 5 器件字段齐全 | ✅ 已验证 |
| 2 | 解析 .evar 装配变体与不装配覆盖 | VariantA：LED1 不装配 | ✅ 已验证 |
| 3 | 每变体生成 BOM + CPL + 差异矩阵 | 样本输出行数与自测断言一致 | ✅ 已验证 |
| 4 | 替代件覆盖（同位号跨变体换料） | 合成 .evar 样本：BOM/CPL 换料、差异矩阵标注、审计两规则 | ✅ 已验证（合成样本，真实工程待补） |
| 5 | 冲突审计：重复位号、封装不一致、缺 LCSC 编号、覆盖残留等 | 合成含错工程 6 类规则全检出，真实样本 0 误报 | ✅ 已验证 |
| 6 | CI 门禁模式：冲突未清零退出码非零 | `--check` 真实样本退出码 0，含 error 退出码 2 | ✅ 已验证 |
| 7 | MCP server（stdio）供 AI Agent 调用 | 自测模拟 Agent 握手并调用审计/生成 | ✅ 已验证（自测） |
| 8 | 3 个可运行案例（真实工程 / 合成含错 / 多变体） | examples/README.md 命令可复现 | ✅ 已验证 |

## 路线图

1. 解析器与变体引擎（进行中）
2. 冲突审计规则 + 报告（已完成：audit.md / audit.json）
3. CI 门禁模式 + MCP server（已完成）
4. 演示视频、提交（3 个案例已固化）

## 说明

- 坐标单位：PCB 本体为 mil，输出换算 mm（1 mil = 0.0254 mm）；layerId 1=Top、2=Bottom。
- 本项目为嘉立创 EDA「AI 驱动硬件开发工具生态热身赛」工具生态赛道参赛作品，赛期内新建、真实连续开发。
- AI 辅助开发，代码与结果均经本地自测验证后提交。

## 许可

MIT
