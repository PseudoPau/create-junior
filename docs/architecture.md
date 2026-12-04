# 架构与 AI 边界

> 更新于 2026-11-29。本文先描述当前实现和边界，后半部分保留早期设计意图；设计目标不等于已经实现。

## 当前结构和数据流

```text
AI 工作台（web/studio.js） ─┐
                           ├─ FastAPI（app/main.py，workbench routers）
编辑器（web/editor.js） ────┘       │
      共用 viewport、顶部设置和模式状态 │
                                    ├─ Project / revision / store → 本地项目数据
                                    ├─ DesignRun → 参考资料、模型任务、建议或候选
                                    ├─ Proposal / 校验 → 预览 → 用户采用 → 新 revision
                                    ├─ 检查、尺寸投影、做法核对
                                    └─ 从同一 revision 导出图纸、清单和加工包
```

`app/workbench/models.py` 定义项目、板件、连接、材料等数据；`store.py` 负责本地持久化和版本；`proposals.py`、`commands.py` 等负责候选和修改；`engine.py`、`inspection.py`、`measurements.py` 和 `experience_checks.py` 提供不同层次的确定性检查；`exports.py`、`drawings.py` 等派生交付物。`run_api.py`、`design_runs.py`、`online_runs.py` 和 `reference_context.py` 管理 AI 任务、参考和运行通道。仓库库存独立于项目用量，见 `warehouse.py`。

AI 工作台和编辑器是同一项目的两种视图，不是两套独立模型。切换模式时保存工作区位置；AI 建议和候选不应静默覆盖当前设计。版本检查、候选采用和导出快照共同避免不同版本的模型与资料混用；遇到版本变化需要重新预览或处理冲突。

## 扩展时遵守的边界

1. **新增 AI 通道**：通过现有 provider / DesignRun 边界接入，继续返回结构化建议或候选；密钥不返回浏览器，不能绕过版本校验、用户采用和确定性检查。
2. **新增家具类型或几何**：先扩展数据契约、几何表达、检查和导出，再扩充编辑器；目前部分尺寸联动是六板样例专用，不是通用参数化求解器。
3. **新增检查**：结果写清适用范围、依据和无法判断的状态，不能把缺失数据当作通过。当前碰撞是有限的包围体检查；受力尚无结构求解器；舒适性是有限尺寸规则，不是安全认证。
4. **新增加工或交付格式**：从冻结的项目 revision 派生，并明确材料、连接、工艺的覆盖范围；不同来源不得各自维护一套事实。
5. **演进交互**：优先复用共享视口和工作区状态；新操作应明确预览、采用、取消及版本冲突行为。身体数据、用户库存与项目设计分别维护，不混成项目用料。

## 值得优先处理的技术债

- `web/editor.js`、`web/studio.js` 和部分 API/领域文件较大，UI 状态、数据请求和领域决策仍有耦合；按功能边界渐进拆分，并先补交互回归，不做一次性重写。
- 六板联动和部分尺寸语义依赖特定结构；扩展到曲面、复杂榫卯或其他家具前，需要稳定的几何/拓扑引用和可测试的约束机制。
- 本地 JSON、进程内在线任务和本地设置适合当前单机原型；多用户、多进程、长任务恢复和并发编辑需要重新设计存储、任务队列和权限。
- 测试覆盖不能替代真实参考识别、加工店审阅、材料参数、承载稳定性和实物制作验证；生成加工包不代表可以免除专业复核。

## 以下为早期设计记录

以下内容保留背景与方向；有关 Module 的对象草案和通用求解流程属于设计意图，应以实际代码和上述当前边界为准。

## 当前会话 Agent 实现

`DesignRuns` 保存任务状态、工作者租约和有限修正记录；`reference_context` 提供真实网页、图片和 PDF 选页；会话通过 `scripts/session_agent.py` 调用领取、读取、预览和返回工具。网页提交任务后明确等待会话，不宣称后台正在自动建模。

`Project` 是采用后的设计事实源，`DesignProposal` 是待采用修改，`DesignRun` 是过程记录。原版由 `baseline_revision` 指向不可变历史。几何修改经过统一候选校验和乐观锁，无法通过 AI 写入已验证的保型声明。纯适己建议保存在任务中，用户选择时才随实际修改写入项目。

人体档案独立保存，并在项目中保留快照。三项身体数据和姿态用于 AI 建议，不作为通用 CAD 比例求解器。模型标注与适己选择共用尺寸预览；六板结构的几何、孔位和连接联动由领域实现负责，其他结构需要 Agent 提交完整关联修改。

