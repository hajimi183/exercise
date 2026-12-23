# 电商 Agent 架构设计（ecom-agent）

> 目标：以 `deal_pilot_rag-main` 的工程骨架为蓝本，搭建一套面向抖音商城的电商 Agent 服务：
> 主 Agent 负责对话、选品决策与审批，子 Agent 分别负责「抖音商城商品自动化上下架（Playwright）」和「AI 短视频生产工作流」。
> 行为资源（AgentSpec / Prompt / Skill / MCP / 业务配置）由 Nacos 管理，运行追踪、评测与告警由 Langfuse 承担。
>
> 本文只是设计稿，不包含可运行代码。

---

## 1. 与蓝本项目的对应关系

| 蓝本（deal_pilot_rag-main） | 本项目的对应物 | 说明 |
| --- | --- | --- |
| `agents/agent_factory.py:AgentFactory` | 原样保留 | 读取 Nacos AgentSpec → 建模型 → 取内置/MCP 工具 → 取子 Agent → `create_deep_agent()` |
| `_AGENT_FACTORIES` 子 Agent 注册表 | 扩充为 3 个入口 | `douyin_shop_agent`、`video_agent`（+ 可选 `retrieve_agent` 员工知识库） |
| `utils/trace_wrapper.py` | 原样保留 | Langfuse `CallbackHandler` + `trace_id/parent_span_id` 透传 + environment 标注 |
| `config/nacos/*` | 增加 `ecom_config` 通用 YAML | 店铺清单、选择器版本、视频流水线参数等业务配置 |
| `backends/sandbox_backend.py` | 保留，并新增浏览器语义 | 沙箱既是代码执行环境，也是 Playwright 运行环境 |
| `middlewares/retrieve_context.py` | 换成 `shop_context` / `catalog_context` | 执行前注入店铺状态、类目/资质、历史 Listing |
| `benchmarks/*` | 换指标 | 上架成功率、字段正确率、视频一次过审率 |
| `app/*`（Langfuse Webhook / 飞书事件） | 保留 + 增加平台回执回调 | 上架结果、视频渲染完成、审批卡片回调 |

蓝本中可以直接复用的稳定件：`AgentFactory` 的扩展点（`get_backend` / `get_middlewares` / `get_state_schema` / `get_response_format`）、`func_cache`、`create_model`（含 reasoning 适配与会话路由头）、`utils/minio.py`、`security/agent_token.py`、`utils/run_agent.py` 的父子 Agent 流式事件适配、`event/message` 的卡片流式回复。

---

## 2. 目录结构

```text
ecom-agent/
├── langgraph.json                 # main_agent / douyin_shop_agent / video_agent / 清理图
├── pyproject.toml
├── .env.example
├── docker/
│   ├── sandbox/Dockerfile         # python + node + playwright + chromium + ffmpeg
│   └── browser/Dockerfile         # 可选：常驻浏览器 Worker
└── src/ecom_agent/
    ├── agents/
    │   ├── agent_factory.py       # 基类（沿用蓝本）
    │   ├── main.py                # 主 Agent：意图识别、编排、审批
    │   ├── main_agent_state.py    # 增加 active_task / pending_approval
    │   ├── douyin_shop_agent.py   # 抖音商城中控子 Agent
    │   └── video_agent.py         # 短视频工作流子 Agent
    ├── browser/
    │   ├── session.py             # Playwright 会话池、storage_state 登录态复用
    │   ├── selectors.py           # 选择器版本化（远程可覆盖）
    │   ├── actions/               # 原子动作：login/fill/upload/wait_uploaded/submit
    │   └── guard.py               # 频控、人工接管、验证码检测
    ├── graphs/
    │   ├── video_pipeline/        # 短视频工作流子图（可恢复、按阶段落检查点）
    │   └── shop_sync/             # 批量上下架扇出图（对标 feishu_doc_index）
    ├── tools/
    │   ├── __init__.py            # 内置注册表
    │   ├── shop/                  # 语义级工具（模型只调这些）
    │   ├── media/                 # 图像/TTS/视频生成、ffmpeg 合成
    │   └── files.py               # MinIO 预签名、产物列举
    ├── config/
    │   ├── nacos/                 # AgentSpec/Prompt/Skill/MCP/ecom_config
    │   ├── openai_settings.py
    │   ├── nacos_settings.py
    │   ├── langfuse_settings.py
    │   ├── browser_settings.py    # 浏览器服务地址、并发数、登录态路径
    │   └── ...
    ├── middlewares/
    │   ├── shop_context.py        # 首轮注入店铺/类目/在售状态
    │   └── turn_summary.py
    ├── backends/sandbox_backend.py
    ├── security/                  # JWT 身份、owner 隔离
    ├── benchmarks/                # 数据集 + 指标 + 阈值
    ├── app/                       # FastAPI：Webhook、回执、审批回调
    └── utils/                     # trace_wrapper、create_model、minio、sandbox…
```

