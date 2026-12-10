"""测试夹具：应用 client + 种子数据（幂等）。

数据库：PostgreSQL 16（连接串由 IAM_PROBE_DATABASE_URL 环境变量注入，
见 README 运行方法；本套件在真实 PG16 上运行）。
"""
import os
import sys
from pathlib import Path

import pytest

# 环境变量必须在导入 app 之前就位（配置与密钥只从环境变量读取；
# IAM_PROBE_DATABASE_URL 由运行方注入，见 README 运行步骤）
_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import ensure_seed_data  # noqa: E402


@pytest.fixture(scope="session")
def seed_ids():
    db = SessionLocal()
    try:
        return ensure_seed_data(db)
    finally:
        db.close()


@pytest.fixture(scope="session")
def client(seed_ids):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def tester_id(seed_ids):
    return seed_ids["tester_id"]


@pytest.fixture(scope="session")
def headers_club_a(tester_id):
    """「前台测试员（虚构）」在会所 A 的身份头。"""
    return {"Authorization": f"Bearer {tester_id}", "X-Site-Id": "club-a"}


@pytest.fixture(scope="session")
def headers_club_b(tester_id):
    """同一员工，X-Site-Id 切到会所 B（AC3 场景）。"""
    return {"Authorization": f"Bearer {tester_id}", "X-Site-Id": "club-b"}
