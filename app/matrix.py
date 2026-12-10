"""role_matrix.yml 加载器。"""
import functools
from pathlib import Path

import yaml

MATRIX_PATH = Path(__file__).resolve().parent.parent / "role_matrix.yml"


@functools.lru_cache(maxsize=1)
def load_matrix() -> dict:
    with open(MATRIX_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def role_allowed(role_code: str) -> dict:
    """返回 {code: scope}。"""
    role = load_matrix()["roles"][role_code]
    return {a["code"]: a["scope"] for a in role["allowed"]}


def role_forbidden(role_code: str) -> list[str]:
    return list(load_matrix()["roles"][role_code]["forbidden"])