`langgraph.json` 与服务入口（与蓝本一致的三段式）：

```json
{
  "graphs": {
    "main_agent": "ecom_agent.agents.main:factory_with_trace",
    "douyin_shop_agent": "ecom_agent.agents.douyin_shop_agent:factory_with_trace",
    "video_agent": "ecom_agent.agents.video_agent:factory_with_trace",
    "shop_batch_sync": "ecom_agent.graphs.shop_sync.graph:factory_with_trace"
  },
  "auth": { "path": "ecom_agent.security.auth:auth" },
  "http": { "app": "ecom_agent.app.main:app" }
}
```

子 Agent 是否真正被主 Agent 调用，仍由 Nacos 中主 Agent 的 `subagents` 列表决定；`_AGENT_FACTORIES` 只决定「能不能被组装」。

---

## 3. Nacos 资源设计

### 3.1 AgentSpec（JSON，label=production）

| name | 定位 | tools | subagents | skills |
| --- | --- | --- | --- | --- |
| `ecommerce_agent` | 主 Agent：选品、定价策略、任务编排、向人确认 | `ask_user_question`、`get_current_time`、`get_bucket_file_url` | `douyin_shop_agent`、`video_agent` | 店铺运营 SOP、合规红线 |
| `douyin_shop_agent` | 抖音商城中控：上架/下架/改价/改库存/查审核状态 | `listing_create`、`listing_update`、`listing_publish`、`listing_off_shelf`、`listing_on_shelf`、`listing_status`、`shop_snapshot` | — | 抖店后台字段规则、类目资质说明 |
| `video_agent` | 短视频生产：脚本→素材→成片→交付 | `video_pipeline_run`、`get_bucket_file_url` | — | 爆款脚本结构、平台视频规格 |

### 3.2 通用配置 `ecom_config`（YAML，group=deal_pilot）

```yaml
shops:
  - shop_id: "1001"          # 抖店店铺 ID，仅作标识，不存凭据
    name: "主店"
    default_template: "apparel"
    category_whitelist: ["服装/女装"]
browser:
  provider: "worker"          # worker | sandbox | local
  worker_url: "http://browser-worker:8931"
  max_concurrent_contexts: 2
  login_state_ttl_hours: 168  # storage_state 复用上限，过期要求人工扫码
listing:
  upload_timeout_seconds: 120
  retry: { max_attempts: 2, backoff_seconds: 5 }
  require_human_confirm: true  # 提交前必须人工确认
video:
  pipeline: "douyin_product_30s"
  resolution: "1080x1920"
  max_duration_seconds: 30
  tts_voice: "zh-CN-female-01"
  require_human_confirm: true
selectors_version: "2026-12"
```

（真实凭据只放 `.env` / 密钥服务，配置里只出现 ID 与引用。）

### 3.3 Prompt
`instruction_ecommerce_agent/AGENTS__MD`、`instruction_douyin_shop_agent/AGENTS__MD`、`instruction_video_agent/AGENTS__MD`，配合 `link_prompts` 拼装。抖音子 Agent 的提示词重点写「先读快照 → 再决定动作 → 高风险动作必须 interrupt 确认 → 失败保留截图 → 不猜字段」。

