# 农田托管调度台

农技员编排托管田块、分配农机与作业时序，各方签收农事后按统一作业计划执行。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 田块登记 | `field` | 田块 | 田块编号、面积亩、土壤类型 |
| 农时编排 | `season` | 农时 | 农时名称、起止日期、作物类型 |
| 农机调度 | `machine` | 农机 | 农机编号、农机类型、驾驶员 |
| 作业通知 | `task` | 作业单 | 作业日期、作业类型、田块编号 |
| 耕耘记录 | `tillage` | 耕耘记录 | 作业日期、耕地深度、旋耕次数 |
| 播种记录 | `seed` | 播种记录 | 播种日期、种子品种、播种量斤 |
| 灌溉安排 | `irrigate` | 灌溉安排 | 灌溉日期、灌溉方式、水量方 |
| 施肥记录 | `fertilize` | 施肥记录 | 施肥日期、肥料种类、用量公斤 |
| 植保记录 | `pesticide` | 植保记录 | 施药日期、药剂名称、用量毫升 |
| 收获安排 | `harvest` | 收获安排 | 收获日期、预计产量、收割方式 |
| 烘干批次 | `drying` | 烘干批次 | 批次编号、进粮日期、水分率 |
| 仓储记录 | `storage` | 仓储记录 | 入库日期、仓号柜号、入库重量 |
| 品质检测 | `quality` | 品质检测 | 检测日期、样本编号、检测项目 |
| 变更签收 | `change` | 变更单 | 变更事项、影响田块、生效日期 |
| 田管进度 | `progress` | 田管进度 | 田块编号、当前阶段、完成率 |
| 农事笔记 | `note` | 农事笔记 | 记录日期、田块编号、沟编号、起止米、观察内容、可实作证据 |
| 施工班组 | `crew` | 施工班组 | 班组编号、班组名称、耕耘施工权限、适用田块 |
| 耕耘处置联 | `disposal` | 耕耘处置联 | 来源笔记、沟编号、起止米、指派班组、状态、实测米数 |
| 农技交接 | `handover` | 交接单 | 交出人员、接班农技、遗留事项 |
| 季末计划 | `seasonplan` | 季末计划 | 季度名称、耕种方案、植保方案 |
| 产量记录 | `cropyield` | 产量记录 | 田块编号、实收产量、亩产公斤 |
| 测土配方 | `soil` | 测土配方 | 采样日期、氮含量、磷含量 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 积水观察 → 耕耘处置联 → 耕耘记录 链路

农事笔记按田块沟段（`沟编号` + `起始米`/`截止米`）记录积水观察，处置联把观察、
班组和现场丈量串成一条可追溯的现场处置链：

1. **签出**：`POST /api/disposal/issue` 从某笔笔记标注的沟段签出处置联，指定的班组
   必须在「施工班组」中具 `耕耘施工权限` 且未停用。
2. **同沟段防重派**：同一条沟上未完结（待受领/施工中）的联之间按半开区间 `[起, 止)`
   判重叠；整段相交时拒绝签出，并返回 `conflicts`（含相交米数）和 `free_segments`
   （无争议、可独立施工的分段）。米桩分界、仅端点相接（如 0-8 与 8-12）不算冲突。
3. **受领入口**：`GET /api/disposal/claim-entry/{note_id}` 回到某笔笔记，查看它被哪张
   已有待办联影响、还剩哪些无争议分段。
4. **班组受领/完工**：`POST /api/disposal/{id}/accept`、`/complete` 仅持联班组可操作；
   完工必须提交实测米数与可实作证据，系统自动回填一条与原观察关联的耕耘记录。
5. **断线重复提交**：已完工联再次提交只追加一条「重复提交完工」事件，原实测位置与时间
   保留，不重复生成耕耘记录、不删除历史。
6. **耕耘台**：`POST /api/disposal/crew-board` 班组只能实办自己持有的联，其他班组的联
   仅可查看进度。
7. **重合观察归并**：`GET /api/disposal/merged-observations` 同田同沟的多笔观察各自保留，
   按记录时间与可实作证据逐笔查证，并给出归并区间。

通用资源入口 `POST /api/disposal` 内部同样走签出规则，无法绕过权限与重叠校验；
通用动作接口不接受处置联的任何动作，状态机只能由上述专用接口推进。

### 后端测试

```bash
cd backend
WORKBENCH_DB=/tmp/wb-test/test.sqlite3 .venv/bin/python -I -m unittest discover -s tests -v
```

`tests/test_disposal_flow.py` 复演东沟两笔观察（0-8 与 6-12，相交 2 米、其余 4 米
可独立施工）的完整场景，共 18 个用例，覆盖权限、重叠拦截、分段、持联校验、完工回填、
幂等留痕、跨沟隔离与观察归并。
