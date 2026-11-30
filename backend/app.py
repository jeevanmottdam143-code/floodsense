import os, sys, sqlite3, datetime
from flask import Flask, jsonify, request
from flask_cors import CORS
from risk import risk_score, risk_level

DB = os.environ.get("FS_DB_PATH", "floodsense.db")
# Restrict browser API access to explicitly configured frontend origins.
# Set FS_CORS_ORIGINS to a comma-separated list for deployed environments.
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "FS_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
if not ALLOWED_ORIGINS:
    raise RuntimeError("FS_CORS_ORIGINS must contain at least one allowed origin")
app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": ALLOWED_ORIGINS}})

# ---- MongoDB (rainfall, predictions, alert logs) with in-memory fallback ----
try:
    from pymongo import MongoClient
    _m = MongoClient(os.environ.get("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=800)
    _m.server_info(); mdb = _m["floodsense"]; MONGO = True
except Exception:
    mdb = None; MONGO = False
_mem = {"rainfall": [], "alerts": []}

def mongo_add(col, doc):
    if MONGO: mdb[col].insert_one(dict(doc))
    else: _mem[col].append(doc)

def mongo_latest(col, n=20):
    if MONGO: return list(mdb[col].find({}, {"_id": 0}).sort("time", -1).limit(n))
    return list(reversed(_mem[col]))[:n]

# ---- SQLite (users/buildings/drainage/zones/incidents) ----
def db():
    # Ensure the configured database directory exists (important for Docker volumes).
    db_dir = os.path.dirname(os.path.abspath(DB))
    os.makedirs(db_dir, exist_ok=True)
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c

def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS zones(id INTEGER PRIMARY KEY, name TEXT, lat REAL, lon REAL,
        elevation REAL, drain_capacity REAL, incidents INTEGER);
    CREATE TABLE IF NOT EXISTS buildings(id INTEGER PRIMARY KEY, name TEXT, type TEXT, zone_id INTEGER);
    CREATE TABLE IF NOT EXISTS drainage(id INTEGER PRIMARY KEY, zone_id INTEGER, capacity REAL, blocked INTEGER);
    CREATE TABLE IF NOT EXISTS incidents(id INTEGER PRIMARY KEY, zone_id INTEGER, description TEXT,
        status TEXT DEFAULT 'Open', created TEXT);
    """)
    if not c.execute("SELECT 1 FROM zones").fetchone():  # SIMULATED demo data
        z = [("Riverside",12.975,77.590,4,35,5),("Old Market",12.968,77.600,12,50,3),
             ("Hill Colony",12.985,77.580,38,85,0),("Lakeview",12.960,77.585,6,40,4),
             ("Tech Park",12.990,77.605,22,70,1)]
        c.executemany("INSERT INTO zones(name,lat,lon,elevation,drain_capacity,incidents) VALUES(?,?,?,?,?,?)", z)
        b = [("City Hospital","Hospital",1),("Govt School","School",1),("Relief Shelter","Shelter",3),
             ("Market Complex","Commercial",2),("Lake School","School",4),("Apartments A","Residential",4)]
        c.executemany("INSERT INTO buildings(name,type,zone_id) VALUES(?,?,?)", b)
        c.executemany("INSERT INTO drainage(zone_id,capacity,blocked) VALUES(?,?,?)",
                      [(1,35,1),(2,50,0),(3,85,0),(4,40,1),(5,70,0)])
        c.commit()
    c.close()

def current_rain():
    r = mongo_latest("rainfall", 50)
    return (r[0]["intensity"] if r else 0.0, sum(x["intensity"] for x in r))

def zones_with_risk():
    inten, accum = current_rain(); c = db(); out = []
    for z in c.execute("SELECT * FROM zones"):
        s = risk_score(inten, accum, z["elevation"], z["drain_capacity"], z["incidents"])
        out.append({**dict(z), "score": s, "level": risk_level(s)})
    c.close(); return out

@app.get("/api/status")
def status(): return {"mongo": MONGO, "note": "Simulated risk estimates, not validated predictions"}

@app.post("/api/rainfall")
def add_rain():
    v = request.get_json(force=True).get("intensity")
    if not isinstance(v, (int, float)) or not 0 <= v <= 300:
        return {"error": "intensity must be 0-300 mm/hr"}, 400
    mongo_add("rainfall", {"intensity": float(v), "time": datetime.datetime.utcnow().isoformat()})
    zs = zones_with_risk()
    for z in zs:
        if z["level"] in ("High", "Critical"):
            mongo_add("alerts", {"zone": z["name"], "level": z["level"], "score": z["score"],
                                 "time": datetime.datetime.utcnow().isoformat()})
    return {"zones": zs}

@app.get("/api/zones")
def zones(): return jsonify(zones_with_risk())

@app.get("/api/buildings")
def buildings():
    zs = {z["id"]: z for z in zones_with_risk()}; c = db()
    out = [{**dict(b), "zone": zs[b["zone_id"]]["name"], "level": zs[b["zone_id"]]["level"],
            "score": zs[b["zone_id"]]["score"]} for b in c.execute("SELECT * FROM buildings")]
    c.close(); return jsonify(out)

@app.get("/api/drainage")
def drainage():
    c = db(); r = [dict(x) for x in c.execute("SELECT * FROM drainage")]; c.close(); return jsonify(r)

@app.get("/api/alerts")
def alerts(): return jsonify(mongo_latest("alerts"))

@app.route("/api/incidents", methods=["GET", "POST"])
def incidents():
    c = db()
    if request.method == "POST":
        d = request.get_json(force=True)
        if not d.get("description") or not d.get("zone_id"): return {"error": "zone_id and description required"}, 400
        c.execute("INSERT INTO incidents(zone_id,description,created) VALUES(?,?,?)",
                  (d["zone_id"], d["description"], datetime.datetime.utcnow().isoformat())); c.commit()
    r = [dict(x) for x in c.execute("SELECT * FROM incidents ORDER BY id DESC")]; c.close(); return jsonify(r)

@app.get("/api/dashboard")
def dashboard():
    zs = zones_with_risk(); inten, accum = current_rain()
    bs = [b for b in buildings().json if b["level"] in ("High", "Critical")]
    return {"rain_now": inten, "rain_total": accum, "zones_high": sum(z["level"] in ("High","Critical") for z in zs),
            "buildings_at_risk": len(bs), "mongo": MONGO}

import extras
extras.register(sys.modules[__name__])
socketio = sys.modules[__name__].socketio
if __name__ == "__main__":
    init(); socketio.run(app, host="0.0.0.0", port=5000, debug=os.environ.get("FS_DEBUG") == "1", allow_unsafe_werkzeug=True)
else:
    init()