### 3.4 Skill / MCP
- Skill：`douyin-listing-sop`（字段清单、审核常见驳回原因）、`video-script-structure`（3 秒钩子、卖点三段式）、`compliance-redline`（禁用词）。
- MCP：
  - `browser`：Playwright 浏览器服务（自建，见 §4.2）；
  - `media`：图像/视频生成服务（若有第三方 MCP，可直接接入）；
  - 其余平台能力优先走**抖店开放平台官方 API**，用 MCP 包一层（稳定、可审计）。

---

## 4. 子 Agent 一：抖音商城自动化上下架

### 4.1 关键原则
1. **模型不直接点页面**。模型只调用语义工具（`listing_create(shop_id, sku, title, price, stock, images, attrs)`…），由工具内部完成「打开页面 → 填字段 → 传图 → 提交」的确定性步骤。让模型做视觉决策在电商后台这种强校验表单上失败率极高，且不可复现。
2. **单一来源的字段契约**：商品数据先落成本地 Pydantic 模型（`ListingDraft`），再由工具映射到页面字段；页面改版只影响映射层。
3. **登录态外置**：`storage_state` 加密存 MinIO（按用户/店铺分区），首次人工扫码，之后复用；失效时返回「需要人工接管」而不是反复重试登录（避免风控）。
4. **幂等**：`task_id = hash(shop_id, external_sku, draft_hash)`；重复提交先查 `listing_status`，已存在则走更新而非新建。
5. **人工闸门**：`require_human_confirm` 为真时，提交前 `interrupt()` 把「即将提交的字段差异 + 预览截图」推给飞书卡片，人工点确认才继续（复用蓝本 `ask_user_question` + 卡片回调）。
6. **可观测**：每个动作的 span 记 `shop_id`、`task_id`、结果、耗时、截图对象键，写进 Langfuse metadata。

### 4.2 Playwright 落地位置的三种选择

| 方案 | 形态 | 优点 | 代价 | 建议 |
| --- | --- | --- | --- | --- |
| A. 沙箱内运行 | 沙箱镜像预装 chromium+playwright，Agent 通过 `SandboxBackend` 执行 | 与蓝本一致，天然按用户隔离 | 冷启动慢、登录态随沙箱销毁、难以长时间保活 | 调试/一次性任务 |
| B. 常驻浏览器 Worker（推荐） | 独立服务，维护浏览器/上下文池，暴露 HTTP 或 MCP；Agent 只发指令 | 登录态稳定、并发可控、可加频控与验证码检测 | 需要额外部署与隔离设计 | 生产 |
| C. 本地 playwright-mcp | 开发期直连本机 Chrome | 起步快 | 不可多租户、不可观测 | 仅开发 |

推荐 **B**，`browser/session.py` 只做客户端；沙箱方案作为离线批量脚本的兜底。

### 4.3 工具清单（`tools/shop/`）

| 工具 | 输入 | 输出 | 副作用 |
| --- | --- | --- | --- |
| `shop_snapshot` | `shop_id` | 在售/待审/驳回数量、类目白名单、登录态是否有效 | 只读 |
| `listing_status` | `shop_id`, `external_sku` | 平台商品 ID、状态、驳回原因 | 只读 |
| `listing_create` | `ListingDraft` | `task_id`, 平台商品 ID, 截图键 | 创建草稿 |
| `listing_update` | 平台商品 ID + 变更字段 | 结果 + 截图 | 覆盖字段 |
| `listing_publish` | 平台商品 ID | 提交审核结果 | 对外可见（高风险） |
| `listing_off_shelf` / `listing_on_shelf` | 平台商品 ID 列表 | 逐条结果 | 影响销售（高风险） |

错误分层与蓝本保持一致：参数错误 → 可修复的工具错误（回给模型）；登录态失效/风控拦截 → 明确「需人工接管」；服务、网络、配置错误 → 抛出，不伪装成功。

---

## 5. 子 Agent 二：AI 短视频工作流

