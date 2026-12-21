"""账号与会话接口。

安全要点：
- 密码使用 werkzeug scrypt 哈希存储，数据库不保存明文；
- 登录令牌为随机串，数据库只存 SHA-256，泄露数据库也无法直接登录；
- 登录失败次数在内存中限流，避免暴力破解；
- 接口不返回任何密钥信息。
"""
from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timezone

from flask import Blueprint, g, request
from sqlalchemy import func

from ..extensions import db
from ..models import AnalysisRecord, AuthSession, User
from ..utils.errors import APIError, ConflictError, UnauthorizedError, ValidationError
from ..utils.response import ok
from ..utils.security import hash_password, issue_session, login_required, revoke_session, verify_password
from ..services.captcha_service import captcha_enabled, verify_captcha
from ..utils.validators import clean_text
from .common import json_body

bp = Blueprint("auth", __name__)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_\u4e00-\u9fa5]{3,20}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,120}\.[A-Za-z]{2,8}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\-\s*()]{5,29}$")
AVATAR_DATA_RE = re.compile(r"^data:image/(?:png|jpe?g|webp);base64,[A-Za-z0-9+/=\s]+$", re.I)
PROFILE_AVATAR_PRESETS = {"chef", "mint", "tomato", "leaf", "grain", "sun"}
# 这些字段只能由注册、管理员或企业绑定流程维护，个人资料接口一律拒绝。
PROFILE_IMMUTABLE_FIELDS = {
    "username",
    "role",
    "supply_role",
    "store_id",
    "supplier_id",
    "enterprise_portal",
    "family_id",
    "password_hash",
    "is_demo",
}

# 简易登录限流（单进程内存实现，生产多实例部署建议换成 Redis）
_FAILED: dict[str, list[float]] = {}
_FAILED_LOCK = threading.Lock()
MAX_FAILURES = 6
FAILURE_WINDOW = 300


def _throttle_key(username: str) -> str:
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "-").split(",")[0].strip()
    return f"{username.lower()}|{ip}"


def _check_throttle(key: str) -> None:
    now = time.time()
    with _FAILED_LOCK:
        attempts = [t for t in _FAILED.get(key, []) if now - t < FAILURE_WINDOW]
        _FAILED[key] = attempts
        if len(attempts) >= MAX_FAILURES:
            raise APIError(
                "登录失败次数过多，请 5 分钟后再试",
                code=42900,
                status=429,
                details={"window_seconds": FAILURE_WINDOW, "max_failures": MAX_FAILURES},
            )


def _record_failure(key: str) -> None:
    with _FAILED_LOCK:
        _FAILED.setdefault(key, []).append(time.time())


def _clear_failure(key: str) -> None:
    with _FAILED_LOCK:
        _FAILED.pop(key, None)


def _validate_password(password: str) -> str:
    password = clean_text(password, max_len=64, field="密码", allow_empty=False)
    if len(password) < 8:
        raise ValidationError("密码至少 8 位")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidationError("密码需要同时包含字母和数字")
    return password


@bp.post("/auth/register")
def register():
    payload = json_body()
    username = clean_text(payload.get("username"), max_len=20, field="用户名", allow_empty=False).strip()
    if not USERNAME_RE.match(username):
        raise ValidationError("用户名需为 3-20 位中文、字母、数字或下划线")
    password = _validate_password(str(payload.get("password") or ""))
    display_name = clean_text(payload.get("display_name"), max_len=20, field="昵称") or username
    email = clean_text(payload.get("email"), max_len=120, field="邮箱")
    if email and not EMAIL_RE.match(email):
        raise ValidationError("邮箱格式不正确")

    if User.query.filter(func.lower(User.username) == username.lower()).first():
        raise ConflictError("该用户名已被注册，请更换")

    user = User(
        username=username,
        display_name=display_name,
        real_name=display_name,
        email=email or None,
        password_hash=hash_password(password),
        is_demo=False,
        is_active=True,
        role="user",
        # 新注册普通账号从空白企业状态开始：没有门店/供货网络，也不预选企业角色。
        supply_role=None,
        enterprise_portal=None,
        store_id=None,
        supplier_id=None,
    )
    db.session.add(user)
    db.session.commit()

    token, session = issue_session(user)
    return ok(
        {"token": token, "expires_at": session.expires_at.isoformat() + "Z", "user": user.to_public()},
        "注册成功，已自动登录",
        201,
    )


