"""FastAPI 应用：探针路由 + 真实 IAM 受保护接口。

- GET  /__probe__/{code}               权限探针（期望 200/403）
- GET  /__probe__/{code}/records       数据范围探针（front.visitor.read 返回会所内记录）
- GET  /api/iam/users                  真实接口：iam.user.read 保护
- POST /api/iam/users/{user_id}/roles  真实接口：iam.role.assign 保护
拒绝一律 {"error": "permission_denied"}，发生在 handler 副作用之前。
"""
from fastapi import Depends, FastAPI, Request
from sqlalchemy import select

from .db import get_session
from .models import ProbeRecord
from .permissions import (
    PermissionDenied,
    permission_denied_response,
    probe_guard,
    require_permission,
)
from .seed import ensure_seed_data

app = FastAPI(title="IAM Probe Harness (S2-IAM-022 regression harness, fictional data)")


@app.exception_handler(PermissionDenied)
async def permission_denied_handler(request: Request, exc: PermissionDenied):
    return permission_denied_response()


@app.on_event("startup")
def _seed_on_startup():
    from .db import SessionLocal

    db = SessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()


@app.get("/__probe__/{code}")
def probe(code: str, ctx=Depends(probe_guard)):
    return {"ok": True, "code": code, "scope": ctx["scope"],
            "site": ctx["site"].name, "employee": ctx["employee"].name}


@app.get("/__probe__/{code}/records")
def probe_records(code: str, ctx=Depends(probe_guard), db=Depends(get_session)):
    if code != "front.visitor.read":
        return {"ok": True, "code": code, "site": ctx["site"].name, "records": []}
    rows = db.scalars(
        select(ProbeRecord)
        .where(
            ProbeRecord.site_id == ctx["site"].id,
            ProbeRecord.deleted_at.is_(None),  # 软删行排除
        )
        .order_by(ProbeRecord.created_at)
    ).all()
    return {
        "ok": True,
        "code": code,
        "site": ctx["site"].name,
        "records": [
            {"id": r.id, "site_id": r.site_id, "visitor_name": r.visitor_name,
             "created_by": r.created_by}
            for r in rows
        ],
    }


# ---- 真实接口（统一约定命名空间；front_desk 无 iam.* 权限 → 403 于 handler 之前） ----

@app.get("/api/iam/users")
def iam_users(ctx=Depends(require_permission("iam.user.read")), db=Depends(get_session)):
    from .models import Employee

    rows = db.scalars(select(Employee).where(Employee.deleted_at.is_(None))).all()
    return {"users": [{"id": e.id, "name": e.name} for e in rows]}


@app.post("/api/iam/users/{user_id}/roles")
def iam_assign_role(user_id: str, ctx=Depends(require_permission("iam.role.assign"))):
    return {"assigned": True, "user_id": user_id}
