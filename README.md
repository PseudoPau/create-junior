# CreateJunior

把喜欢的东西，做成适合自己的版本。

以家具为起点的物品再创作工作台：从参考形成方案，按身体与场景调整，在三维编辑器中检查，再准备图纸与清单。

[项目介绍](https://pseudopau.github.io/create-junior/) · [CAFE CHAIR · AI 工作台](https://junior-workbench.vercel.app/?sample=cafe-chair&ready=1) · [折叠椅机构体验](https://junior-workbench.vercel.app/editor?sample=ps2026-folding) · [反馈](https://github.com/PseudoPau/create-junior/issues) · [Atlas](https://pseudopau.github.io/Atlas/)

## 最终交付与推进顺序

目标是把“参考复原 → 适己调整 → 三维复核 → 同版图纸与清单”连成可编辑、可追溯的工作流。AI 提出候选，人预览并采用；模型、检查、版本和加工资料来自同一份设计。当前公开案例已经上线，通用参考复原与真实制造效果仍需逐案验证。

下一步优先用独立真实参考检验复原质量、身体尺寸调整和关联部件联动，补齐缺失测量与做法依据，再验证实际制作。保留当前平面转轴 / 销槽机构范围；扩展案例不能被描述为已具备任意家具或任意机构复原能力。公开演示与本地 AI 接入继续分别说明。

## 可以体验什么

- **CAFE CHAIR**：预置案例、适己建议、候选预览与采用、部件编辑、检查和 PDF / ZIP 加工资料。
- **Studio Chair**：三维选择、旋转视角与部件编辑。
- **IKEA PS 2026 折叠椅**：座面转动、后架转动和横销槽内滑动的联动；拖动折叠进度、播放、修改座宽 / 座深 / 座高、编辑运动限位、保存姿态与版本。

在线版使用预置案例与确定性规则，无需模型密钥；不会分析新参考或调用在线 AI。项目存于当前浏览器，清除站点数据会丢失项目，请通过设置导出备份。本地版可配置 AI 提出候选，经预览、检查与采用后才写入项目。

折叠椅根据 [IKEA 官方资料](https://www.ikea.com/us/en/p/ikea-ps-2026-folding-chair-birch-blue-black-red-10617894/)近似重建，轴距、槽长与五金未实测。目前支持平面转轴 / 销槽闭环运动，不支持任意机构自动求解；碰撞、锁止、承载和制造公差尚未验证，因此该案例不提供制造交付包。其他案例的图纸与清单同样不能代替实物和专业工艺核验。

## 本地运行

需要 Python 3.12+、[uv](https://docs.astral.sh/uv/) 和支持 WebGL 的现代浏览器。

```bash
uv sync --extra dev --extra public
uv run python -m playwright install chromium
# 首次配置时执行；已有 .env 请保留
cp .env.example .env
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --env-file .env
```

打开 [本地工作台](http://127.0.0.1:8000/)。案例体验不需要 AI 密钥。数据默认保存在 `.data/`；可用 `CREATE_JUNIOR_DATA_DIR` 指向其他本机目录。AI 服务设置见 [.env.example](.env.example)；`.env`、`.data/` 和本机笔记均不进入公开仓库。

## 开发与验证

```bash
uv run pytest -q
npm ci
npm run build
uv run python scripts/prepare_release.py
```

构建生成 `public/`，发布目录为 `.release/`。浏览器验收脚本：`scripts/verify_motion.py` 检查真实拖动、联动、参数编辑、版本恢复和制造门槛；`scripts/verify_public_demo.py` 检查公开案例、编辑与下载。运行方式见 [部署与验证](docs/deployment.md)。

## 文档入口

[当前架构](docs/architecture.md) · [机构与制造边界](docs/mechanisms.md) · [本地会话 Agent](docs/session-agent.md) · [部署与验收](docs/deployment.md)。会话任务需要当前聊天实际领取处理，网页不会自动唤醒 Agent；在线预置案例也不代表已分析新参考。

## 仓库与维护

| 位置 | 内容 |
| --- | --- |
| `app/` | FastAPI、项目与版本、AI 候选、几何检查、机构求解和资料生成 |
| `web/` | 三维工作台源码与本地前端依赖 |
| `examples/` | 运行与回归测试使用的结构化案例 |
| `tests/` / `scripts/` | 自动测试、构建、发布和验收工具 |
| `deployment/` / `assets/` | Vercel 配置和运行资源 |
| `docs/` | 当前架构、机构边界、部署和使用说明 |

`main` 维护工作台，`gh-pages` 独立维护 Editorial 展示页，发布源为 `gh-pages / (root)`。修改展示页请使用独立 worktree，避免切换正在开发的产品目录，详见 [维护说明](docs/deployment.md)。

主分支只保留当前成品所需内容。过程稿、旧页面和历史验收产物保存在 [清理前归档分支](https://github.com/PseudoPau/create-junior/tree/codex/archive-before-release-cleanup-20261204)及 Git 提交历史中。
