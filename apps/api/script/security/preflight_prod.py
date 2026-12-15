#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROD_ENV_APP = ROOT / ".envs" / "prod" / ".env.app"


def parse_env(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        raise FileNotFoundError(f"Missing env file: {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip()
    return data


def fail(msg: str) -> None:
    print(f"❌ {msg}")


def ok(msg: str) -> None:
    print(f"✅ {msg}")


def main() -> int:
    try:
        env = parse_env(PROD_ENV_APP)
    except Exception as exc:
        fail(str(exc))
        return 2

    errors: list[str] = []

    required = ["SECRET_KEY", "PAYSTACK_SECRET_KEY", "DB_PASSWORD", "REDIS_PASSWORD"]
    for key in required:
        value = env.get(key, "")
        if not value:
            errors.append(f"{key} is missing/empty in {PROD_ENV_APP}")

    secret = env.get("SECRET_KEY", "")
    if len(secret) < 32:
        errors.append("SECRET_KEY must be at least 32 characters")

    allowed_origins = env.get("ALLOWED_ORIGINS", "").strip()
    if not allowed_origins:
        errors.append("ALLOWED_ORIGINS must be explicitly set for prod")
    elif "*" in [x.strip() for x in allowed_origins.split(",")]:
        errors.append("ALLOWED_ORIGINS cannot contain '*' in prod")

    if env.get("BYPASS_AUTH", "").lower() == "true":
        errors.append("BYPASS_AUTH must not be true in prod")

    log_level = env.get("LOG_LEVEL", "").upper()
    if log_level == "DEBUG":
        errors.append("LOG_LEVEL should not be DEBUG in prod")

    access_exp = env.get("ACCESS_TOKEN_EXPIRE_MINUTES", "")
    if access_exp and re.fullmatch(r"\d+", access_exp):
        if int(access_exp) > 240:
            errors.append("ACCESS_TOKEN_EXPIRE_MINUTES should be <= 240 for prod")

    if errors:
        for err in errors:
            fail(err)
        return 1

    ok("Production preflight checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
