"""S2-IAM-022：内置角色 front_desk（前台接待，site 级）权限回归测试。

- 参数化覆盖 9 个允许项（期望 200）与 14 个禁止项（期望 403，其中含 2 个真实接口）
- 禁止项响应体 error 精确为 permission_denied
- X-Site-Id 切到会所 B 后全部允许项 403
- front.visitor.read 的 records 探针只返回会所 A 的 6 条（本人 3 + 同事 3，软删排除）
- 失败信息打印角色、权限点、期望与实际状态码
"""
import pytest

ROLE = "front_desk"

# 订单原文逐字：允许项（期望 200）——code 与矩阵 scope
ALLOWED = [
    ("front.visitor.read", "site"),
    ("front.visitor.write", "site"),
    ("front.checkin.write", "site"),
    ("space.booking.read", "site"),
    ("space.booking.write", "site"),
    ("event.read", "site"),
    ("crm.member.read_basic", "site"),
    ("kb.article.read", "org"),
    ("ai.assistant.use", "self"),
]

# 订单原文逐字：禁止项（期望 403）——12 个权限码
FORBIDDEN_CODES = [
    "crm.member.read",
    "crm.member.write",
    "crm.contact.read_sensitive",
    "crm.export",
    "opp.demand.read",
    "lead.prospect.read",
    "dash.site.read",
    "dash.exec.read",
    "iam.user.read",
    "iam.role.assign",
    "sys.config.manage",
    "audit.log.read",
]

# 订单原文逐字：2 个真实接口（不只是权限码探针）
FORBIDDEN_REAL_ENDPOINTS = [
    ("GET", "/api/iam/users", "iam.user.read"),
    ("POST", "/api/iam/users/{user_id}/roles", "iam.role.assign"),
]


def assert_status(response, expected, code, extra=""):
    """失败信息打印角色、权限点、期望与实际状态码（订单明文要求）。"""
    assert response.status_code == expected, (
        f"[权限回归] role={ROLE} permission={code} expected={expected} "
        f"actual={response.status_code} body={response.text[:300]} {extra}"
    ).strip()


def assert_denial_body(response):
    """AC2：响应体 error 精确为 permission_denied，且不携带任何用户数据。"""
    body = response.json()
    assert body.get("error") == "permission_denied", (
        f"[权限回归] role={ROLE} expected denial body error=permission_denied, got={body}"
    )
    assert set(body.keys()) == {"error"}, (
        f"[权限回归] role={ROLE} denial body must not carry user data, got keys={sorted(body.keys())}"
    )


# ---------------------------------------------------------------- AC1 允许项
@pytest.mark.parametrize("code,scope", ALLOWED, ids=[c for c, _ in ALLOWED])
def test_allowed_permissions(client, headers_club_a, code, scope):
    resp = client.get(f"/__probe__/{code}", headers=headers_club_a)
    assert_status(resp, 200, code)
    body = resp.json()
    assert body["ok"] is True
    assert body["code"] == code
    assert body["scope"] == scope  # 矩阵 scope 与订单标注一致（site/org/self）


# ------------------------------------------------------------ AC1+AC2 禁止项
@pytest.mark.parametrize("code", FORBIDDEN_CODES, ids=FORBIDDEN_CODES)
def test_forbidden_codes(client, headers_club_a, code):
    resp = client.get(f"/__probe__/{code}", headers=headers_club_a)
    assert_status(resp, 403, code)
    assert_denial_body(resp)


@pytest.mark.parametrize(
    "method,path,code",
    FORBIDDEN_REAL_ENDPOINTS,
    ids=["GET /api/iam/users", "POST /api/iam/users/{id}/roles"],
)
def test_forbidden_real_endpoints(client, headers_club_a, method, path, code):
    resp = client.request(method, path.format(user_id="00000000-0000-0000-0000-000000000000"),
                          headers=headers_club_a)
    assert_status(resp, 403, f"{method} {path} ({code})")
    assert_denial_body(resp)
    # 授权失败发生在 handler 副作用之前：无任何用户记录被创建或返回
    assert "users" not in resp.json() and "assigned" not in resp.json()


