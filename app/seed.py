"""fixture 种子（本单测试数据，全部虚构）：
虚构集团 1 个；会所 A 与会所 B；被测员工「前台测试员（虚构）」只在会所 A 拥有
front_desk；probe_records 中会所 A 本人 3 条、同事 3 条，会所 B 3 条；
另含会所 A 1 条软删行（验证 records 探针排除软删）与 1 名同事员工。
幂等：按名称存在即跳过。
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Employee, Organization, ProbeRecord, RoleGrant, Site, utcnow

TESTER_NAME = "前台测试员（虚构）"
COLLEAGUE_NAME = "前台同事（虚构）"
ORG_NAME = "虚构集团"
SITE_A_NAME = "会所 A"
SITE_B_NAME = "会所 B"
ROLE_FRONT_DESK = "front_desk"


def ensure_seed_data(db: Session) -> dict:
    """幂等种子；返回 {org_id, site_a_id, site_b_id, tester_id, colleague_id}。"""
    org = db.scalar(select(Organization).where(Organization.name == ORG_NAME))
    if org is None:
        org = Organization(name=ORG_NAME)
        db.add(org)
        db.flush()

    site_a = db.scalar(select(Site).where(Site.org_id == org.id, Site.name == SITE_A_NAME))
    if site_a is None:
        site_a = Site(org_id=org.id, name=SITE_A_NAME, code="club-a")
        db.add(site_a)
        db.flush()
    site_b = db.scalar(select(Site).where(Site.org_id == org.id, Site.name == SITE_B_NAME))
    if site_b is None:
        site_b = Site(org_id=org.id, name=SITE_B_NAME, code="club-b")
        db.add(site_b)
        db.flush()

    tester = db.scalar(select(Employee).where(Employee.org_id == org.id, Employee.name == TESTER_NAME))
    if tester is None:
        tester = Employee(org_id=org.id, name=TESTER_NAME)
        db.add(tester)
        db.flush()
    colleague = db.scalar(select(Employee).where(Employee.org_id == org.id, Employee.name == COLLEAGUE_NAME))
    if colleague is None:
        colleague = Employee(org_id=org.id, name=COLLEAGUE_NAME)
        db.add(colleague)
        db.flush()

    # 只在会所 A 拥有 front_desk（会所 B 无 grant）
    grant = db.scalar(
        select(RoleGrant).where(
            RoleGrant.employee_id == tester.id,
            RoleGrant.site_id == site_a.id,
            RoleGrant.role_code == ROLE_FRONT_DESK,
        )
    )
    if grant is None:
        db.add(RoleGrant(org_id=org.id, site_id=site_a.id, employee_id=tester.id,
                         role_code=ROLE_FRONT_DESK, created_by=colleague.id))

    # probe_records：会所 A 本人 3 + 同事 3，会所 B 3；另有会所 A 软删 1 条
    existing = db.scalar(
        select(ProbeRecord.id).where(ProbeRecord.org_id == org.id).limit(1)
    )
    if existing is None:
        rows = []
        for i in range(1, 4):
            rows.append(ProbeRecord(org_id=org.id, site_id=site_a.id, visitor_name=f"访客甲{i}",
                                    created_by=tester.id, note="self"))
        for i in range(1, 4):
            rows.append(ProbeRecord(org_id=org.id, site_id=site_a.id, visitor_name=f"访客乙{i}",
                                    created_by=colleague.id, note="colleague"))
        for i in range(1, 4):
            rows.append(ProbeRecord(org_id=org.id, site_id=site_b.id, visitor_name=f"访客丙{i}",
                                    created_by=tester.id, note="site-b"))
        rows.append(ProbeRecord(org_id=org.id, site_id=site_a.id, visitor_name="访客软删（不可见）",
                                created_by=tester.id, note="soft-deleted",
                                deleted_at=utcnow()))
        db.add_all(rows)

    db.commit()
    return {
        "org_id": org.id,
        "site_a_id": site_a.id,
        "site_b_id": site_b.id,
        "tester_id": tester.id,
        "colleague_id": colleague.id,
    }
