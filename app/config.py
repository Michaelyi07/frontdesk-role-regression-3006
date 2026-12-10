"""应用配置：全部从环境变量读取（统一技术约定：配置与密钥只从环境变量读取）。"""
import os


def _require(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"missing required env var: {name}")
    return v


DATABASE_URL = _require("IAM_PROBE_DATABASE_URL")