# -------------------------------------------------------------- AC3 跨会所
@pytest.mark.parametrize("code,scope", ALLOWED, ids=[f"{c}@会所B" for c, _ in ALLOWED])
def test_cross_site_denied(client, headers_club_b, code, scope):  # noqa: ARG001 scope 仅用于参数化可读性
    resp = client.get(f"/__probe__/{code}", headers=headers_club_b)
    assert_status(resp, 403, f"{code} (X-Site-Id=会所 B)")
    assert_denial_body(resp)


# ---------------------------------------------------------- AC4 数据范围
def test_records_probe_site_scope(client, headers_club_a, tester_id, seed_ids):
    resp = client.get("/__probe__/front.visitor.read/records", headers=headers_club_a)
    assert_status(resp, 200, "front.visitor.read/records")
    body = resp.json()
    assert body["site"] == "会所 A"  # acting site 显示名
    records = body["records"]
    # 只返回会所 A 的 6 条（本人 3 + 同事 3）
    assert len(records) == 6, (
        f"[权限回归] role={ROLE} permission=front.visitor.read/records expected=6 records "
        f"actual={len(records)}"
    )
    site_a_id = seed_ids["site_a_id"]
    assert all(r["site_id"] == site_a_id for r in records), "存在非会所 A 记录泄漏"
    assert all(r["site_id"] != seed_ids["site_b_id"] for r in records), "会所 B 的 3 条记录不应可见"
    assert sum(1 for r in records if r["created_by"] == tester_id) == 3, "本人记录应为 3 条"
    assert sum(1 for r in records if r["created_by"] != tester_id) == 3, "同事记录应为 3 条"
    # 软删排除的机制级验证：DB 中会所 A 有 1 条已软删行（共 7 行），响应只有 6 条且不含该行
    from app.db import SessionLocal
    from app.models import ProbeRecord
    from sqlalchemy import select as _select
    db = SessionLocal()
    try:
        all_a = db.scalars(_select(ProbeRecord).where(ProbeRecord.site_id == site_a_id)).all()
        soft_deleted = [r for r in all_a if r.deleted_at is not None]
        assert len(all_a) == 7 and len(soft_deleted) == 1, (
            f"种子应含会所 A 7 行（其中 1 条软删），实际 {len(all_a)}/{len(soft_deleted)}"
        )
        assert all(r["id"] != soft_deleted[0].id for r in records), "软删行泄漏进响应"
    finally:
        db.close()


# ------------------------------------------------------------ 矩阵种子自检
def test_role_matrix_seed_matches_order(client):
    """role_matrix.yml 与订单 9+14 清单逐字一致。"""
    from app.matrix import role_allowed, role_forbidden

    allowed = role_allowed(ROLE)
    assert sorted(allowed.keys()) == sorted(c for c, _ in ALLOWED)
    scopes = {c: s for c, s in ALLOWED}
    assert allowed == scopes
    assert sorted(role_forbidden(ROLE)) == sorted(FORBIDDEN_CODES)


# ---------------------------------------------------- 跨集团 site code 边界
def test_cross_org_site_denied(client, tester_id, seed_ids):
    """acting site 属于另一集团时一律 403（org 边界，订单种子不含第二集团，
    本用例临时构造并在结束时清理）。"""
    from app.db import SessionLocal
    from app.models import Organization, Site
    from sqlalchemy import delete as _delete

    db = SessionLocal()
    try:
        other_org = Organization(name="另一集团（边界测试用，虚构）")
        db.add(other_org)
        db.flush()
        foreign_site = Site(org_id=other_org.id, name="外部会所（边界测试用，虚构）", code="site-outside-org")
        db.add(foreign_site)
        db.commit()
        try:
            resp = client.get(
                "/__probe__/front.visitor.read",
                headers={"Authorization": f"Bearer {tester_id}", "X-Site-Id": "site-outside-org"},
            )
            assert_status(resp, 403, "front.visitor.read (X-Site-Id=跨集团 site code)")
            assert_denial_body(resp)
        finally:
            db.execute(_delete(Site).where(Site.id == foreign_site.id))
            db.execute(_delete(Organization).where(Organization.id == other_org.id))
            db.commit()
    finally:
        db.close()
