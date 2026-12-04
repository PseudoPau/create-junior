# 当前架构

`Project` 是设计数据的事实来源，包含参考证据、使用模块、材料、零件、制造连接与可选机构。候选预览不会覆盖当前设计；采用时校验版本，写入新的不可变快照。旧版本可恢复为新版本。

- `app/main.py`：本地 FastAPI 服务，读取本机项目和可选 AI 设置。
- `app/public.py`：公开版，接收浏览器快照，在请求独立的临时目录中执行允许的领域操作，再返回快照；不共享用户数据、不连接在线 AI。
- `app/workbench/models.py`：有界 Pydantic 数据协议，拒绝未知字段和非有限数值。
- `app/workbench/store.py`：原子写入、版本快照与乐观锁。
- `app/workbench/proposals.py`：AI / 会话候选与检查；不能自行确认制造或承载安全。
- `app/workbench/engine.py`、`exports.py`：从单一设计版本派生检查、图纸、用料与交付文件。
- `app/workbench/kinematics.py`：平面转轴 / 销槽闭环求解；`folding_chair.py` 生成可编辑的参考构造。
- `web/viewport.js`：Three.js 几何视口；`web/kinematics.js` 计算即时运动投影，保存时仍由服务端协议校验。
- `web/workbench-client.js`：公开版浏览器 IndexedDB 与请求快照同步。

制造连接 `joints` 与运动约束 `mechanism` 独立。机构姿态是从展开基准派生的视图，不写回加工几何。详见 [机构说明](mechanisms.md)。

AI 提出候选，系统检查约束，人决定是否采用。公开版仅提供明确标注的案例预设；本地在线 AI 的效果取决于参考与配置，未实测的结构不能被包装为制造验证。
