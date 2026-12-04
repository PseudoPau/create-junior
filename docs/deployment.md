# 公开体验与本地运行

GitHub Pages 提供介绍、两种案例入口和同版源码 ZIP；完整体验由 Vercel 上的 FastAPI 应用提供。浏览器中的项目快照随操作发送到服务端的独立临时目录，同一套领域规则完成修改、检查和导出，返回后临时目录即删除。项目、仓库和身体数据保存在当前浏览器 IndexedDB；更换浏览器或清除站点数据不会保留这些资料。

公开版只开放样例和确定性编辑，不接在线 AI、不提供 AI 配置和远程参考读取，也不读取本地项目或密钥。适己建议明确标为案例预设。线上 PDF 由当前版本的 SVG 图纸生成；本地版继续提供 Chromium 打印排版。

## 构建工作台

```bash
uv sync --extra dev --extra public
npm ci
npm run build
uv run python scripts/prepare_release.py
```

`public/` 是压缩分块后的前端，`.release/` 是上传目录，只包含程序、案例、构建资源和公开部署配置。不要将项目根目录的 `.env`、`.data` 或个人资料上传到托管服务。使用 Vercel 免费计划，从 `.release/` 发布；无需 AI 密钥或付费数据库。`deployment/` 保存部署依赖和 HTTP 响应头配置。

## 构建 Pages

```bash
JUNIOR_APP_URL=https://你的工作台域名 python scripts/build_pages.py
```

输出在 `demo/out/`。路径全部相对，适用于 `/create-junior/` 项目站点；工作台通过 iframe 打开，也可独立打开。GitHub Pages 的发布源设为 GitHub Actions，`main` 推送触发 `.github/workflows/pages.yml`。工作台域名如改变，同时更新仓库变量 `JUNIOR_APP_URL`。

源码 ZIP 使用明确目录清单，排除密钥、本机数据、依赖、构建缓存及个人决策/开发日志。在线页面提供的是源码运行方式；独立 macOS 安装包尚未发布。

## 验证

```bash
uv run pytest -q
# 使用隔离数据目录启动本地服务后：
CREATE_JUNIOR_VERIFY_BASE=http://127.0.0.1:8031 uv run python scripts/verify_performance.py
# 构建并启动 app.public:app 后：
CREATE_JUNIOR_VERIFY_BASE=http://127.0.0.1:8032 uv run python scripts/verify_public_demo.py
```

性能脚本检查静止时停止渲染、相同模型复用和选择反馈；公开版验证重点是部分采用、模式切换、编辑、刷新恢复与实际下载。发布完成后再从真实 Pages 页面走查 iframe、独立打开和源码 ZIP。
