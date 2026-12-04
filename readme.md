# 杏林（Xinglin）大健康 AI 问答系统

面向大健康企业内部咨询人员的智能问答辅助工具。用户以自然语言提出健康问题，系统结合**知识图谱（Neo4j）+ 医学文献向量检索（Milvus Lite）**，返回结构清晰、可追溯依据的回答。

> 定位：大健康信息咨询工具，**非诊疗工具**，不替代医生诊断/处方。
> 本项目为**前后端分离**：后端提供 RESTful API（`interfaces/web.py`），前端另行开发、通过 HTTP 调用。

---

## 一、架构

战术 DDD + 分层架构（依赖方向只能自上而下）：

```
interfaces（CLI / FastAPI Web）
   ↓
application（编排：先查什么、怎么融合、失败兜底）
   ↓
domain（领域能力：graph 图谱问答 / guardrail 护栏）
   ↓
infrastructure（LLM 客户端、Neo4j 驱动、Milvus 连接、Embedding）
   ↓
数据/资源层：models/bge-m3、milvus_agent.db、data/pdfs、Neo4j
```

- 限界上下文：`contexts/medical_qa`（智能问答领域）
- 依赖倒置：领域层只依赖 `port.py` 抽象，基础设施层提供适配器实现
- 复杂度在领域层 → 不用 MVC；纯读无状态查询系统 → 不上完整 DDD

## 二、运行模式

| 模式 | 命令 | 说明 |
|---|---|---|
| 图谱问答 | `python main.py` | 只查 Neo4j（NL2Cypher），结果经 LLM 润色 |
| 文献问答 | `python main.py --mode rag` | 只查 Milvus 文献 |
| 双路融合 | `python main.py --mode hybrid` | 图谱 + 文献一起查再融合 |
| Web 服务 | `python main.py --mode web` | 启动 FastAPI，端口 8000，默认走意图路由 |

三条子路径（图谱 / 文献 / 双路）均支持**会话内多轮记忆**（最近 5 轮，可理解"它"等指代）。

前端统一入口为**意图路由**（`/v1/chat`）：LLM 先分析意图，再自动走图谱 / 文献 / 双路之一，前端无需感知路径选择。

## 三、目录结构

```
xinglin/
├── contexts/medical_qa/
│   ├── config.py                 # 配置（从 .env 读取）
│   ├── application/              # 应用编排层
│   │   ├── intent_router.py      #   意图路由（LLM 分类后走子路径）
│   │   ├── nl2cypher_agent.py    #   子路径① 图谱问答
│   │   ├── rag_agent.py          #   子路径② RAG 文献问答
│   │   └── hybrid_agent.py       #   子路径③ 双路融合
│   ├── domain/                   # 领域层
│   │   ├── port.py               #   抽象端口（LLM / GraphStore）
│   │   ├── graph/                #   图谱：schemas/prompts/validators/nl2cypher
│   │   └── guardrail/            #   事实护栏 fact_guardrail.py
│   ├── fallback/robot.py         # 兜底回答
│   ├── infrastructure/           # 基础设施层
│   │   ├── llm.py                #   DeepSeek 适配器
│   │   ├── graph.py              #   Neo4j 适配器
│   │   ├── embeddings.py         #   BGE-M3 向量化
│   │   └── vectorstore.py        #   Milvus 建库/检索
│   └── interfaces/               # 接口层
│       ├── cli.py                #   命令行入口
│       └── web.py                #   FastAPI Web API
├── data/pdfs/                    # 医学文献（RAG 语料，26 篇）
├── models/bge-m3/                # Embedding 模型（不入 git）
├── docs/                         # 需求/开发文档
├── tests/                        # 测试
├── milvus_agent.db               # Milvus Lite 持久化（运行时生成）
├── main.py                       # 程序入口
├── .env                          # 密钥（不入 git）
└── requirements.txt
```

## 四、快速开始

```powershell
# 1. 激活环境（依赖已装好）
conda activate ai0923
cd c:\Users\Windows\Desktop\1201-1\xinglin

# 2. 配置 .env（已就位，含 DEEPSEEK_API_KEY、Neo4j 密码等）

# 3. 启动 Neo4j（neo4j://127.0.0.1:7687，库 neo4j）

# 4. 运行
python main.py                      # 图谱问答 CLI
python main.py --mode agent         # Agent 自动路由
python main.py --mode web           # Web 服务
```

首次运行 RAG/hybrid/agent 会加载 bge-m3 模型，约十几秒。

## 五、Web API（前后端分离）

启动：`python main.py --mode web`（监听 `0.0.0.0:8000`）

| 端点 | 方法 | 说明 |
|---|---|---|
| `/health` | GET | 健康检查，返回 `{"status","neo4j"}` |
| `/v1/chat` | POST | 问答，请求只需 `{"question":"..."}`，响应含 `answer/ok/fallback/source/intent` |

前端只传 `question`；后端意图路由自动决定走图谱 / 文献 / 双路。
`source` 表示答案来源（`knowledge_graph` / `documents`），`intent` 表示意图分类结果（`graph`/`documents`/`hybrid`）。

已开启 CORS，前端跨域可直接调用。

## 六、知识图谱 schema

节点：`Disease`（疾病，含病因/预防/治疗方式/周期/治愈率/易感人群/描述等属性）、`Symptom`、`Food`、`Drug`、`Check`、`Department`、`Producer`、`Supplement`、`SubHealthState`、`Contraindication`。

核心关系：`has_symptom`、`recommand_eat`/`do_eat`（宜吃）、`no_eat`（忌吃）、`recommand_drug`/`command_drug`、`need_check`、`acompany_with`（并发症）、`belongs_to`、`drugs_of`（药→厂商）。

## 七、核心特性

- **NL2Cypher**：自然语言 → Cypher → 只读校验 → 执行 → LLM 润色
- **事实护栏**：输出前用 LLM 独立核查是否有依据，无依据追加提示
- **多轮记忆**：会话内理解"它"等指代
- **乱码过滤**：入库时跳过 PDF 乱码页
- **安全边界**：超纲/政治敏感/暴力/色情问题直接拒绝
- **兜底降级**：主链路失败不影响服务，返回友好提示

## 八、已知限制

- Milvus Lite 同一时刻仅允许一个进程打开（勿同时开两个 RAG/agent 终端）
- 文献库 26 篇均为高血压/糖尿病等研究论文，无常见病科普内容，常见病问题主要靠图谱
- `drugs_of`（药→厂商）数据存在厂商名被填成药名的问题，待修复
