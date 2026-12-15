# Junior

**把喜欢的东西，做成适合自己的版本。**

面向家具 DIY 爱好者的 AI 设计交付工具。从已有设计、参考图片或手绘草图出发，按个人需求调整尺寸、材料与构造，获得相应的加工图纸与采购清单。项目探索以 AI、领域知识与确定性软件系统协同，实现低成本非标设计的标准化交付。

*AI-assisted design-to-fabrication for furniture DIY and customization.*

**[项目主页 · 产品研究与复盘](https://pseudopau.github.io/create-junior/)** · [在线工作台](https://junior-workbench.vercel.app/) · [文档](docs/README.md) · [反馈](https://github.com/PseudoPau/create-junior/issues) · [Atlas](https://pseudopau.github.io/Atlas/)

## 产品成果

- 同一 IKEA PS 2026 折叠椅设计任务中，Junior 相较通用 AI 的人工介入次数从 42 次降至 8 次（约 81%，作者确认的单案例复盘）。
- 将用户必经的 16 项专业任务收敛为四个交付阶段，自主编辑按需进入；这不是实测点击次数或耗时。
- 发布可编辑的公开工作台，支持三个家具案例；CAFE CHAIR 支持加工图纸、清单和装配资料输出。

- 私域发布 15 天获得 20 名真实用户；全部完成体验案例，约四分之一完成自由探索中的加工图纸生成，2 名进入实际加工与 DIY。
- 用户反馈支持四阶段工作流，同时揭示几何与榫卯能力缺口及轻量 DCC 插件需求。本轮未推进真实付费。

[实验与验证](docs/evaluation.md)记录对照口径、用户反馈、产品判断与 Token 成本估算。

## 在线体验

| 案例 | 可以体验 |
| --- | --- |
| [CAFE CHAIR](https://junior-workbench.vercel.app/?sample=cafe-chair&ready=1) | 参考复原样例、适己建议、候选预览与采用、部件编辑、PDF / ZIP 加工资料 |
| [Studio Chair](https://junior-workbench.vercel.app/editor?sample=studio-chair) | 三维视口、选择与部件编辑 |
| [IKEA PS 2026](https://junior-workbench.vercel.app/editor?sample=ps2026-folding) | 平面转轴与销槽联动、折叠进度、尺寸与限位调整、版本保存 |

公开版使用预置案例和确定性规则，无需模型密钥；处理新参考请使用本地 AI 或会话 Agent。在线项目保存在当前浏览器，可通过设置导出备份。

## 产品架构

**Golden Path：提供参考 → 描述需求 → 确认方案 → 获取加工资料。**

- AI 与领域知识：理解参考、构件、连接及用户要求，生成结构化设计候选。
- 共享设计状态：几何、材料、连接与约束由同一 Project 管理，候选经检查和用户采用后写入新版本。
- 确定性系统：尺寸联动、几何检查、算量、图纸与清单从同一设计版本派生；三维编辑按需进入。

当前聚焦平直板件、型材、有限连接方式及平面转轴 / 销槽机构。详细架构、机构支持范围及工程验证见 [技术文档](docs/architecture.md)、[机构说明](docs/mechanisms.md) 和 [实验记录](docs/evaluation.md)。

## 本地运行

需要 Python 3.12+、[uv](https://docs.astral.sh/uv/) 和支持 WebGL 的现代浏览器。

```bash
uv sync --extra dev --extra public
uv run python -m playwright install chromium
# 首次配置时执行；已有 .env 请保留
cp .env.example .env
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

打开 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)。预置案例无需 AI 密钥。模型配置见 [.env.example](.env.example)，会话协作见 [Agent 使用说明](docs/session-agent.md)。本地数据默认写入 `.data/`，可通过 `CREATE_JUNIOR_DATA_DIR` 指定其他目录；密钥与本地数据不提交。

## 开发与验证

前端构建需要 Node.js 22+。

```bash
uv run pytest -q
npm ci
npm run build
uv run python scripts/prepare_release.py
```

工作台使用 Python / FastAPI、Pydantic 和 Three.js。构建生成 `public/`，发布目录为 `.release/`。浏览器验收、发布方式及安全检查见 [部署与验证](docs/deployment.md)。

## 仓库导航

| 目录 | 职责 |
| --- | --- |
| [app/](app/) | 本地与公开服务、领域模型、AI 候选、编辑规则、机构、交付 |
| [web/](web/) | 三维工作台与交互 |
| [examples/](examples/) | 结构化案例与回归测试输入 |
| [tests/](tests/) / [scripts/](scripts/) | 测试、验收、构建与发布 |
| [deployment/](deployment/) / [assets/](assets/) | 发布配置与运行资源 |
| [docs/](docs/) | 架构、实验、使用与维护 |

`main` 维护产品源码；[`gh-pages`](https://github.com/PseudoPau/create-junior/tree/gh-pages) 独立维护项目主页。历史过程稿与验收产物保留在[归档分支](https://github.com/PseudoPau/create-junior/tree/codex/archive-before-release-cleanup-20261204)和 Git 历史中。
