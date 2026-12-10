# Verification Log — Front Desk Role Privilege Regression

全部为真实运行的命令与原始输出（原始全文见 `evidence/run-output.txt`；JUnit 报告 `junit_front_desk.xml` 的 hostname 字段已脱敏为占位符 `pg16-5433-runner`，其余为原始内容）。环境：Windows 10 x64，Python 3.13.14（独立 venv，`pip check` 无冲突），PostgreSQL **16.9**（本机 127.0.0.1:5433 实例，本交付专用数据库 `iam_probe_3006`），FastAPI/SQLAlchemy 2/Alembic/psycopg（版本快照如下）。

## 1. 环境版本（evidence/run-output.txt 第 1-6 行）

```
=== PostgreSQL version (AC 运行环境) ===
PostgreSQL 16.9, compiled by Visual C++ build 1943, 64-bit
=== python / pytest versions ===
Python 3.13.14
pytest 9.2.0
```

## 2. 数据库迁移（Alembic）

```
$ export IAM_PROBE_DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:5433/iam_probe_3006"
$ alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_init, 0001 初始 schema：organizations / sites / employees / role_grants / probe_records。
```

## 3. 回归套件真实运行（订单点名命令形态）

```
$ pytest -q tests/test_role_front_desk.py --junitxml=junit_front_desk.xml
35 passed, 3 warnings in 0.67s
pytest rc=0
```

JUnit XML（`junit_front_desk.xml`）：`tests="35" errors="0" failures="0" skipped="0"`，逐用例名单含 23 条订单点名参数化用例（9 允许项 / 12 禁止权限码 / 2 真实接口）+ 9 条跨会所 + 数据范围 + 矩阵自检 + 跨集团边界。

## 4. 验收标准 → 证据映射

| AC | 证据 |
|---|---|
| AC1 参数化覆盖 9 允许+14 禁止全过 | JUnit XML 中 `test_allowed_permissions[...]` 9 条、`test_forbidden_codes[...]` 12 条、`test_forbidden_real_endpoints[...]` 2 条，全部 pass；矩阵逐字自检 `test_role_matrix_seed_matches_order` pass |
| AC2 禁止项 403 且 body error=permission_denied | `assert_denial_body`：status==403、`resp.json()["error"]=="permission_denied"` 精确匹配、拒绝体 keys=={"error"}（无用户数据产生）——真实接口用例同断言 |
| AC3 切会所 B 后 9 允许项全 403 | `test_cross_site_denied[*@会所B]` 9 条 pass（X-Site-Id=club-b，grant 仅在会所 A） |
| AC4 records 探针只返回会所 A 6 条 | `test_records_probe_site_scope` pass：len==6、全部 site_id==会所 A UUID、本人 3+同事 3、会所 B 不出现、软删行排除（DB 内会所 A 共 7 行含 1 条软删） |

失败信息口径：任一断言失败时输出 `[权限回归] role=front_desk permission=<权限点> expected=<期望码> actual=<实际码> body=<响应体摘要>`（`assert_status` / `assert_denial_body` 实现，订单明文要求）。
