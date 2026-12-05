# 水文水资源监测系统

水文工程师、测站值守员和数据分析师共同管理水文测站的流量水位监测，记录水质采样数据和洪水预警，核验报汛数据后编制水资源公报。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              19个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/handover.py  应急演练器材交接看板接口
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
| 测站登记 | `station_register` | 测站档案 | 测站编号、测站名称、所在流域 |
| 水位监测 | `water_level` | 水位数据 | 关联测站、水位值、警戒水位 |
| 流量监测 | `flow_rate` | 流量数据 | 关联测站、流量值、流速 |
| 雨量监测 | `rainfall_monitor` | 雨量数据 | 关联测站、时段雨量、日雨量 |
| 水质监测 | `water_quality` | 水质数据 | 采样断面、采样深度、水温 |
| 泥沙测验 | `sediment_test` | 泥沙数据 | 关联测站、含沙量、输沙率 |
| 洪水预警 | `flood_warning` | 预警信息 | 预警编号、影响流域、预警等级 |
| 报汛电报 | `report_telegram` | 报汛档案 | 发报测站、发报时间、水情要素 |
| 仪器校准 | `instrument_calib` | 校准记录 | 仪器名称、仪器编号、校准参数 |
| 地下水监测 | `groundwater_level` | 地下水位 | 监测井号、井位坐标、地下水埋深 |
| 水资源公报 | `water_resource` | 公报档案 | 公报年份、公报范围、水资源量 |
| 水库运行 | `reservoir_oper` | 调度档案 | 水库名称、库水位、库容 |
| 流域调查 | `basin_survey` | 调查报告 | 调查流域、调查内容、地貌特征 |
| 应急演练 | `emergency_drill` | 演练记录 | 演练方案、参与单位、演练科目 |
| 资料整编 | `hydrology_archive` | 整编档案 | 整编年度、整编项目、原始数据 |
| 污染事件 | `pollution_event` | 事件档案 | 事件编号、发生河段、污染物 |
| 经费预算 | `expend_budget` | 预算台账 | 预算项目、预算年度、预算金额 |
| 公众服务 | `public_service` | 服务记录 | 服务内容、服务对象、服务方式 |
| 器材交接 | `equipment_handover` | 交接凭据 | 单据编号、单据类型、器材编号、演练环节、经费批次、出库号、时段 |

## 应急演练器材交接看板

应急演练值班交接专用，前端入口为「器材交接看板」（路由 `/handover-board`），
底层凭据走 `equipment_handover` 模块的统一资源路由，看板聚合走 `/api/handover`。

- `GET /api/handover/board`：两班共享器材占用清单、各经费批次领用/退还/实际使用/待结实际数量、
  每份回执的继续办理资格、经费预算待办。
- `POST /api/handover/refresh-budget-todos`：按看板回执把待结数量、待结款刷新回经费批次预算台账。
- `GET /api/handover/trace?出库号=CK-0615-01`：原值班员用第一次出库号查实际领用和调拨去向。
- 凭据动作仍走 `POST /api/equipment_handover/{id}/actions`：
  纸单到达、凭调拨单接手、核验回执、退未用件、办理支出。

业务规则（校验全部在 `app/services/equipment_handover.py` 内）：

1. P7 同一时段只在一个演练环节名下算作已领，同器材同时段跨环节的回执核验会被驳回；
2. 器材调拨只转移保管权，调拨单领用数量为 0，不合并两个演练的经费批次；
3. 上午纸单迟到不失效，纸单到达后原签收仍是上午已持有设备的实际保管凭据，可办 2 小时费用；
4. 接班人凭调拨单先取得接班资格，才能核验下午实际使用回执；
5. 经费支出只认看板核验通过的实际使用回执，分别登记上午已耗、下午待结款，写入对应经费批次；
6. 退回的未用物资只计入退还数量，从应结（待结）数量中剔除，不产生费用。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
