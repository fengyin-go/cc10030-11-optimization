# 航次编排协作台

航运调度员、船长和港口代理共同编排航线、分配船舶、登记货物并跟踪每个航次的装载与到港状态。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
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
| 船舶档案 | `vessel` | 船舶 | 船名、总吨位、载重吨 |
| 航线编排 | `route` | 航线 | 起运港、目的港、经停港口 |
| 航次编排 | `voyage` | 航次 | 船舶编号、航线编号、计划离港 |
| 货物登记 | `cargo` | 货物 | 货物品名、托运方、件数 |
| 船员排班 | `crew_shift` | 排班单 | 船员姓名、岗位、上班/下班时刻、上船日期 |
| 船员证书 | `crew_cert` | 证书记录 | 船员姓名、证书类型、适用岗位、证书编号、有效期至 |
| 排班核验回执 | `shift_receipt` | 核验回执 | 覆盖区间、未覆盖缺口、证据证书、班段核验结果 |
| 班段交接 | `shift_handover` | 交接记录 | 关联回执、班段、接手人、证据快照 |
| 燃料记录 | `fuel_log` | 燃料记录 | 船舶编号、加油港口、燃料类型 |
| 港口挂靠 | `port_call` | 挂靠记录 | 航次编号、挂靠港口、预计到港 |
| 箱号登记 | `container` | 集装箱 | 箱号、箱型尺寸、封条编号 |
| 气象预警 | `weather_alert` | 预警通知 | 预警海域、预警类型、预警等级 |
| 事故记录 | `accident_log` | 事故记录 | 发生时间、发生海域、涉事船舶 |
| 船舶检验 | `inspection` | 检验记录 | 船舶编号、检验类型、检验机构 |
| 通关申报 | `clearance` | 申报单 | 航次编号、申报类型、申报港口 |
| 租船合约 | `charter` | 合约单 | 租用船舶、承租方、日租金 |
| 泊位安排 | `berth` | 泊位安排 | 港口名称、泊位编号、靠泊船舶 |
| 舱单编制 | `manifest` | 舱单 | 航次编号、货物清单、托运方汇总 |
| 航海日志 | `voyage_log` | 日志条目 | 航次编号、记录时刻、船位经纬度 |
| 船舶保养 | `maintenance` | 保养记录 | 船舶编号、保养项目、保养周期 |
| 调度指令 | `dispatch_note` | 指令单 | 接收船舶、指令内容、发出时间 |
| 费率核算 | `tariff` | 费率单 | 服务项目、计费单位、标准费率 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，用于承载真实业务差异并维持36题位容量。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 船员证书与排班交接规则

- **按实际覆盖区间核验，不再全天覆盖**：证书只在 `[签发日期, 有效期至)` 区间内、
  且「适用岗位」与当班岗位一致、状态为「已核验」时才作为有效证据。旧证 15 日 12:00
  到期只覆盖上午班段，多张证书可拼接覆盖；没有任何有效证据覆盖的时段不能正式确认排班。
- **排班核验回执**：确认排班（或手工补签）时按当前证书状态签发回执，逐班段（上午/下午/
  整班）写明覆盖区间、缺口、证据证书与下午最早可接续时刻。回执每次查看都按证书现状重算。
- **交接必须关联回执**：`POST /api/crew-shift/handovers` 须带 `receipt_id` 与
  `segment_label`；交接瞬间重新校验证据有效性，证据被撤销/到期的未办班段不能凭旧回执交接。
  整班交接须填写接手人并核验其本人证书覆盖整个窗口。
- **误核撤销**：`crew_cert` 新增「撤销核验」动作（已核验 → 已撤销）。撤销后尚未办理的
  班段即时拦截；已完成的交接作为历史记录保留，可凭固化的「证据快照」对旧证复查。
- 前端「排班交接核验」页面（`/crew_shift/handover`）由 `HandoverView.vue` 承载，
  通用工作台对 `crew_cert` / `crew_shift` 自动展示新字段与「撤销核验」动作。

领域：应用开发
子方向：web前端/全栈开发
