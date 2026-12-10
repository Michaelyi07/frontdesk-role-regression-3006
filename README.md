# Front Desk Role Privilege Regression（S2-IAM-022 回归测试套件）

内置角色 `front_desk`（前台接待，site 级）权限回归测试：23 条参数化用例（9 允许项期望 200 / 14 禁止项期望 403），覆盖权限码探针路由与 2 个真实 IAM 接口；含跨会所 403 场景与数据范围断言。

All data fictional; no real personal or enterprise information; no client name.

## Delivery & verification guide

- 被测应用：`app/`（FastAPI 最小实现：require_permission 依赖 + 探针路由 + role_matrix.yml 种子 + 真实 IAM 受保护接口）；订单约定相关代码尚未合并时按本单矩阵用 fixture 构造——本仓库即该 fixture 构造的完整可运行载体。
- 运行环境：PostgreSQL 16（真实运行，非 SQLite 兜底）。连接串经环境变量 `IAM_PROBE_DATABASE_URL` 注入（配置与密钥只从环境变量读取）。
- 运行步骤：

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
export IAM_PROBE_DATABASE_URL="postgresql+psycopg://<user>@<host>:<port>/<database>"
alembic upgrade head          # 初始 schema（alembic/versions/0001_init.py）
pytest -q tests/test_role_front_desk.py --junitxml=junit_front_desk.xml
```

- 验证记录（真实命令+原始输出+环境版本）：`verification_log.md` 与 `evidence/run-output.txt`；JUnit 报告：`junit_front_desk.xml`（hostname 字段已脱敏为占位符，其余为原始输出）。
- 用例清单：见下方「用例清单」节；逐条对应订单 9+14 清单与 4 条验收标准。

## What is inside

| Path | Content |
|---|---|
| `test_role_front_desk.py`（tests/） | 权限回归主套件：34 条测试（含 23 条订单点名的参数化用例 + 跨会所 9 条 + 数据范围 1 条 + 矩阵种子自检 1 条） |
| `role_matrix.yml` | 角色矩阵种子：front_desk 允许 9 项（scope site/org/self）+ 禁止 12 项，与订单清单逐字一致 |
| `app/permissions.py` | require_permission 依赖与共享判定核心（拒绝体精确 `{"error": "permission_denied"}`） |
| `app/main.py` | 探针路由 `/__probe__/{code}`、`/__probe__/{code}/records`；真实接口 `GET /api/iam/users`、`POST /api/iam/users/{id}/roles` |
| `app/models.py` + `alembic/versions/0001_init.py` | 业务表统一列 id(UUID)/org_id/site_id/created_at/created_by/updated_at/deleted_at（软删除） |
| `app/seed.py` | 测试数据 fixtures：虚构集团 1 个、会所 A 与 B、前台测试员（虚构）仅在会所 A 拥有 front_desk、probe_records 会所 A 本人 3 + 同事 3 + 会所 B 3（另有会所 A 软删 1 条用于验证排除） |
| `junit_front_desk.xml` | JUnit XML 测试报告（35 tests, 0 failures） |
| `evidence/run-output.txt` | 真实运行原始输出（PG16 版本 + 迁移 + pytest 全绿） |

## 用例清单（订单验收逐条对照）

| # | 用例（pytest id） | 期望 | 对应 AC |
|---|---|---|---|
| 1-9 | `test_allowed_permissions[front.visitor.read / front.visitor.write / front.checkin.write / space.booking.read / space.booking.write / event.read / crm.member.read_basic / kb.article.read / ai.assistant.use]` | 200（scope 断言 site/org/self） | AC1 |
| 10-21 | `test_forbidden_codes[crm.member.read / crm.member.write / crm.contact.read_sensitive / crm.export / opp.demand.read / lead.prospect.read / dash.site.read / dash.exec.read / iam.user.read / iam.role.assign / sys.config.manage / audit.log.read]` | 403 且 body `{"error":"permission_denied"}` | AC1+AC2 |
| 22-23 | `test_forbidden_real_endpoints[GET /api/iam/users]`、`[POST /api/iam/users/{id}/roles]` | 403 + 精确拒绝体（无用户数据产生） | AC1+AC2 |
| 24-32 | `test_cross_site_denied[*@会所B]`（X-Site-Id=club-b，9 条允许项） | 403 | AC3 |
| 33 | `test_records_probe_site_scope` | records 仅会所 A 6 条（本人 3+同事 3，会所 B 不出现；软删排除经 DB 层验证：会所 A 共 7 行含 1 条软删，响应 6 条不含软删行） | AC4 |
| 34 | `test_role_matrix_seed_matches_order` | role_matrix.yml 与订单 9+14 清单逐字一致 | AC1 前提 |
| 35 | `test_cross_org_site_denied` | acting site 属于另一集团时 403（org 边界；临时数据用后即清） | 边界加固 |

支撑件：`tests/conftest.py`（client/身份头/幂等种子 fixtures）。

失败信息统一由 `assert_status` 打印：角色（front_desk）、权限点、期望与实际状态码、响应体摘要（订单明文要求）。

## 集成点（stub 对接点）

| 依赖 | 当前实现 | 替换点 |
|---|---|---|
| 真实认证层（employee 身份） | mock：`Authorization: Bearer <employee_id>` 直接解析 employees 表 | 对接真实认证工单的 token/session 后，在 `app/permissions.py authorize()` 的身份解析段单点替换 |
| require_permission / 角色矩阵合并版 | 本仓库 fixture 构造（role_matrix.yml + role_grants 表） | 平台代码合并后，测试仅换 `app` 包导入（app 包即本单契约面：路由与响应体形状） |
| 探针路由 | `app/main.py` 按订单路径实现 | 合并后由平台路由替代；测试参数化的权限码清单不变 |
| X-Site-Id 头 | ASCII site code（club-a/club-b），显示名（会所 A/会所 B）存 sites.name | 与平台站点标识口径对齐时改 `authorize()` 的 site 解析段一处 |

## 口径说明

- X-Site-Id 取 ASCII site code：HTTP 头值不允许非 ASCII 字符，会所显示名（会所 A / 会所 B）存 sites.name 并在探针响应中返回；这是对订单「X-Site-Id 切到会所 B」的实现层选择。
- AC3 判定核心：角色授予（role_grants）按 acting site 校验——员工只在会所 A 有 front_desk grant，故切换到会所 B 后 org/self scope 的允许项同样 403（角色激活随会所切换失效，不是数据范围放宽）。
- AC2「授权失败发生在 handler 副作用之前」：拒绝由异常处理器输出，路由 handler 永不执行；真实接口用例额外断言拒绝体 keys=={"error"}（无任何用户记录字段）。
- 软删：probe_records 含会所 A 1 条已软删行（数据库共 A 区 7 行），records 探针过滤 deleted_at IS NULL，故 AC4 断言恰好 6 条。
- `pytest.ini` 已配 `pythonpath = .`（CI 无 cwd 上下文也可收集）。
- id 列采用 String(36) 存 UUID 文本（跨库可移植；SQLAlchemy 2 typed 映射）。
- organizations/sites 为参考表，统一列中的 created_by/deleted_at 仅业务表（employees/role_grants/probe_records）强制携带。
- 金额类字段本单不涉及；不做 IAM 实现工作（仅受保护的最小真实接口），不含真实个人信息。

## Running（见顶部 Delivery & verification guide）

验证记录见 `verification_log.md`。
