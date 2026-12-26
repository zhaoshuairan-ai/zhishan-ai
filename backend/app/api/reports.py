"""报告接口：返回完整报告数据（前端负责打印 / 另存 PDF）。"""
from __future__ import annotations

from flask import Blueprint, current_app, g

from ..extensions import db
from ..models import AnalysisRecord, ReportMeta
from ..rules.label_rules import RULESET
from ..services import analysis_service, knowledge_service
from ..services.checker import OVERALL_LABELS
from ..utils.errors import (
    APIError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceError,
)
from ..utils.response import ok
from ..utils.security import login_required

bp = Blueprint("reports", __name__)


def _clean_text(value) -> str:
    return str(value or "").strip()


def _source_from_title(title: str, *, used_for: str = "配料解读") -> dict:
    """历史数据里的 citations 可能只存了标准/文献名称，统一转成来源卡片。"""
    return {
        "id": None,
        "title": title,
        "source_name": "报告引用",
        "source_url": None,
        "source_type": "reference",
        "verification_status": "unverified",
        "version": "",
        "used_for": used_for,
        "claim": "",
    }


def _collect_sources(record: AnalysisRecord) -> list[dict]:
    """汇总知识来源（去重）。

    兼容两类历史数据：
    - 新数据：citation 为 ``{"knowledge_id": 12, "title": ...}``；
    - 旧数据 / 演示种子：citation 或 knowledge_refs 直接是字符串。
    任何脏字段都不应让整份报告 500。
    """
    sources: list[dict] = []
    seen_ids: set[int] = set()
    seen_titles: set[str] = set()

    def _add_source(entry_id=None, fallback=None):
        if isinstance(entry_id, str):
            entry_id = entry_id.strip()
        if entry_id not in (None, ""):
            try:
                normalized_id = int(entry_id)
            except (TypeError, ValueError):
                normalized_id = None
            if normalized_id is not None and normalized_id not in seen_ids:
                entry = knowledge_service.get_by_id(normalized_id)
                if entry:
                    seen_ids.add(normalized_id)
                    seen_titles.add(entry.title)
                    sources.append(
                        {
                            "id": entry.id,
                            "title": entry.title,
                            "source_name": entry.source_name,
                            "source_url": entry.source_url,
                            "source_type": entry.source_type,
                            "verification_status": entry.verification_status,
                            "version": entry.version,
                            "used_for": "配料解读",
                        }
                    )
                    return

        if isinstance(fallback, str):
            fallback = {"title": fallback}
        if not isinstance(fallback, dict):
            return
        title = _clean_text(fallback.get("title") or fallback.get("name"))
        if not title or title in seen_titles:
            return
        seen_titles.add(title)
        sources.append(
            {
                **_source_from_title(title),
                "source_name": _clean_text(fallback.get("source_name")) or "报告引用",
                "source_url": fallback.get("source_url") or None,
                "source_type": _clean_text(fallback.get("source_type")) or "reference",
                "verification_status": _clean_text(fallback.get("verification_status")) or "unverified",
                "version": _clean_text(fallback.get("version")),
                "used_for": _clean_text(fallback.get("used_for")) or "配料解读",
                "claim": _clean_text(fallback.get("claim")),
            }
        )

    ingredient = record.ingredient
    if ingredient is None:
        return sources

    citations = ingredient.citations if isinstance(ingredient.citations, list) else []
    for citation in citations:
        if isinstance(citation, dict):
            _add_source(citation.get("knowledge_id"), citation)
        elif isinstance(citation, str):
            _add_source(None, citation)
        elif isinstance(citation, (int, float)) and not isinstance(citation, bool):
            _add_source(citation)
        elif citation is not None:
            _add_source(None, str(citation))

    ingredients = ingredient.ingredients if isinstance(ingredient.ingredients, list) else []
    for explain in ingredients:
        if not isinstance(explain, dict):
            continue
        refs = explain.get("knowledge_refs")
        if not isinstance(refs, list):
            continue
        for ref in refs:
            if isinstance(ref, dict):
                _add_source(ref.get("id"), ref)
            elif isinstance(ref, str):
                _add_source(None, ref)
            elif isinstance(ref, (int, float)) and not isinstance(ref, bool):
                _add_source(ref)

    return sources


def _collect_rule_sources(record: AnalysisRecord) -> list[dict]:
    """核查规则依据（按来源名称去重）。空 items 是合法状态。"""
    rule_sources: dict[str, dict] = {}
    items = record.check.items if record.check and isinstance(record.check.items, list) else []
    for item in items:
        if not isinstance(item, dict):
            continue
        source = item.get("source") or {}
        if not isinstance(source, dict):
            continue
        name = _clean_text(source.get("name"))
        if not name:
            continue
        bucket = rule_sources.setdefault(
            name,
            {
                "name": name,
                "type": source.get("type"),
                "note": source.get("note"),
                "rule_ids": [],
            },
        )
        rule_id = _clean_text(item.get("rule_id"))
        if rule_id and rule_id not in bucket["rule_ids"]:
            bucket["rule_ids"].append(rule_id)
    return list(rule_sources.values())


def _ensure_report_meta(record: AnalysisRecord) -> ReportMeta:
    """幂等生成报告编号；并发重复插入时复用已存在记录。"""
    report = record.report
    if report is not None:
        return report

    report = analysis_service.ensure_report(record)
    return report


@bp.get("/reports/<int:record_id>")
@login_required
def get_report(record_id: int):
    record = db.session.get(AnalysisRecord, record_id)
    if record is None:
        raise NotFoundError("该分析记录不存在或已删除", details={"record_id": record_id})
    if record.user_id != g.current_user.id:
        raise ForbiddenError("无权访问该分析报告", details={"record_id": record_id})
    if record.status != "analyzed" or record.ingredient is None:
        raise ConflictError(
            "该记录尚未完成分析，无法生成报告",
            details={"record_id": record.id, "status": record.status},
        )

    try:
        report_meta = _ensure_report_meta(record)
        detail = analysis_service.build_detail(record)
        sources = _collect_sources(record)
        rule_sources = _collect_rule_sources(record)

        return ok(
            {
                "report": report_meta.to_public(),
                "record": detail["record"],
                "ocr": detail["ocr"],
                "ingredient": detail["ingredient"],
                "nutrition": detail["nutrition"],
                "check": detail["check"],
                "health": detail.get("health"),
                "check_overall_label": OVERALL_LABELS.get(record.check.overall if record.check else "", ""),
                "sources": sources,
                "rule_sources": rule_sources,
                "ruleset": {
                    "version": RULESET["version"],
                    "updated_at": RULESET["updated_at"],
                    "disclaimer": RULESET["disclaimer"],
                },
                "meta": {
                    **detail["meta"],
                    "app_name": current_app.config["APP_NAME"],
                    "app_subtitle": current_app.config["APP_SUBTITLE"],
                    "app_version": current_app.config["APP_VERSION"],
                    "public_site_url": current_app.config.get("PUBLIC_SITE_URL") or None,
                },
            }
        )
    except APIError:
        raise
    except Exception as exc:  # noqa: BLE001 - 报告失败必须降级为业务错误，并保留原始记录
        current_app.logger.exception(
            "报告生成失败 record_id=%s user_id=%s error=%s",
            record.id,
            record.user_id,
            exc.__class__.__name__,
        )
        db.session.rollback()
        raise ServiceError(
            "报告服务暂时不可用，已保留当前分析记录",
            status=503,
            details={"record_id": record.id, "retryable": True},
        ) from exc
