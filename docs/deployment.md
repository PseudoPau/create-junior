# 部署、验证与维护

工作台：[junior-workbench.vercel.app](https://junior-workbench.vercel.app/)。展示页：[pseudopau.github.io/create-junior](https://pseudopau.github.io/create-junior/)。

## 工作台：main → Vercel

```bash
uv sync --extra dev --extra public
npm ci
npm run build
uv run python scripts/prepare_release.py
cd .release
vercel deploy --prod --yes --archive=tgz
```

`public/` 和 `.release/` 均为忽略的构建产物。发布清单只包含应用、JSON 案例、前端和字体等运行资源，排除本地数据和配置，并检查本机密钥是否误入产物。不要从项目根目录直接上传全部文件。

`deployment/vercel.json` 保留 `/editor` 静态入口、资源缓存和 CSP。允许由 `https://pseudopau.github.io` 嵌入工作台；其他来源的 iframe 会被浏览器拒绝。公开版不需要在线模型、付费数据库或本机秘密。

## 展示页：gh-pages → GitHub Pages

仓库 Settings → Pages 使用 **Deploy from a branch / gh-pages / (root)**。`main` 不发布 Pages，避免覆盖已确认的 Editorial 页面。

在已有产品目录查看 `git status`、`git worktree list`，优先复用已有展示页 worktree。没有时创建独立目录，先确认目标目录不存在：

```bash
git fetch origin
git worktree add ../create-junior-editorial gh-pages
```

在展示页目录修改 `index.html`、`media.css`、`page.js` 与 `media/`，本地预览后提交并推送 `gh-pages`。保留 `.nojekyll`。不要在工作台开发目录切换分支或丢弃未提交修改。

工作台能力变化需单独构建并发布 Vercel；展示页改文案或图版不需要重新部署工作台。页面中的实际体验依赖 Vercel 在线状态，截图只是入口海报。

## 验证

```bash
uv run pytest -q
# 源码服务可用于本地工作台；公开版请先 npm run build
uv run uvicorn app.public:app --host 127.0.0.1 --port 8032
# 在另一个终端执行
CREATE_JUNIOR_VERIFY_BASE=http://127.0.0.1:8032 uv run python scripts/verify_motion.py
CREATE_JUNIOR_VERIFY_BASE=http://127.0.0.1:8032 CREATE_JUNIOR_BROWSER_CHANNEL=chrome uv run python scripts/verify_public_demo.py
```

机构脚本使用已安装的 Chrome；其他浏览器验收按脚本环境变量选择。`CREATE_JUNIOR_QA_DIR` 可指定截图与下载输出目录。发布后将验证地址换为真实工作台域名，并从真实 Pages 页面验收嵌入、移动布局与链接。

## 历史资料

[清理前归档分支](https://github.com/PseudoPau/create-junior/tree/codex/archive-before-release-cleanup-20261204)保留旧过程文档、旧页面和历史验收图片 / PDF / ZIP。新主分支不重复存放生成文件；源码、测试和必要案例继续维护。
