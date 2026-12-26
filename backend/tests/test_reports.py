"""报告接口与权限测试。"""
from __future__ import annotations


def test_report_payload_complete(client, auth, analyzed_record):
    resp = client.get(f"/api/reports/{analyzed_record}", headers=auth)
    assert resp.status_code == 200
    data = resp.get_json()["data"]

    assert data["report"]["report_no"].startswith("FS-")
    assert data["report"]["generated_at"]
    assert data["meta"]["disclaimer"]
    assert data["check"]["items"]
    assert data["ruleset"]["version"]
    assert data["ruleset"]["disclaimer"]
    assert isinstance(data["sources"], list)
    assert isinstance(data["rule_sources"], list)
    assert data["rule_sources"], "报告必须列出核查规则来源"
    for source in data["rule_sources"]:
        assert source["name"]
        assert source["rule_ids"]


def test_report_requires_analyzed_record(client, auth, record_factory):
    record_id = record_factory(run_ocr=True)
    resp = client.get(f"/api/reports/{record_id}", headers=auth)
    assert resp.status_code == 409
    assert "尚未完成分析" in resp.get_json()["message"]


def test_report_requires_owner(client, other_auth, analyzed_record):
    resp = client.get(f"/api/reports/{analyzed_record}", headers=other_auth)
    assert resp.status_code == 403
    assert "无权访问" in resp.get_json()["message"]


def test_report_requires_login(client, analyzed_record):
    resp = client.get(f"/api/reports/{analyzed_record}")
    assert resp.status_code == 401


def test_report_idempotent_number(client, auth, analyzed_record):
    first = client.get(f"/api/reports/{analyzed_record}", headers=auth).get_json()["data"]["report"]
    second = client.get(f"/api/reports/{analyzed_record}", headers=auth).get_json()["data"]["report"]
    assert first["report_no"] == second["report_no"]


def test_report_regenerated_after_reanalysis(client, auth, analyzed_record):
    before = client.get(f"/api/reports/{analyzed_record}", headers=auth).get_json()["data"]["report"]["report_no"]
    client.post(f"/api/records/{analyzed_record}/reanalyze", headers=auth, json={})
    after = client.get(f"/api/reports/{analyzed_record}", headers=auth).get_json()["data"]["report"]["report_no"]
    assert before != after


def test_report_handles_legacy_string_citations(client, auth, analyzed_record, app):
    """历史 citations 只存名称字符串时，报告应正常返回而不是 500。"""
    from app.extensions import db
    from app.models import IngredientAnalysis

    with app.app_context():
        ingredient = IngredientAnalysis.query.filter_by(record_id=analyzed_record).one()
        ingredient.citations = [
            "中国食物成分表（第6版）",
            {"title": "GB 28050-2011", "source_name": "国家标准"},
        ]
        db.session.commit()

    resp = client.get(f"/api/reports/{analyzed_record}", headers=auth)
    assert resp.status_code == 200
    sources = resp.get_json()["data"]["sources"]
    titles = {source["title"] for source in sources}
    assert "中国食物成分表（第6版）" in titles
    assert "GB 28050-2011" in titles


def test_report_failure_returns_business_503(client, auth, analyzed_record, monkeypatch):
    """报告装配异常时返回可重试的业务提示，不把技术错误暴露给前端。"""
    from app.services import analysis_service

    def _boom(record):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(analysis_service, "build_detail", _boom)
    resp = client.get(f"/api/reports/{analyzed_record}", headers=auth)
    assert resp.status_code == 503
    payload = resp.get_json()
    assert "报告服务暂时不可用" in payload["message"]
    assert "服务器内部错误" not in payload["message"]
    assert payload["details"]["retryable"] is True