@bp.post("/auth/login")
def login():
    payload = json_body()
    username = clean_text(payload.get("username"), max_len=20, field="用户名", allow_empty=False)
    password = str(payload.get("password") or "")
    key = _throttle_key(username)
    _check_throttle(key)

    if captcha_enabled() and not verify_captcha(
        str(payload.get("captcha_id") or ""), str(payload.get("captcha_code") or "")
    ):
        raise ValidationError("验证码不正确或已过期，请刷新后重试", details={"field": "captcha"})

    user = User.query.filter(func.lower(User.username) == username.lower()).first()
    if user is None or not verify_password(user.password_hash, password):
        _record_failure(key)
        raise UnauthorizedError("用户名或密码不正确")
    if not user.is_active:
        raise UnauthorizedError("该账号已被停用", details={"reason": "inactive"})

    _clear_failure(key)
    # 清理该用户已过期的会话
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    AuthSession.query.filter(AuthSession.user_id == user.id, AuthSession.expires_at < now).delete(
        synchronize_session=False
    )
    user.last_login_at = datetime.now(timezone.utc)
    token, session = issue_session(user)
    try:
        from ..services.supply_service import record_login

        record_login(
            user,
            ip=request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
        )
    except Exception:  # noqa: BLE001 - 审计失败不阻断登录
        db.session.rollback()
    return ok(
        {
            "token": token,
            "expires_at": session.expires_at.isoformat() + "Z",
            "user": user.to_public(),
            "is_demo_account": bool(user.is_demo),
        },
        "登录成功",
    )


@bp.post("/auth/logout")
@login_required
def logout():
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    if token:
        revoke_session(token)
    return ok({"logged_out": True}, "已退出登录")


@bp.post("/auth/change-password")
@login_required
def change_password():
    """用户修改自己的密码：校验旧密码 → 重设 → 注销全部旧会话 → 返回新令牌。"""
    payload = json_body()
    old_password = str(payload.get("old_password") or "")
    new_password = _validate_password(str(payload.get("new_password") or ""))
    user: User = g.current_user
    if not verify_password(user.password_hash, old_password):
        raise ValidationError("原密码不正确")
    if verify_password(user.password_hash, new_password):
        raise ValidationError("新密码不能与原密码相同")
    user.password_hash = hash_password(new_password)
    AuthSession.query.filter_by(user_id=user.id).delete(synchronize_session=False)
    db.session.commit()
    token, session = issue_session(user)
    return ok(
        {
            "token": token,
            "expires_at": session.expires_at.isoformat() + "Z",
            "user": user.to_public(),
        },
        "密码已修改，其他设备上的登录已失效",
    )


def _profile_payload(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name or user.username,
        "real_name": user.real_name or user.display_name or user.username,
        "avatar": user.avatar or "",
        "phone": user.phone or "",
        "email": user.email or "",
        "default_city": user.default_city or "",
        "family_name": user.family_name or "",
        "note": user.note or "",
        "role": user.role,
        "supply_role": user.supply_role,
        "is_demo": bool(user.is_demo),
    }


def _validate_phone(value: str) -> str:
    if not value:
        return ""
    if not PHONE_RE.match(value):
        raise ValidationError("手机号格式不正确，请填写 6-30 位数字，可含 +、-、空格或 *")
    return value


def _validate_avatar(value: str) -> str:
    if not value:
        return ""
    if value in PROFILE_AVATAR_PRESETS:
        return value
    if not AVATAR_DATA_RE.match(value):
        raise ValidationError("头像格式不支持，请选择预设头像或上传 JPG/PNG/WEBP 图片")
    if len(value) > 400_000:
        raise ValidationError("上传头像过大，请选择 2MB 以内的图片")
    return value


