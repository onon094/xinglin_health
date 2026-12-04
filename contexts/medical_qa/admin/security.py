# -*- coding: utf-8 -*-
"""管理后台安全工具：密码哈希 + token（全标准库，零额外依赖）。"""
import hashlib
import secrets


def hash_password(password: str) -> str:
    """PBKDF2 哈希密码，返回 "salt$hash_hex"。"""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """校验密码，恒定时间比较防时序攻击。"""
    try:
        salt, hash_hex = stored.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return secrets.compare_digest(dk.hex(), hash_hex)
    except Exception:  # noqa: BLE001
        return False


def generate_token() -> str:
    """生成随机会话 token。"""
    return secrets.token_hex(32)
