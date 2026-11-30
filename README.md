# 会员侧知识检索接口（S3-KB-035）

会员小程序客服与管家调用的知识检索接口：`POST /api/kb/member/search`。
只检索会员可见空间，**内部空间在 SQL 层就被排除**；命中转人工意图或证据不足时给出转人工建议；
生成式回答由开关控制，开启后每条生成回答都写入 AI 复核队列，本接口不推送、不主动发送任何消息。

## 1. 接口契约

请求：

```
POST /api/kb/member/search
Content-Type: application/json

{ "question": "发票怎么开" }
```

可选请求头（不传则用环境变量里的默认租户/站点）：

| 头 | 含义 |
| --- | --- |
| `X-Org-Id` | 组织 UUID |
| `X-Site-Id` | 站点 UUID |
| `X-Member-Id` | 会员标识，仅用于复核队列留痕 |

成功响应（200）：

```json
{
  "matched": true,
  "handoff_suggested": false,
  "snippets": [
    { "title": "发票申请说明", "section": "发票", "summary": "……", "source": "kb://demo/1a2b3c4d" }
  ],
  "handoff_intents": [],
  "handoff_reasons": []
}
```

生成式回答开启且被采用时，额外带 `answer`、`answer_generated=true`、`citations`、`review_queue_id`；未采用时不返回 `answer`。

判定规则：

- 最多返回 3 条片段，按综合分降序（0.4 × 词面重合度 + 0.6 × pgvector 余弦相似度）。
- 最高综合分低于 `KB_MIN_MATCH_SCORE`（默认 0.25）视为「没有足够相关片段」。
- 命中任一转人工意图，或证据不足，即 `matched=false`、`handoff_suggested=true`，并在 `handoff_reasons` 里注明原因（`intent:pricing_negotiation` / `insufficient_evidence` 等）。
- 接口从不计算、也不返回任何金额。

## 2. 可见性过滤落在 SQL 层

`app/search.py` 的 `build_chunk_scope_query` 把会员可见条件写进 WHERE 子句：

```python
    if with_visibility_filter:
        stmt = stmt.where(
            KbSpace.visibility == VISIBILITY_MEMBER,
            KbSpace.visibility != VISIBILITY_INTERNAL,
        )
```

业务代码只调用 `with_visibility_filter=True` 的分支；内部空间片段在数据库返回前就不存在，
不是查出结果后在 Python 里丢弃。三张表都排除软删除行。

四组测试证明它在数据库层生效：

| 测试 | 证明什么 |
| --- | --- |
| `test_sql_contains_visibility_predicate` | 编译出的 SQL 文本里确实带可见性谓词 |
| `test_without_filter_internal_chunks_leak` | 去掉谓词后内部片段确实出现（>=5 条） |
| `test_negative_control_sql_text_differs_only_by_visibility` | 两份 SQL 的差别**只有**可见性条件 |
| `test_ac1_twenty_queries_return_zero_internal_snippets` | 20 条虚构查询的返回里内部片段数为 0 |

## 3. 转人工意图词表（可配）

`app/resources/handoff_intents.toml`，三类开箱即用：`pricing_negotiation`（价格谈判）、
`contract_commitment`（合同承诺）、`other_member_info`（打听他人信息）。
每类有 `keywords`、`cues`、`phrases` 三组词：关键词与线索词同时出现，或直接命中短语，即判定为该类意图。
换词表只要改这个文件或用 `KB_HANDOFF_INTENTS_PATH` 指向别处的 TOML，无需改代码——
`test_ac2_wordlist_is_configurable` 用一份改过的词表验证了这一点。

## 4. 生成开关语义

| `KB_MEMBER_GEN_ENABLED` | 行为 |
| --- | --- |
| 未设置 / `0` / `false` / `off` / `no` | 不调用模型网关；响应不含 `answer` |
| `1` / `true` / `on` / `yes` | 调用 S5-GW 问答编排；采用后写一条复核队列记录 |

开关每次请求实时读取，改环境变量即可切换。开启后：
复用问答编排并强制引用；引用了本次证据之外的片段（可能是内部空间）会被丢弃；
网关侧判证据不足拒答时不产出生成回答、也不写队列。

## 5. 与 S3-MINI、S5-GW 的对接点

**S3-MINI（会员小程序）**：页面与会话由 S3-MINI 实现，它只需调本接口。
建议约定：`matched=true` 时把 `snippets` 直接展示为「标题 / 小节 / 摘要 / 出处」四行卡片；
`handoff_suggested=true` 时不展示片段而转入人工客服入口，把 `handoff_reasons` 一并带给客服；
`answer` 存在时在片段上方展示生成回答并标注引用出处。S3-MINI 不得再用 `snippets` 之外的渠道取知识。

**S5-GW（模型网关与 AI 复核队列）**：

| 能力 | 本服务调用 | 环境变量 |
| --- | --- | --- |
| 问答编排 | `POST {KB_MODEL_GATEWAY_URL}/ai/qa/answer`，请求带 `require_citation=true`、`refuse_when_evidence_insufficient=true`、`allow_amount_calculation=false` | `KB_MODEL_GATEWAY_URL` |
| 复核队列 | `POST {KB_REVIEW_QUEUE_URL}/ai/review-queue` | `KB_REVIEW_QUEUE_URL` |

