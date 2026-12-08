# Making Junior. — Editorial

`gh-pages` 只维护项目展示页，`main` 维护完整工作台。

线上入口：https://pseudopau.github.io/create-junior/

GitHub Pages 发布源固定为 **Deploy from a branch → gh-pages → / (root)**。保留 `.nojekyll`。产品主分支不再包含旧 Pages 发布器，避免覆盖此页。

## 修改页面

优先使用已有的 `gh-pages` worktree；不要切换正在开发的产品目录，不要丢弃未提交修改。首次创建独立目录：

```sh
git fetch origin
git worktree add ../create-junior-editorial gh-pages
```

在展示页目录中：

```sh
git pull --ff-only origin gh-pages
# index.html：确认过的文章、图版与链接
# media.css / page.js：图版样式与交互
# media/：真实截图及来源说明
python3 -m http.server 8041
# 验收桌面 / 手机、章节锚点、番外、截图切换和真实工作台
git add index.html media.css page.js media README.md
git commit -m "docs: update Junior editorial page"
git push origin gh-pages
```

图 00 按需加载 https://junior-workbench.vercel.app 的真实公开工作台，默认打开 `?new=1`，从“选择打开示例”开始；忽略上次项目的自动恢复，保留浏览器中已有项目数据。访客选择 CAFE CHAIR 等案例后进入对应流程，折叠与滑动保留为其他选项。折叠、滑动、参数编辑和保存属于工作台能力；页面截图是入口海报，不伪装为在线 AI 结果。工作台源码修改后，需从 `main` 另行构建发布 Vercel。

图 03.1 是 CAFE CHAIR 的实际流程截图；图 04.1 区分静态加工链路与新增折叠机构。截图来源与能力边界见 `media/README.md`。历史文档链接使用固定提交，避免主分支清理后失效。

保留确认过的五章正文与 Editorial 视觉系统。机构为公开资料近似重建，未验证碰撞、锁止、承载和制造公差，不得包装成实物制造结果。勿提交本机数据、密钥和私人笔记。
