"""API workflow, persistence and Excel export tests (synthetic data only)."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from gridgate.demo.synthetic import synthetic_projects
from gridgate.exports.excel import build_workbook
from gridgate.finance.assumptions import FinancialAssumptions

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from recalc_xlsx import recalc, soffice_path  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("GRIDGATE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GRIDGATE_DEMO_MODE", "true")
    from gridgate import db
    db._engine = None
    from gridgate.main import create_app
    with TestClient(create_app()) as c:
        yield c
    db._engine = None


def test_health_and_demo_loaded(client):
    assert client.get("/api/health").json()["status"] == "ok"
    projects = client.get("/api/projects").json()
    assert len(projects) == 10
    assert all(p["is_synthetic"] and "SYNTHETIC" in p["data_label"] for p in projects)
    assert all(p["checks_passed"] for p in projects)


def test_overview_states_basis(client):
    ov = client.get("/api/overview").json()
    assert ov["total_projects"] == 10
    assert ov["active_projects"] == 9  # one withdrawn
    assert "basis" in ov
    assert ov["synthetic_projects"] == 10


def test_full_project_workflow(client):
    r = client.post("/api/projects", json={"code": "USR-1", "name": "User test project", "power_mw": 100,
                                           "energy_mwh": 400, "stage": "facilities_study", "market": "ERCOT"})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert r.json()["is_synthetic"] is False

    # ledger
    client.post(f"/api/projects/{pid}/costs", json={"category": "interconnection", "description": "Deposit",
                                                    "estimated_amount": 500_000, "actual_amount": 500_000,
                                                    "status": "incurred", "refundable": True})
    client.post(f"/api/projects/{pid}/costs", json={"category": "land", "description": "Option",
                                                    "estimated_amount": 200_000, "actual_amount": 200_000,
                                                    "status": "incurred"})
    client.post(f"/api/projects/{pid}/costs", json={"category": "interconnection", "description": "Facilities study",
                                                    "estimated_amount": 300_000, "status": "committed",
                                                    "milestone": "facilities_study"})
    car = client.get(f"/api/projects/{pid}/capital-at-risk").json()
    assert car["capital_deployed"] == 700_000
    assert car["loss_if_withdrawn_today"] == 700_000 + 300_000 - 500_000
    assert car["capital_to_next_milestone"] == 300_000

    # model version + run
    a = synthetic_projects()[3]["assumptions"]
    r = client.post(f"/api/projects/{pid}/model-versions", json={"label": "Base", "assumptions": a})
    assert r.status_code == 201, r.text
    mv = r.json()["id"]
    assert r.json()["checks_passed"]
    a2 = {**a, "financing": {**a["financing"], "target_dscr": 1.5}}
    r2 = client.post(f"/api/projects/{pid}/model-versions", json={"label": "Tighter DSCR", "assumptions": a2})
    assert r2.json()["version"] == 2
    assert any(c["field"] == "financing.target_dscr" for c in r2.json()["changes"])
    assert r2.json()["summary"]["senior_debt"] < r.json()["summary"]["senior_debt"]

    res = client.get(f"/api/model-versions/{mv}/results").json()
    assert len(res["arrays"]["cfads"]) == len(res["arrays"]["period"])
    sc = client.post(f"/api/model-versions/{mv}/scenarios").json()
    assert {c["case"] for c in sc["cases"]} == {"base", "downside", "upside"}
    wi = client.post(f"/api/model-versions/{mv}/what-if", json={"delay_months": 12}).json()
    assert wi["summary"]["cod_date"] > res["summary"]["cod_date"]

    x = client.get(f"/api/model-versions/{mv}/export.xlsx")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert {"Assumptions", "Monthly Model", "Model Checks", "Debt Sizing"} <= set(wb.sheetnames)
    assert client.get(f"/api/model-versions/{mv}/monthly.csv").status_code == 200

    # audit trail
    log = client.get(f"/api/audit-log?project_id={pid}").json()
    assert {e["action"] for e in log} >= {"create", "run", "export_xlsx"}

    # edit + delete
    assert client.put(f"/api/projects/{pid}", json={"stage": "interconnection_agreement"}).json()["stage"] == \
        "interconnection_agreement"
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_invalid_inputs_rejected(client):
    assert client.post("/api/projects", json={"code": "X", "name": "x", "power_mw": -1,
                                              "energy_mwh": 1}).status_code == 422
    assert client.post("/api/projects", json={"code": "X", "name": "x", "power_mw": 1, "energy_mwh": 1,
                                              "stage": "nonsense"}).status_code == 422
    pid = client.get("/api/projects").json()[0]["id"]
    bad = synthetic_projects()[0]["assumptions"]
    bad = {**bad, "financing": {**bad["financing"], "tenor_years": 40}}
    assert client.post(f"/api/projects/{pid}/model-versions", json={"label": "bad", "assumptions": bad}
                       ).status_code == 422


def test_demo_reset_keeps_user_projects(client):
    client.post("/api/projects", json={"code": "KEEP", "name": "Keep me", "power_mw": 10, "energy_mwh": 20})
    client.post("/api/demo/reset")
    codes = {p["code"] for p in client.get("/api/projects").json()}
    assert "KEEP" in codes and len(codes) == 11


@pytest.mark.skipif(soffice_path() is None, reason="LibreOffice not installed")
@pytest.mark.parametrize("idx", [2, 4, 8])
def test_workbook_recalculates_to_python_results(tmp_path, idx):
    """Recalculate the workbook in LibreOffice; every cross-check must be OK."""
    p = synthetic_projects()[idx]
    a = FinancialAssumptions.model_validate(p["assumptions"])
    src = tmp_path / "m.xlsx"
    src.write_bytes(build_workbook(a, {"name": p["name"], "code": p["code"], "is_synthetic": True,
                                       "data_label": p["data_label"]}, 1, "Base"))
    out = tmp_path / "m_recalc.xlsx"
    recalc(src, out)
    ws = load_workbook(out, data_only=True)["Model Checks"]
    statuses = {r[0]: r[4] for r in ws.iter_rows(min_col=2, max_col=6, values_only=True) if r[0]}
    assert statuses["Overall"] == "ALL OK", statuses
    for name in ("Senior debt", "Project NPV", "Equity IRR", "Minimum annual DSCR", "Sources equal uses"):
        assert statuses[name] == "OK", (name, statuses)
    errors = [c.coordinate for row in load_workbook(out, data_only=True)["Monthly Model"].iter_rows()
              for c in row if isinstance(c.value, str) and c.value.startswith("#")]
    assert not errors


def test_template_and_unsaved_preview(client):
    pid = client.post("/api/projects", json={"code": "TPL", "name": "Template test", "power_mw": 50,
                                             "energy_mwh": 200}).json()["id"]
    t = client.get(f"/api/projects/{pid}/assumptions-template").json()
    # ATB methodology applied honestly: fixed O&M = 4% of hard cost per kW
    c = t["construction"]
    hard = c["epc_price"] * (1 + c["contingency_pct_of_epc"]) + c["interconnection_upgrades"] + c["owner_costs"]
    assert t["opex"]["fixed_om_per_kw_year"] == pytest.approx(0.04 * hard / 50_000, abs=0.01)
    assert t["provenance"]["technical.round_trip_efficiency"]["data_status"] == "VERIFIED_SOURCE"
    assert t["provenance"]["construction.epc_price"]["data_status"] == "ILLUSTRATIVE_ASSUMPTION"
    r = client.post("/api/model-versions/preview", json={"assumptions": t})
    assert r.status_code == 200 and all(ch["passed"] for ch in r.json()["checks"])
    assert client.get(f"/api/projects/{pid}/model-versions").json() == []  # nothing persisted
