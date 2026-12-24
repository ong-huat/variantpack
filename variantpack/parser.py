#!/usr/bin/env python3
"""VariantPack：零依赖解析 .eprj3 工程，提取器件清单输出 BOM。

格式要点（555-practice 样本实测，EDA 4.1.128）：
- 工程目录：<name>.eprj3 索引 JSON + sch/<原理图>/<图页>.esch2 + pcb/<PCB>.epcb2
  + panel/*.epan2 +（有装配变体时）sch/<原理图>/<原理图>.evar
- .esch2/.epcb2 每行一条记录：{"type":...,"ticket":...,"id":...}||{...}|
- 文件内嵌多个文档，以 DOCHEAD 分段：SYMBOL/FOOTPRINT/DEVICE 为库文档，
  末段 docType=PCB / SCH_PAGE 为板/图页本体。
- PCB 器件：COMPONENT 记录（x/y/angle/layerId，attrs.DeviceName 为 JSON 字符串含 device uuid）；
  位号/封装在 ATTR 记录，parentId=COMPONENT 的 id。
- DEVICE 文档 META.attributes 含 Supplier Part(LCSC编号)/Manufacturer Part/
  Supplier Footprint/Add into BOM 等；FOOTPRINT 文档 META.title 为封装名。
- PCB 坐标单位 mil（本体 CANVAS unit=mil），1 mil = 0.0254 mm；layerId 1=Top,2=Bottom。
"""
import csv
import json
import sys
from pathlib import Path

MIL_TO_MM = 0.0254
LAYER_NAMES = {1: "Top", 2: "Bottom"}


def parse_records(path):
    """逐行解析 {head}||{body}| 记录，返回 [(head, body), ...]。"""
    records = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or "||" not in line:
            continue
        head_s, body_s = line.split("||", 1)
        if body_s.endswith("|"):
            body_s = body_s[:-1]
        records.append((json.loads(head_s), json.loads(body_s) if body_s else {}))
    return records


def split_documents(records):
    """按 DOCHEAD 分段，返回 [{docType, uuid, records}]。"""
    docs, cur = [], None
    for head, body in records:
        if head.get("type") == "DOCHEAD":
            cur = {"docType": body.get("docType"), "uuid": body.get("uuid"), "records": []}
            docs.append(cur)
        if cur is not None:
            cur["records"].append((head, body))
    return docs


def doc_meta(doc):
    for head, body in doc["records"]:
        if head.get("type") == "META":
            return body
    return {}


def extract_components(pcb_path):
    docs = split_documents(parse_records(pcb_path))
    devices, footprints = {}, {}
    for doc in docs:
        meta = doc_meta(doc)
        if doc["docType"] == "DEVICE":
            devices[doc["uuid"]] = meta
        elif doc["docType"] == "FOOTPRINT":
            footprints[doc["uuid"]] = meta.get("title", "")
    board = next(d for d in docs if d["docType"] == "PCB")

    attrs_by_parent = {}
    for head, body in board["records"]:
        if head.get("type") == "ATTR" and body.get("parentId"):
            attrs_by_parent.setdefault(body["parentId"], {})[body.get("key")] = body.get("value")

    components = []
    for head, body in board["records"]:
        if head.get("type") != "COMPONENT":
            continue
        dev_name = json.loads(body.get("attrs", {}).get("DeviceName") or "{}")
        dev_meta = devices.get(dev_name.get("uuid"), {})
        dev_attrs = dev_meta.get("attributes", {})
        inst_attrs = attrs_by_parent.get(head.get("id"), {})
        fp_uuid = inst_attrs.get("Footprint") or dev_attrs.get("Footprint", "")
        components.append({
            "designator": inst_attrs.get("Designator", ""),
            "manufacturer_part": dev_attrs.get("Manufacturer Part", dev_name.get("name", "")),
            "lcsc_part": dev_attrs.get("Supplier Part", ""),
            "lcsc_name": dev_attrs.get("LCSC Part Name", ""),
            "manufacturer": dev_attrs.get("Manufacturer", ""),
            "footprint": footprints.get(fp_uuid, dev_attrs.get("Supplier Footprint", "")),
            "supplier_footprint": dev_attrs.get("Supplier Footprint", ""),
            "add_into_bom": dev_attrs.get("Add into BOM", ""),
            "x_mil": body.get("x"), "y_mil": body.get("y"),
            "x_mm": round(body["x"] * MIL_TO_MM, 3) if body.get("x") is not None else None,
            "y_mm": round(body["y"] * MIL_TO_MM, 3) if body.get("y") is not None else None,
            "angle": body.get("angle", 0),
            "layer": LAYER_NAMES.get(body.get("layerId"), str(body.get("layerId"))),
            "unique_id": body.get("attrs", {}).get("Unique ID", ""),
            "channel_id": body.get("attrs", {}).get("Channel ID", ""),
        })
    components.sort(key=lambda c: c["designator"])
    return components