未配置远端时，复核队列默认写本库 `ai_review_queue` 表（`KB_REVIEW_QUEUE_SINK=database`），
S5-GW 上线后改 `gateway` 即切换到远端队列。两种写入实现接口一致，测试用替身替换并计数。

## 6. 运行环境与命令

- Python 3.11+，FastAPI，SQLAlchemy 2，Alembic，PostgreSQL 16 + pgvector，Redis（可选缓存）。
- 配置与密钥**只从环境变量读**，仓库里没有任何连接串或口令。

```bash
python -m pip install -r requirements.txt

# 1) 迁移（连接串必须是 PostgreSQL 16 + pgvector）
# 连接串按部署环境填写（账号、口令、主机、端口、库名都来自环境变量）
export KB_DATABASE_URL="$(cat /run/secrets/kb_database_url)"
python -m alembic upgrade head

# 2) 写入虚构演示数据
python scripts/seed_demo.py

# 3) 起服务（端口按部署环境指定）
python -m uvicorn app.main:app --port <端口>
```

预期输出：`alembic upgrade head` 打印 `Running upgrade  -> 0001_initial_kb` 并退出码 0；
`seed_demo.py` 打印「空间 4 个，片段 10 条（其中内部空间片段 3 条）」。

环境变量一览：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `KB_DATABASE_URL` | 必填 | PostgreSQL 16 + pgvector 连接串 |
| `KB_MEMBER_GEN_ENABLED` | 关闭 | 生成式回答开关 |
| `KB_MODEL_GATEWAY_URL` | 空 | S5-GW 问答编排地址 |
| `KB_REVIEW_QUEUE_URL` | 空 | S5-GW 复核队列地址 |
| `KB_REVIEW_QUEUE_SINK` | `database` | `database` 或 `gateway` |
| `KB_HANDOFF_INTENTS_PATH` | 内置词表 | 自定义转人工词表路径 |
| `KB_SEARCH_TOP_K` | 3 | 返回片段上限 |
| `KB_MIN_MATCH_SCORE` | 0.25 | 证据足够的综合分下限 |
| `KB_REDIS_URL` | 空 | 配置后启用短时缓存 |
| `KB_DEFAULT_ORG_ID` / `KB_DEFAULT_SITE_ID` | 虚构 UUID | 请求头缺省时的租户与站点 |

## 7. 测试

测试固定连 PostgreSQL 16 + pgvector，连接串从 `KB_DATABASE_URL` 读；未配置时直接报错退出。
每个用例建独立 schema，结束即销毁。

```bash
python -m pytest -q
```

四条验收与测试函数的对应：

| 验收 | 测试函数 |
| --- | --- |
| 1. 20 条虚构查询中内部空间片段数为 0 | `test_ac1_twenty_queries_return_zero_internal_snippets` |
| 2. 三类转人工意图各有测试且 `handoff_suggested=true` | `test_ac2_pricing_negotiation_triggers_handoff`、`test_ac2_contract_commitment_triggers_handoff`、`test_ac2_other_member_info_triggers_handoff` |
| 3. 开关关闭时生成模型调用次数为 0 | `test_ac3_gen_disabled_makes_zero_model_calls` |
| 4. 开关开启时每条生成回答都写入复核队列 | `test_ac4_gen_enabled_writes_one_review_row_per_answer` |

## 8. 目录

```
app/
  api/routes.py        接口实现
  api/schemas.py       请求与响应模型
  search.py            检索查询（可见性过滤在 SQL 的 WHERE 里）
  services/handoff.py  转人工意图判定
  services/ranking.py  相关度打分与排序
  services/gateway.py  S5-GW 问答与复核队列客户端
  services/review_queue.py  复核队列的本库实现
  models.py            ORM 模型
  settings.py          环境变量配置
  resources/handoff_intents.toml  转人工词表
migrations/            Alembic 迁移
scripts/seed_demo.py   虚构演示数据
scripts/scan_hygiene.py  禁词与密钥扫描
tests/                 测试
```

全部数据为虚构，不含任何真实客户名称或真实个人信息。

## 自检原始输出（随仓库提交）

以下文件随代码提交在 `docs/checks/`，克隆后在本地直接可读，无需访问任何外部站点：

- `docs/checks/pytest-full.log`
- `docs/checks/clean-clone.log`
- `docs/checks/alembic-upgrade.log`
- `docs/checks/schema-postgres.log`
- `docs/checks/scan-hygiene.log`
- `docs/checks/anonymous-read.log`

其中 `pytest-full.log` 为 32 条用例的全量运行尾部输出（PYTEST_EXIT=0），`clean-clone.log` 为本地克隆与匿名克隆各一次的复跑结果，`alembic-upgrade.log` 为全新空库上的 upgrade 过程（退出码 0），`schema-postgres.log` 由 `app/models.py` 与 `migrations/versions/0001_initial_kb.py` 的结构行生成（四表字段、外键、索引与 vector 列），`scan-hygiene.log` 为 `scripts/scan_hygiene.py` 的输出（FILES=40 HITS=0），`anonymous-read.log` 为不带凭据读取仓库与源码正文的实测响应。
