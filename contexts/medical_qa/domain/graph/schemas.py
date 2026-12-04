# -*- coding: utf-8 -*-
"""医学知识图谱 schema 定义（与 Neo4j 中真实数据一致）。

NL2Cypher 会把这个 schema 写进提示词，让大模型据此生成合法 Cypher。
"""
from typing import Dict, List

MEDICAL_GRAPH_SCHEMA: Dict = {
    "nodes": {
        "Disease": {
            "description": "疾病（亚健康状态）节点，图谱核心枢纽",
            "properties": {
                "name": "疾病名称",
                "desc": "疾病描述",
                "cause": "病因",
                "prevent": "预防措施",
                "cure_way": "治疗方式",
                "cure_lasttime": "治疗周期",
                "cure_prob": "治愈概率",
                "easy_get": "易感人群",
                "cure_department": "就诊科室",
            },
        },
        "Symptom": {"description": "症状", "properties": {"name": "症状名称"}},
        "Food": {"description": "食品/食材", "properties": {"name": "食品名称"}},
        "Drug": {"description": "药品", "properties": {"name": "药品名称"}},
        "Check": {"description": "检查项目", "properties": {"name": "检查名称"}},
        "Department": {"description": "科室", "properties": {"name": "科室名称"}},
        "Producer": {"description": "药品生产厂商", "properties": {"name": "厂商名称"}},
        "SubHealthState": {
            "description": "亚健康状态（种子数据）",
            "properties": {"name": "亚健康状态名称", "high_risk_group": "高发人群"},
        },
        "Supplement": {"description": "保健品/膳食补充剂", "properties": {"name": "保健品名称"}},
        "Contraindication": {"description": "禁忌人群/禁忌情况", "properties": {"name": "禁忌人群描述"}},
    },
    "relationships": {
        "has_symptom": {"from": "Disease/SubHealthState", "to": "Symptom", "meaning": "疾病/亚健康有哪些症状"},
        "acompany_with": {"from": "Disease", "to": "Disease", "meaning": "疾病的并发症"},
        "recommand_eat": {"from": "Disease/SubHealthState", "to": "Food", "meaning": "疾病/亚健康推荐食用的食品"},
        "do_eat": {"from": "Disease", "to": "Food", "meaning": "疾病宜吃/适合吃的食品"},
        "no_eat": {"from": "Disease", "to": "Food", "meaning": "疾病忌吃/不能吃的食品"},
        "recommand_drug": {"from": "Disease", "to": "Drug", "meaning": "疾病常用/推荐药品"},
        "command_drug": {"from": "Disease", "to": "Drug", "meaning": "疾病禁用/慎用药品"},
        "need_check": {"from": "Disease", "to": "Check", "meaning": "疾病需要做的检查"},
        "belongs_to": {"from": "Disease", "to": "Department", "meaning": "疾病所属科室"},
        "drugs_of": {"from": "Drug", "to": "Producer", "meaning": "药品由哪个厂家生产"},
        "suitable_for": {"from": "Supplement", "to": "SubHealthState", "meaning": "保健品适用于哪些亚健康状态"},
        "contraindicated_for": {"from": "Supplement", "to": "Contraindication", "meaning": "保健品的禁忌人群"},
    },
}


def format_schema(schema: Dict) -> str:
    """把 schema 结构体渲染成一段适合放进提示词的文本。"""
    lines: List[str] = []
    lines.append("【节点标签】")
    for label, info in schema["nodes"].items():
        props = info.get("properties", {})
        prop_desc = "、".join(f"{k}({v})" for k, v in props.items())
        lines.append(
            f"- {label}：{info['description']}"
            + (f"，属性：{prop_desc}" if prop_desc else "")
        )

    lines.append("\n【关系类型】")
    for rel, info in schema["relationships"].items():
        lines.append(f"- ({info['from']})-[{rel}]->({info['to']})：{info['meaning']}")

    return "\n".join(lines)