### 5.1 为什么用「图」而不是自由 loop
短视频是固定阶段的流水线，需要断点续跑、逐步人工审核、单阶段重跑（只重生成第 3 个镜头）。因此内部用**手工 LangGraph 子图**，外层仍是一个可被 Deep Agents 调用的 `CompiledSubAgent`，对外只暴露 `video_pipeline_run(brief, product_ref, style)`。

### 5.2 图结构

```text
brief_parse → script_gen → storyboard → [素材生成: image / tts / broll] → compose → qc → delivery → (可选) publish
                   ↑                            ↓ 失败重试(单镜头)      ↓        ↓
              人工确认脚本                                       人工确认成片   写 MinIO + 回执
```

| 节点 | 职责 | 产物 |
| --- | --- | --- |
| `brief_parse` | 卖点/受众/时长/风格结构化 | `VideoBrief` |
| `script_gen` | 分镜脚本（口播、字幕、镜头描述、时长） | `script.json` |
| `storyboard` | 镜头→素材需求（图/视频/字体/音色） | `shots[]` |
| `assets` | 并发生成图片、TTS、可选 b-roll，按镜头缓存 | 素材对象键 |
| `compose` | ffmpeg（或 Remotion）拼接、字幕烧录、BGM、转场 | `final.mp4` |
| `qc` | 时长/分辨率/黑帧/静音/禁用词/字幕错别字检查 | 质检报告 |
| `delivery` | 上传 MinIO，生成预签名链接，写回任务表 | 交付链接 |

状态里放对象键而不放二进制；每阶段结束落检查点，重跑从失败阶段继续（利用蓝本的 checkpointer 与 TTL 策略）。

### 5.3 可参照的开源实现
`calesthio/OpenMontage`（AGPLv3，Python + FFmpeg + Remotion，12 条 pipeline / 52 个 tool / 500+ skill）几乎就是这一层的完整参考：研究→脚本→素材→配音→剪辑→审核→渲染的分阶段、可恢复流水线。可借鉴其 pipeline/tool 划分与渲染层，不自研 ffmpeg 编排；注意 AGPL 传染性，只借鉴设计或按其许可使用。

---

## 6. 主 Agent 的编排契约

- 主 Agent 只做三件事：理解需求 → 决定派给谁 → 高风险动作向人确认。
- 派发方式：Deep Agents 原生 `task` 委派给 `douyin_shop_agent` / `video_agent`（`CompiledSubAgent`）。
- 输出结构化：主 Agent 用 `ToolStrategy(TaskResult)`，字段 `status(answered|needs_approval|failed)`、`summary`、`artifacts[{kind, url}]`、`next_actions`。与蓝本 `RetrieveResponse` 同形态，便于前端/卡片消费。
- 会话：`thread_id` 按 `user_id + agent_name` 确定性复用（蓝本 `run_agent.py` 的做法），保证批处理任务可续跑。
- 审批：`interrupt()` + 飞书卡片回调（复用 `feishu/api/card.py`、`event/message/reply.py`），审批动作本身可审计。

---

## 7. Langfuse：追踪、评测、告警

- **追踪**：`trace_wrapper` 包所有 `factory_with_trace`；`langfuse_session_id=thread_id`、`langfuse_user_id=identity`；上架任务额外透传 `task_id`、`shop_id`；网页操作把截图对象键写 metadata，排查时可直接看图。
- **评测（benchmarks）**：
  - `listing`：给定 20 个标准商品 → 上架成功率、必填字段正确率、一次过审率、平均耗时；
  - `video`：脚本合规率、成片质检通过率、人工采纳率；
  - 沿用蓝本「按数据集名称选配置 + 逐项阈值判定」的报告方式，阈值不得为了过线而下调。
- **告警**：Webhook 已验签（`utils/langfuse_signature.py`），落地为企业微信/飞书群推送；重点规则：上架失败率突增、登录态集体失效（通常意味着平台改版或风控）。

---

## 8. 配置项（`.env.example` 增补）

