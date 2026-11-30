import os, sys, tempfile, pytest
os.environ["FS_ADMIN_PW"] = "AdminPass123"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import app as A
from risk import risk_score, risk_level

@pytest.fixture
def c(tmp_path):
    A.DB = str(tmp_path / "t.db"); A.MONGO = False
    for k in A._mem: A._mem[k].clear()
    A.init(); return A.app.test_client()

def tok(c, u="admin", p="AdminPass123"):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": p}).json["token"]}

def test_risk_math():
    assert risk_score(0, 0, 50, 100, 0) == 0 and risk_level(0) == "Low"
    assert risk_level(24.9) == "Low" and risk_level(25) == "Moderate" and risk_level(50) == "High" and risk_level(75) == "Critical"

def test_auth_and_rbac(c):
    assert c.post("/api/auth/login", json={"username": "admin", "password": "bad"}).status_code == 401
    assert c.post("/api/auth/register", json={"username": "ravi", "password": "short"}).status_code == 400
    assert c.post("/api/auth/register", json={"username": "ravi", "password": "longenough1"}).status_code == 201
    assert c.post("/api/rainfall", json={"intensity": 50}).status_code == 401
    assert c.post("/api/rainfall", json={"intensity": 50}, headers=tok(c, "ravi", "longenough1")).status_code == 403
    assert c.get("/api/users", headers=tok(c, "ravi", "longenough1")).status_code == 403

def test_rain_alerts_audit(c):
    h = tok(c)
    assert c.post("/api/rainfall", json={"intensity": 999}, headers=h).status_code == 400
    r = c.post("/api/rainfall", json={"intensity": 80}, headers=h)
    assert r.status_code == 200 and any(z["level"] == "High" for z in r.json["zones"])
    assert len(c.get("/api/alerts").json) > 0
    assert any(l["action"] == "rainfall" for l in c.get("/api/audit", headers=h).json["logs"])
    assert c.get("/api/dashboard").json["buildings_at_risk"] > 0

def test_incidents_and_teams(c):
    h = tok(c)
    assert c.get("/api/incidents").status_code == 401
    assert c.post("/api/incidents", json={"zone_id": 1}, headers=h).status_code == 400
    c.post("/api/incidents", json={"zone_id": 1, "description": "Waterlogged road"}, headers=h)
    assert c.post("/api/incidents/1/assign", json={"team_id": 1}, headers=h).status_code == 200
    assert c.get("/api/incidents", headers=h).json[0]["status"] == "In Progress"
    assert c.patch("/api/incidents/1", json={"status": "Resolved"}, headers=h).status_code == 200
    assert c.patch("/api/incidents/1", json={"status": "x"}, headers=h).status_code == 400

def test_drainage_evacuation_predict(c):
    h = tok(c)
    assert c.patch("/api/drainage/1", json={"blocked": 0}, headers=h).status_code == 200
    c.post("/api/rainfall", json={"intensity": 80}, headers=h)
    c.patch("/api/routes/1", json={"closed": 1}, headers=h)
    e = c.get("/api/evacuation/1").json
    assert e["closed_roads"] and all(s["zone_id"] in (3, 5) for s in e["shelters"])
    assert c.get("/api/evacuation/99").status_code == 404
    p = c.post("/api/predict", json={"zone_id": 1, "intensity": 90, "accum": 200}).json
    assert p["level"] in ("High", "Critical") and "disclaimer" in p
    assert c.post("/api/predict", json={"zone_id": 1}).status_code == 400
    assert c.post("/api/sensors/simulate", headers=h).json["readings"] == 5
    assert "incidents_by_status" in c.get("/api/reports/summary").json
