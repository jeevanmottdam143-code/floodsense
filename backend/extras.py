"""Auth/roles, audit, shelters+evacuation, drainage, incident mgmt, sensors, predict, reports, realtime."""
import os, math, secrets, random, datetime
from functools import wraps
from flask import request, g
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer
from flask_socketio import SocketIO
from risk import risk_score, risk_level

now = lambda: datetime.datetime.utcnow().isoformat()
MODEL = os.path.join(os.path.dirname(__file__), "..", "ai", "models", "flood_rf.joblib")

def hav(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c-a)*p/2)**2 + math.cos(a*p)*math.cos(c*p)*math.sin((d-b)*p/2)**2
    return 12742 * math.asin(math.sqrt(x))

def register(A):
    app, db = A.app, A.db
    app.config["SECRET_KEY"] = os.environ.get("FS_SECRET") or secrets.token_hex(16)
    ser = URLSafeTimedSerializer(app.config["SECRET_KEY"])
    allowed_origins = [
        origin.strip().rstrip("/")
        for origin in os.environ.get(
            "FS_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]
    if not allowed_origins:
        raise RuntimeError("FS_CORS_ORIGINS must contain at least one allowed origin")
    sio = A.socketio = SocketIO(app, cors_allowed_origins=allowed_origins)
    for k in ("flood_predictions", "sensor_readings"): A._mem.setdefault(k, [])

    def require(*roles):
        def deco(f):
            @wraps(f)
            def w(*a, **k):
                try: u = ser.loads(request.headers.get("Authorization", "").replace("Bearer ", ""), max_age=28800)
                except Exception: return {"error": "authentication required"}, 401
                if roles and u["role"] not in roles and u["role"] != "system_admin": return {"error": "forbidden"}, 403
                g.user = u; return f(*a, **k)
            return w
        return deco

    def audit(action, detail=""):
        c = db(); c.execute("INSERT INTO audit_logs(user,action,detail,time) VALUES(?,?,?,?)",
                            (g.user["u"] if "user" in g else "anon", action, detail, now())); c.commit(); c.close()

    orig_init = A.init
    def init():
        orig_init(); c = db()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, pw TEXT, role TEXT);
        CREATE TABLE IF NOT EXISTS shelters(id INTEGER PRIMARY KEY, name TEXT, lat REAL, lon REAL, capacity INTEGER, zone_id INTEGER);
        CREATE TABLE IF NOT EXISTS evacuation_routes(id INTEGER PRIMARY KEY, name TEXT, zone_id INTEGER, closed INTEGER DEFAULT 0, note TEXT);
        CREATE TABLE IF NOT EXISTS response_teams(id INTEGER PRIMARY KEY, name TEXT, status TEXT DEFAULT 'Available');
        CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, user TEXT, action TEXT, detail TEXT, time TEXT);
        """)
        if not c.execute("SELECT 1 FROM users").fetchone():
            pw = os.environ.get("FS_ADMIN_PW")
            if not pw: pw = secrets.token_urlsafe(8); print("Generated admin password (user 'admin'):", pw)
            c.execute("INSERT INTO users(username,pw,role) VALUES(?,?,?)", ("admin", generate_password_hash(pw), "system_admin"))
            c.executemany("INSERT INTO shelters(name,lat,lon,capacity,zone_id) VALUES(?,?,?,?,?)",
              [("Hill Community Hall",12.984,77.581,300,3),("Tech Park Auditorium",12.989,77.604,500,5),("Market School Ground",12.969,77.601,200,2)])
            c.executemany("INSERT INTO evacuation_routes(name,zone_id,note) VALUES(?,?,?)",
              [("Riverside Road",1,"Low bridge"),("Lake Road",4,"Underpass")])
            c.executemany("INSERT INTO response_teams(name) VALUES(?)", [("Rescue Team A",),("Rescue Team B",)])
            c.commit()
        c.close()
    A.init = init

    # ---- auth ----
    @app.post("/api/auth/register")
    def reg():
        d = request.get_json(force=True); u, p = str(d.get("username", "")).strip(), str(d.get("password", ""))
        if len(u) < 3 or len(p) < 8: return {"error": "username>=3 and password>=8 chars required"}, 400
        c = db()
        try: c.execute("INSERT INTO users(username,pw,role) VALUES(?,?,'citizen')", (u, generate_password_hash(p))); c.commit()
        except Exception: return {"error": "username taken"}, 409
        finally: c.close()
        return {"ok": True}, 201

    @app.post("/api/auth/login")
    def login():
        d = request.get_json(force=True); c = db()
        r = c.execute("SELECT * FROM users WHERE username=?", (d.get("username", ""),)).fetchone(); c.close()
        if not r or not check_password_hash(r["pw"], str(d.get("password", ""))): return {"error": "invalid credentials"}, 401
        return {"token": ser.dumps({"u": r["username"], "role": r["role"]}), "role": r["role"], "user": r["username"]}

    @app.get("/api/users")
    @require("system_admin")
    def users():
        c = db(); r = [dict(x) for x in c.execute("SELECT id,username,role FROM users")]; c.close(); return {"users": r}

    @app.post("/api/users/<int:uid>/role")
    @require("system_admin")
    def setrole(uid):
        role = request.get_json(force=True).get("role")
        if role not in ("system_admin","city_admin","weather_officer","drainage_officer","emergency_officer","field_worker","citizen"):
            return {"error": "invalid role"}, 400
        c = db(); c.execute("UPDATE users SET role=? WHERE id=?", (role, uid)); c.commit(); c.close()
        audit("set_role", f"user {uid} -> {role}"); return {"ok": True}

    @app.get("/api/audit")
    @require("city_admin")
    def auditlog():
        c = db(); r = [dict(x) for x in c.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 100")]; c.close(); return {"logs": r}

    # ---- protect existing endpoints without editing them ----
    vf, base = app.view_functions, app.view_functions["add_rain"]
    @require("weather_officer", "city_admin", "emergency_officer")
    def rain():
        r = base()
        if isinstance(r, dict):
            audit("rainfall", str(request.get_json(force=True).get("intensity")))
            sio.emit("risk_update", {"alerts": len(A.mongo_latest("alerts", 5))})
        return r
    vf["add_rain"] = rain
    vf["incidents"] = require()(vf["incidents"])

    # ---- drainage ----
    @app.route("/api/drainage/<int:did>", methods=["PATCH"])
    @require("drainage_officer", "city_admin")
    def drain(did):
        b = 1 if request.get_json(force=True).get("blocked") else 0
        c = db(); c.execute("UPDATE drainage SET blocked=? WHERE id=?", (b, did)); c.commit(); c.close()
        audit("drainage_blocked", f"{did}={b}"); return {"ok": True}

    # ---- incidents / teams ----
    @app.route("/api/incidents/<int:iid>", methods=["PATCH"])
    @require("field_worker", "emergency_officer", "city_admin")
    def inc_status(iid):
        s = request.get_json(force=True).get("status")
        if s not in ("Open", "In Progress", "Resolved"): return {"error": "invalid status"}, 400
        c = db(); c.execute("UPDATE incidents SET status=? WHERE id=?", (s, iid)); c.commit(); c.close()
        audit("incident_status", f"{iid}={s}"); return {"ok": True}

    @app.get("/api/teams")
    @require()
    def teams():
        c = db(); r = [dict(x) for x in c.execute("SELECT * FROM response_teams")]; c.close(); return {"teams": r}

    @app.post("/api/incidents/<int:iid>/assign")
    @require("emergency_officer", "city_admin")
    def assign(iid):
        t = request.get_json(force=True).get("team_id"); c = db()
        c.execute("UPDATE response_teams SET status=? WHERE id=?", (f"Assigned to incident {iid}", t))
        c.execute("UPDATE incidents SET status='In Progress' WHERE id=?", (iid,)); c.commit(); c.close()
        audit("assign_team", f"team {t} -> incident {iid}"); return {"ok": True}

    # ---- shelters / evacuation ----
    @app.get("/api/shelters")
    def shelters():
        c = db(); r = [dict(x) for x in c.execute("SELECT * FROM shelters")]; c.close(); return {"shelters": r}

    @app.route("/api/routes/<int:rid>", methods=["PATCH"])
    @require("emergency_officer", "city_admin")
    def route_close(rid):
        v = 1 if request.get_json(force=True).get("closed") else 0
        c = db(); c.execute("UPDATE evacuation_routes SET closed=? WHERE id=?", (v, rid)); c.commit(); c.close()
        audit("road_closure", f"{rid}={v}"); return {"ok": True}

    @app.get("/api/evacuation/<int:zid>")
    def evac(zid):
        zs = {z["id"]: z for z in A.zones_with_risk()}; z = zs.get(zid)
        if not z: return {"error": "zone not found"}, 404
        c = db(); sh = [dict(s) for s in c.execute("SELECT * FROM shelters")]
        closed = [dict(r) for r in c.execute("SELECT * FROM evacuation_routes WHERE zone_id=? AND closed=1", (zid,))]; c.close()
        safe = sorted(({**s, "distance_km": round(hav(z["lat"], z["lon"], s["lat"], s["lon"]), 2)}
                       for s in sh if zs[s["zone_id"]]["level"] not in ("High", "Critical")), key=lambda s: s["distance_km"])
        return {"zone": z["name"], "level": z["level"], "shelters": safe[:2], "closed_roads": closed,
                "note": "Straight-line distance only; verify road access with authorities"}

    # ---- prediction (rule-based + ML) ----
    @app.post("/api/predict")
    @require()
    def predict():
        d = request.get_json(force=True); c = db()
        z = c.execute("SELECT * FROM zones WHERE id=?", (d.get("zone_id"),)).fetchone(); c.close()
        try: i, a = float(d["intensity"]), float(d.get("accum", d["intensity"]))
        except Exception: return {"error": "numeric intensity required"}, 400
        if not z or i < 0 or a < 0: return {"error": "valid zone_id and non-negative values required"}, 400
        s = risk_score(i, a, z["elevation"], z["drain_capacity"], z["incidents"]); prob = None
        if os.path.exists(MODEL):
            import joblib
            prob = round(float(joblib.load(MODEL).predict_proba([[i, a, z["elevation"], z["drain_capacity"], z["incidents"]]])[0][1]), 3)
        out = {"zone": z["name"], "score": s, "level": risk_level(s), "ml_flood_probability": prob,
               "disclaimer": "Simulated estimate, not a validated flood prediction"}
        A.mongo_add("flood_predictions", {**out, "time": now()}); return out

    # ---- simulated sensors + reports ----
    @app.post("/api/sensors/simulate")
    @require("weather_officer", "city_admin")
    def sensors():
        inten, _ = A.current_rain(); n = 0
        for z in A.zones_with_risk():
            A.mongo_add("sensor_readings", {"zone": z["name"], "water_level_cm": round(random.uniform(0, 5) + inten * (100 - z["elevation"]*2) / 400, 1),
                                           "simulated": True, "time": now()}); n += 1
        return {"readings": n}

    @app.get("/api/sensors")
    @require()
    def sensor_list(): return {"sensors": A.mongo_latest("sensor_readings", 10)}

    @app.get("/api/reports/summary")
    @require()
    def report():
        c = db(); st = {r["status"]: r["n"] for r in c.execute("SELECT status,COUNT(*) n FROM incidents GROUP BY status")}; c.close()
        al = A.mongo_latest("alerts", 1000); by = {}
        for x in al: by[x["level"]] = by.get(x["level"], 0) + 1
        return {"incidents_by_status": st, "alerts_by_level": by,
                "rainfall_history": list(reversed([r["intensity"] for r in A.mongo_latest("rainfall", 20)]))}