def bom_rows(components):
    """按 (型号, LCSC编号, 封装) 聚合 BOM。"""
    groups = {}
    for c in components:
        key = (c["manufacturer_part"], c["lcsc_part"], c["footprint"])
        g = groups.setdefault(key, {"designators": [], "qty": 0, **c})
        g["designators"].append(c["designator"])
        g["qty"] += 1
    rows = []
    for g in groups.values():
        rows.append({
            "位号": ",".join(sorted(g["designators"])),
            "数量": g["qty"],
            "型号": g["manufacturer_part"],
            "LCSC编号": g["lcsc_part"],
            "名称": g["lcsc_name"],
            "制造商": g["manufacturer"],
            "封装": g["footprint"],
        })
    return sorted(rows, key=lambda r: r["位号"])


def schematic_designators(project_dir):
    """原理图 COMPONENT id -> {designator, unique_id}（只看 SCH_PAGE 本体段）。"""
    out = {}
    for esch in sorted(Path(project_dir).rglob("*.esch2")):
        for doc in split_documents(parse_records(esch)):
            if doc["docType"] != "SCH_PAGE":
                continue
            for head, body in doc["records"]:
                if head.get("type") == "ATTR" and body.get("parentId"):
                    entry = out.setdefault(body["parentId"], {})
                    if body.get("key") == "Designator":
                        entry["designator"] = body.get("value")
                    elif body.get("key") == "Unique ID":
                        entry["unique_id"] = body.get("value")
    return {k: v for k, v in out.items() if v.get("designator")}


def parse_variants(project_dir):
    """解析 .evar（555-practice VariantA 样本实测，EDA 4.1.128）。

    .evar 同为 DOCHEAD 分段记录，含三类文档：
    - VARIANT：META.title=变体名，uuid=变体 id；
    - COMPONENT_GROUP：META.belong=所属变体 uuid，uuid=组 id；
    - COMPONENT_GROUP_DATA：uuid="<图页uuid>@<组id>"，内含 GROUP_DATA 记录，
      其 id=原理图 COMPONENT id，正文为属性覆盖（如 {"Add into BOM": "no"}）。
    返回 [{name, uuid, overrides: {位号: {属性: 值}}}]；无 .evar 返回 []。
    """
    designators = schematic_designators(project_dir)
    variants, groups, group_data = {}, {}, []
    for evar in sorted(Path(project_dir).rglob("*.evar")):
        for doc in split_documents(parse_records(evar)):
            meta = doc_meta(doc)
            if doc["docType"] == "VARIANT":
                variants[doc["uuid"]] = {"name": meta.get("title", ""), "uuid": doc["uuid"],
                                          "overrides": {}}
            elif doc["docType"] == "COMPONENT_GROUP":
                groups[doc["uuid"]] = meta.get("belong", "")
            elif doc["docType"] == "COMPONENT_GROUP_DATA":
                group_id = (doc["uuid"] or "").rsplit("@", 1)[-1]
                for head, body in doc["records"]:
                    if head.get("type") == "GROUP_DATA":
                        group_data.append((group_id, head.get("id"), body))
    for group_id, comp_id, overrides in group_data:
        variant = variants.get(groups.get(group_id, ""))
        info = designators.get(comp_id, {})
        if variant is not None and info.get("designator"):
            variant["overrides"][info["designator"]] = overrides
    return sorted(variants.values(), key=lambda v: v["name"])


# .evar 覆盖键与 DEVICE 属性同名（Add into BOM 已由真实样本验证）；
# 替代件按同一命名应用到器件副本，BOM/CPL 随之换料，坐标/封装（PCB 物理属性）不动。
# 真实 EDA 替代件样本尚未取得，此映射以合成 .evar 自测，README 如实标注。
SUBSTITUTE_FIELDS = {
    "Manufacturer Part": "manufacturer_part",
    "Supplier Part": "lcsc_part",
    "LCSC Part Name": "lcsc_name",
    "Manufacturer": "manufacturer",
    "Supplier Footprint": "supplier_footprint",
}