`exports` 在锁内捕获单一项目版本，再派生 ZIP/PDF 和清单；写入完成后才发布 manifest。历史导出不可变，导入模型总是创建新项目。详细当前边界见 [实施记录](session-agent-iteration.md)。

## 分层

```text
Web 工作台
  ↓
Workbench API（版本、参考、候选、检查、导出）
  ↓
Project Store（本地 JSON + 不可变版本 + 乐观锁）
  ↓
Design Domain（使用模块、部件、材料、加工、连接、五金、证据）
  ↓
Deterministic Engine（几何、连接、制造检查、图纸和清单）

AI Designer Orchestrator
  ├─ OpenAI-compatible provider
  ├─ Local model provider（后续）
  └─ Session handoff（人工触发，候选导入）
```

设计数据只有一个事实源：`Project`。三维模型、检查、图纸、清单和 ZIP 都从当前项目派生；AI 输出只是一份基于 `base_revision` 的 `DesignProposal`。

### Module 层

`Project.modules` 是人体工学与功能意图层，位于用户需求和物理几何之间。Module 表达使用者、姿态/动作、支撑或净空目标、约束、依据、状态以及受影响部件；`parts` 保持几何事实，`joints` 保持制造和装配事实。Module 不取代任何一层，也不能单独生成“可生产”结论。

建议的最小对象边界：

```text
Module
├─ kind：support / reach / clearance / storage / surface
├─ purpose：用户要完成的动作或使用目标
├─ anthropometry：使用者、姿态、身体条件
├─ target：宽、深、高、净空、角度等目标
├─ constraints：必须满足的范围或关系
├─ status：inferred / target / confirmed / conflict / needs_review
├─ source_ids：参考或用户依据
└─ affected_part_ids：由它驱动或需要复核的部件
```

数据流为 `参考/意图 → ModuleDraft → 用户确认 → DesignProposal(modules + parts) → 确定性检查 → 图纸与加工包`。用户修改 Module 时，提案同时更新受影响部件、孔位和连接，并使旧资料失效；用户直接修改部件时，相关 Module 进入 `needs_review`，避免双向静默覆盖。

首个 Module 只实现 CAFE CHAIR 的“坐姿支撑”，沿用现有 PUT 和 Proposal API，不急着新增 `/modules` 接口。第一阶段可先存储模块目标、关联部件和约束摘要，再逐步把公式与求解放入确定性规则层。AI 负责从参考和自然语言提取模块假设、追问和提出修改；规则层负责单位、约束、几何、版本和资料一致性。

## AI 提案协议

提案至少包含：

- `base_revision`：生成时看到的项目版本。
- `summary`：用户可读的设计理由和限制。
- `patch`：只允许写入 `EDITABLE_FIELDS` 的结构化变更。
- `assumptions`、`affected_ids`：假设与受影响对象。
- `provider`、`autonomy`：来源和边界声明。

流程是 `生成 → 字段校验 → 确定性检查 → 候选预览 → 用户接受 → 新版本`。任何版本变化都会使旧提案失效。

## 自主性边界

AI 可以自主决定支持范围内的部件拆分、参数、材料候选、连接顺序和加工方式；它必须把不可见信息标成未知，把新连接标成未确认，把不支持的几何保留为缺项。AI 不能直接写当前版本、不能把未知改成已确认、不能确认承载/安全、不能发布加工包。

产品服务承担最终门槛：版本冲突、字段契约、几何合法性、孔槽位置、连接跨件关系、加工覆盖率和发布确认。这样更换模型或供应商不会改变产品规则。

## 提供方策略

`app/workbench/ai.py` 隔离 OpenAI-compatible HTTP 接入。会话模式由 API 保存带 revision 的请求，经当前聊天处理后通过 import 返回候选；它不是一个自动运行的本地模型。显式样例入口在独立项目加载现成 CAFE CHAIR 候选，不消费用户参考。三条通道都不能自行确认或发布。`/ai/status` 只返回连接模式、模型名和字段填写布尔值，不返回密钥。

## 数据生命周期

参考资料和项目版本落在 `.data/workbench/<project-id>/`。候选单独保存，接受时由 Store 以乐观锁写入新版本；确认状态在任何设计修改后清除。导出包读取并锁定用户指定的当前版本，不读取旧候选。
