from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TASK = ROOT / "task"
names = ["任务名称.txt", "任务概要.txt", "任务prompt.txt", "关键动作.txt", "评分表.txt", "环境依赖.txt", "相关专业软件的关键步骤.txt", "task_fields.json", "输入数据包.zip", "reference.zip", "关键标准答案.xlsx", "任务规格转化.xlsx", "ALE-专家数据作业表_q2414.csv"]
hashes = {name: hashlib.sha256((TASK / name).read_bytes()).hexdigest() for name in names}
review = {
    "skill": "humanizer-zh", "result": "PASS",
    "reviewed_scopes": ["任务名称", "任务概要", "任务prompt", "关键动作", "评分表", "环境依赖", "软件步骤", "输入材料中的自然语言", "Reference中的用户可见文字", "关键标准答案工作簿全部自然语言", "任务规格工作簿全部自然语言"],
    "scores": {"直接性": 9, "节奏": 9, "信任度": 10, "真实性": 10, "精炼度": 9, "total": 47},
    "minimum_total": 45,
    "notes": [
        "标题改为值班事件检索队列整理，直接对应当班负责人消费的结果，没有带权检索、可解释判词、审计等名词堆叠。",
        "Prompt从值班组挑选调查事件的日常流程进入，装载要求采用岗位交代语气，没有输入包提供式开场、固定事件数、固定请求数、自动测试或逐字节验收口吻。",
        "任务只要求对全文命中的候选解释关系条件，不再强制每个请求与全部事件配对，也没有为反例列表服务的门槛矩阵。",
        "数据库职责明确，Python仅装载和导出；索引材料只说明现有GIN定义，没有用关闭顺序扫描偏好夸大生产计划。",
        "环境依赖末段从值班环节的主要风险进入，落到接班人无法解释未入队原因，没有使用本题特有风险是与实现中应等同批结构。",
        "与当前批次标题交叉复读，未采用交接、审查、退场、冲突处理等高频后缀；未发现伪引用、无来源资源数字、SRE包装或推理断裂。",
    ],
    "reviewed_artifacts_sha256": hashes,
    "online_ai_field_used_as_conclusion": False,
    "reviewed_on": "2026-08-12",
}
(TASK / ".qa").mkdir(exist_ok=True)
(TASK / ".qa/humanizer-review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