```dotenv
# 复用
OPENAI_*、NACOS_*、LANGFUSE_*、MINIO_*、OPEN_SANDBOX_*、AGENT_*

# 新增
BROWSER_PROVIDER=worker
BROWSER_WORKER_URL=http://127.0.0.1:8931
BROWSER_MAX_CONTEXTS=2
BROWSER_STATE_BUCKET=ecom-browser-state
DOUYIN_OPEN_API_BASE=            # 官方开放平台（若启用 API 通道）
MEDIA_IMAGE_ENDPOINT=
MEDIA_TTS_ENDPOINT=
MEDIA_VIDEO_ENDPOINT=
FFMPEG_BIN=ffmpeg
```

Settings 仍按 `config/*_settings.py` 各自前缀管理，模块导入即实例化，不在代码里散落读取。

---

## 9. 验证分层

| 层 | 内容 | 前提 |
| --- | --- | --- |
| 单元 | 工厂组装、工具注册、`ListingDraft` 字段映射、脚本/分镜解析、ffmpeg 参数拼装 | 无外部依赖 |
| Mock | Playwright 页面动作（用静态 HTML fixture 跑真实 chromium）、Nacos 假响应 | 本地 chromium |
| 集成 | 真实浏览器 Worker + 测试店铺（草稿态操作，不提交审核）、真实 MinIO、ffmpeg 成片 | 测试账号、独立桶 |
| 评测 | 真实模型 + Langfuse 数据集 | 会产生费用与外部调用 |

红线：**任何自动化测试都不得真的提交上线**；`listing_publish` 在测试环境强制 dry-run，只在人工确认后由生产环境执行。

---

## 10. 风险与合规（必须写进项目 README）

1. 平台自动化通常违反平台协议，存在店铺处罚与封号风险；应优先走抖店开放平台官方 API，Playwright 只做官方未覆盖能力的兜底，并保留人工确认闸门。
2. 风控与验证码：不做验证码破解、不伪造设备指纹；检测到人工验证立即暂停并请求接管。
3. 账号凭据：只在 `.env`/密钥服务，`storage_state` 加密存放，按 `user_id`/`shop_id` 隔离，禁止跨用户复用。
4. 合规文案：短视频与商品标题必须过禁用词/极限词检查，质检节点拦截。
5. 成本：视频生成按镜头缓存的哈希去重，避免重复烧钱。

---

## 11. GitHub 同类项目调研结论

完整组合（LangGraph + Nacos + Langfuse + Playwright 抖店中控 + AI 短视频）目前**没有找到现成开源项目**。可行的做法是分三块借鉴：

| 方向 | 项目 | 可借鉴点 |
| --- | --- | --- |
| 电商 Agent + Playwright | `whichmen/dxl-commerce-agent`（Python，约 127★） | 多平台 Worker、订单/售后工具、记忆、回执、恢复、Eval 的完整分层 |
| Playwright 多平台铺货 | `qq773901406-cmd/shop-dropshipping-automation` | 8 平台发布、定时调度、失败重试与截图留证 |
| 抖音数据/事件流 | `cv-cat/DouYin_Spider` | 私信、直播互动的事件流建模（可做客服/直播场景补充） |
| LangGraph 电商工作流 | `haoqixiaowang/ecommerce-operations-agent`（Gitee） | 7 条工作流、人工审批、异步素材生成、任务恢复——与本项目最像 |
| 面向 Agent 的电商系统 | MercLink（Apache-2.0） | 「商品 API + Skill 文档」的产品化形态，可作为官方 API 通道的替代思路 |
| AI 视频流水线 | `calesthio/OpenMontage`（AGPLv3，约 44K★） | 12 pipeline / 52 tool / 500+ skill 的分阶段可恢复生产体系 |
| 视频复刻 | Hypit | 参考视频拆结构→换内容/主播/语言 |
| 多智能体短片 | ViMax | 多专家分工产出短片 |
| 浏览器/平台 MCP | `spiritEzeek/spider-mcp`、`playwright-multi-mcp` | 抖音/小红书登录、发布、多上下文并发的 MCP 封装方式 |

结论：**结论是自研骨架 + 借鉴分层**，不要 fork 上述任一项目直接改；它们的价值在于「Playwright 动作分层」和「视频流水线分阶段」两处经验。