def variant_components(components, variant):
    """按变体覆盖生成器件表：Add into BOM=no 不装配；替代件字段覆盖到副本。"""
    kept, dnp = [], []
    for c in components:
        override = variant["overrides"].get(c["designator"], {})
        if str(override.get("Add into BOM", "")).lower() == "no":
            dnp.append(c["designator"])
            continue
        applied = {SUBSTITUTE_FIELDS[k]: v for k, v in override.items()
                   if k in SUBSTITUTE_FIELDS and v not in (None, "")}
        if applied:
            c = {**c, **applied, "substituted": True}
        kept.append(c)
    return kept, dnp


def cpl_rows(components):
    return [{"位号": c["designator"], "型号": c["manufacturer_part"],
             "LCSC编号": c["lcsc_part"], "封装": c["footprint"],
             "X(mm)": c["x_mm"], "Y(mm)": c["y_mm"],
             "角度": c["angle"], "层": c["layer"]} for c in components]


def write_csv(path, rows):
    with Path(path).open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def find_variant_fields(project_dir):
    """扫描装配变体相关字段：.evar 文件 + @Assembly Variant 属性。"""
    project_dir = Path(project_dir)
    evar_files = [str(p.relative_to(project_dir)) for p in project_dir.rglob("*.evar")]
    assembly_variant = None
    for esch in project_dir.rglob("*.esch2"):
        for head, body in parse_records(esch):
            if head.get("type") == "ATTR" and body.get("key") == "@Assembly Variant" and body.get("value"):
                assembly_variant = body["value"]
    return {"evar_files": evar_files, "assembly_variant": assembly_variant}



def generate(project_dir, out_dir):
    """解析工程并生成 Basic 与各变体的 BOM/CPL/差异矩阵，返回摘要 dict。"""
    project_dir, out_dir = Path(project_dir), Path(out_dir)
    pcb_files = sorted(project_dir.rglob("*.epcb2"))
    if not pcb_files:
        raise FileNotFoundError(f"未找到 .epcb2: {project_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    components = extract_components(pcb_files[0])
    write_csv(out_dir / "bom-Basic.csv", bom_rows(components))
    write_csv(out_dir / "cpl-Basic.csv", cpl_rows(components))
    variants = parse_variants(project_dir)
    summary = {"components": len(components), "variants": []}
    dnp_by_variant, cell_by_variant = {}, {}
    for variant in variants:
        kept, dnp = variant_components(components, variant)
        write_csv(out_dir / f"bom-{variant['name']}.csv", bom_rows(kept))
        write_csv(out_dir / f"cpl-{variant['name']}.csv", cpl_rows(kept))
        substituted = [c["designator"] for c in kept if c.get("substituted")]
        entry = {"name": variant["name"], "fitted": len(kept), "dnp": dnp}
        if substituted:
            entry["substituted"] = substituted
        summary["variants"].append(entry)
        dnp_by_variant[variant["name"]] = set(dnp)
        cell_by_variant[variant["name"]] = {
            c["designator"]: (f"替代料 {c['manufacturer_part']}"
                              if c.get("substituted") else "装配") for c in kept}
    if variants:
        # 一行一器件、一列一变体；旧写法每变体追加整表，多变体时列对不齐会崩
        diff = []
        for c in components:
            row = {"位号": c["designator"], "型号": c["manufacturer_part"],
                   "Basic": "装配"}
            for name, dnp in dnp_by_variant.items():
                row[name] = ("不装配" if c["designator"] in dnp
                             else cell_by_variant[name][c["designator"]])
            diff.append(row)
        write_csv(out_dir / "variant-diff.csv", diff)
    from .audit import audit, write_audit_reports
    summary["audit"] = write_audit_reports(out_dir, audit(components, variants))
    return summary


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["mcp"]:  # MCP server 模式：python3 -m variantpack mcp
        from .mcp_server import serve
        return serve()
    import argparse
    ap = argparse.ArgumentParser(prog="variantpack",
        description="一板多版装配包生成：解析嘉立创 EDA .eprj3 工程，输出各变体 BOM/CPL/差异矩阵")
    ap.add_argument("project", help=".eprj3 工程目录")
    ap.add_argument("--out", default="variantpack-out", help="输出目录（默认 variantpack-out）")
    ap.add_argument("--check", action="store_true",
                    help="CI 门禁模式：审计有 error 时退出码为 2")
    args = ap.parse_args(argv)
    try:
        s = generate(args.project, args.out)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"器件 {s['components']} 个，输出到 {args.out}/")
    for v in s["variants"]:
        extra = f"，替代料 {v['substituted']}" if v.get("substituted") else ""
        print(f"变体 {v['name']}：装配 {v['fitted']} 个，不装配 {v['dnp'] or '无'}{extra}")
    a = s["audit"]
    print(f"冲突审计：error {a['errors']} 项，warning {a['warnings']} 项（audit.md / audit.json）")
    if args.check and a["errors"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