def _audit_profile_event(user: User, detail: str, *, result: str = "success") -> None:
    """资料更新写审计；审计失败不能回滚已经成功的资料修改。"""
    try:
        from ..services.supply_service import actor_from_user, record_audit, role_for_user

        actor = actor_from_user(user)
        record_audit(
            actor=actor,
            action="update_profile",
            role=role_for_user(user) or "user",
            object_type="account",
            object_id=user.id,
            object_no=user.username,
            result=result,
            detail=detail,
        )
    except Exception:  # noqa: BLE001 - 审计降级不阻断资料保存
        db.session.rollback()


def _audit_profile_update(user: User, detail: str) -> None:
    _audit_profile_event(user, detail)


@bp.get("/auth/profile")
@login_required
def get_profile():
    user: User = g.current_user
    return ok({"user": user.to_public(), "profile": _profile_payload(user)})


@bp.patch("/auth/profile")
@bp.put("/auth/profile/full")
@login_required
def update_full_profile():
    """更新账号本人资料；用户名、角色、健康画像和企业绑定关系不可在此修改。"""
    payload = json_body()
    protected = sorted(PROFILE_IMMUTABLE_FIELDS.intersection(payload.keys()))
    if protected:
        _audit_profile_event(
            g.current_user,
            f"拒绝修改个人资料敏感字段：{', '.join(protected)}",
            result="failed",
        )
        raise ValidationError(
            "用户名、账号角色、企业绑定关系不能在此修改",
            details={"immutable_fields": protected},
        )

    user: User = g.current_user
    display_name = clean_text(
        payload.get("display_name", user.display_name),
        max_len=20,
        field="昵称",
        allow_empty=False,
    ).strip()
    real_name = clean_text(
        payload.get("real_name", user.real_name or user.display_name),
        max_len=20,
        field="称呼",
        allow_empty=False,
    ).strip()
    phone = _validate_phone(
        clean_text(payload.get("phone", user.phone), max_len=30, field="手机号") or ""
    )
    email = clean_text(payload.get("email", user.email or ""), max_len=120, field="邮箱") or ""
    if email and not EMAIL_RE.match(email):
        raise ValidationError("邮箱格式不正确")
    default_city = clean_text(
        payload.get("default_city", user.default_city), max_len=80, field="默认城市"
    )
    family_name = clean_text(
        payload.get("family_name", user.family_name), max_len=80, field="家庭名称"
    )
    note = clean_text(payload.get("note", user.note), max_len=500, field="备注")
    avatar = _validate_avatar(str(payload.get("avatar", user.avatar) or "").strip())

    user.display_name = display_name
    user.real_name = real_name
    user.phone = phone
    user.email = email or None
    user.default_city = default_city
    user.family_name = family_name
    user.note = note
    user.avatar = avatar
    db.session.commit()
    _audit_profile_update(user, f"更新个人资料：昵称={display_name}，称呼={real_name}")

    return ok(
        {"user": user.to_public(), "profile": _profile_payload(user)},
        "个人资料已更新",
    )


@bp.put("/auth/profile")
@login_required
def update_profile():
    """兼容旧版仅修改昵称的调用。"""
    payload = json_body()
    display_name = clean_text(
        payload.get("display_name"),
        max_len=20,
        field="昵称",
        allow_empty=False,
    )

    user: User = g.current_user
    user.display_name = display_name
    if not (user.real_name or "").strip():
        user.real_name = display_name
    db.session.commit()
    _audit_profile_update(user, f"更新昵称：{display_name}")

    return ok({"user": user.to_public()}, "昵称修改成功")


@bp.get("/auth/me")
@login_required
def me():
    user: User = g.current_user
    record_count = AnalysisRecord.query.filter_by(user_id=user.id).count()
    analyzed = AnalysisRecord.query.filter_by(user_id=user.id, status="analyzed").count()
    return ok(
        {
            "user": user.to_public(),
            "stats": {"record_count": record_count, "analyzed_count": analyzed},
            "demo_hint": (
                "当前使用的是演示账号，记录仅对该账号可见，且包含明确标记的演示数据。"
                if user.is_demo
                else None
            ),
        }
    )
