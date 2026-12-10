"""require_permission 依赖与权限判定（本单核心机制）。

语义：
- 请求头 Authorization: Bearer <employee_id> 标识被测员工（mock 身份层；
  真实认证属其他工单，对接点见 README）。
- 请求头 X-Site-Id=<会所名> 决定 acting site；角色授予按 acting site 校验——
  员工只在会所 A 拥有 front_desk grant，切到会所 B 后一律 403（AC3）。
- 在授予会所内，权限码须命中 role_matrix.yml 的 allowed 列表（scope 与矩阵一致），
  否则 403；拒绝发生在 handler 副作用之前（AC2：无用户数据产生）。
- 拒绝响应体精确为 {"error": "permission_denied"}。
"""
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_session
from .matrix import role_allowed
from .models import Employee, RoleGrant, Site

ROLE_FRONT_DESK = "front_desk"


class PermissionDenied(Exception):
    """拒绝发生在 handler 之前；由异常处理器输出 {"error": "permission_denied"}。"""


def permission_denied_response():
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=403, content={"error": "permission_denied"})


def authorize(db: Session, request: Request, code: str) -> dict:
    """共享权限判定核心：返回上下文，拒绝抛 PermissionDenied。"""
    token = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    employee = db.get(Employee, token) if token else None
    if employee is None or employee.deleted_at is not None:
        raise PermissionDenied()
    x_site_id = request.headers.get("X-Site-Id")
    site = (
        db.scalar(select(Site).where(Site.code == x_site_id))
        if x_site_id
        else None
    )
    if site is None:
        raise PermissionDenied()
    # acting site 必须属于员工所在集团（跨集团 site code 一律 403）
    if site.org_id != employee.org_id:
        raise PermissionDenied()
    # 角色授予必须在 acting site 上存在（AC3：切到会所 B 全部 403）
    grant = db.scalar(
        select(RoleGrant).where(
            RoleGrant.employee_id == employee.id,
            RoleGrant.site_id == site.id,
            RoleGrant.role_code == ROLE_FRONT_DESK,
            RoleGrant.deleted_at.is_(None),
        )
    )
    if grant is None:
        raise PermissionDenied()
    allowed = role_allowed(ROLE_FRONT_DESK)
    if code not in allowed:
        raise PermissionDenied()
    return {"employee": employee, "site": site, "scope": allowed[code]}


def require_permission(code: str):
    """静态权限码的依赖工厂（真实 IAM 接口用）。"""

    def dependency(
        request: Request,
        db: Session = Depends(get_session),
    ) -> dict:
        return authorize(db, request, code)

    return dependency


def probe_guard(
    request: Request,
    db: Session = Depends(get_session),
) -> dict:
    """探针路由守卫：权限码取自路径参数 /__probe__/{code}。"""
    code = request.path_params["code"]
    return authorize(db, request, code)
