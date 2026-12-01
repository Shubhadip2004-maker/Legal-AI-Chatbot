"""Smart Legal Advice Chatbot - Flask backend.  Run:  python app.py"""
import json, re, sqlite3, time
from collections import defaultdict, deque
from pathlib import Path
import joblib
from flask import Flask, jsonify, request, send_from_directory
from nlp import Hybrid

BASE = Path(__file__).parent
DB = BASE / "data" / "chatbot.db"
CONF_MIN, MAX_LEN, RATE = 0.35, 500, 30          # confidence floor, max characters, requests per minute per IP


def ensure_storage():
    DB.parent.mkdir(parents=True, exist_ok=True)
    (BASE / "model").mkdir(parents=True, exist_ok=True)


ensure_storage()
SID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
SELF = re.compile(r"suicide|kill myself|end my life|want to die", re.I)
DANGER = re.compile(r"in danger|threaten|kill me|attack|kidnap|being beaten|hitting me", re.I)
HELLO = re.compile(r"^(hi|hello|hey|namaste|good (morning|evening|afternoon))\b", re.I)
THANKS = re.compile(r"^(thanks|thank you|ok|okay)\b", re.I)
FOLLOW = {"docs": re.compile(r"document|paper|proof|bring", re.I),
          "time": re.compile(r"how long|duration|how many (days|months|weeks)", re.I),
          "cost": re.compile(r"free|cost|fee|afford|charge|expens|pay for", re.I)}

app = Flask(__name__, static_folder="static", static_url_path="/static")
KB = json.loads((BASE / "knowledge.json").read_text(encoding="utf-8"))
TOPICS = {t["id"]: t for t in KB["topics"]}

if not (BASE / "model" / "model.joblib").exists():      # first run: train automatically
    import train; train.main()
BRAIN = Hybrid(joblib.load(BASE / "model" / "model.joblib"), KB["topics"])

def db():
    ensure_storage()
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row; return con

def init_db():
    with db() as c:
        c.executescript("""CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
            role TEXT NOT NULL, text TEXT NOT NULL, topic TEXT, confidence REAL, payload TEXT, ts REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS ix_sess ON messages(session_id, id);
            CREATE TABLE IF NOT EXISTS feedback(message_id INTEGER PRIMARY KEY, helpful INTEGER NOT NULL, ts REAL NOT NULL);""")
init_db()

def save(sid, role, text, topic=None, conf=None, payload=None):
    with db() as c:
        cur = c.execute("INSERT INTO messages(session_id,role,text,topic,confidence,payload,ts) VALUES(?,?,?,?,?,?,?)",
                        (sid, role, text, topic, conf, json.dumps(payload) if payload else None, time.time()))
        return cur.lastrowid

def last_topic(sid):
    with db() as c:
        r = c.execute("SELECT topic FROM messages WHERE session_id=? AND role='bot' AND topic IS NOT NULL ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    return TOPICS.get(r["topic"]) if r else None

hits = defaultdict(deque)
@app.before_request
def limit():
    if request.path.startswith("/api/") and request.method == "POST":
        q, now = hits[request.remote_addr], time.time()
        while q and now - q[0] > 60: q.popleft()
        if len(q) >= RATE: return jsonify(error="Too many requests. Please wait a minute."), 429
        q.append(now)

def err(msg, code=400): return jsonify(error=msg), code

def reply(sid, user_text, payload, topic=None, conf=None):
    save(sid, "user", user_text)
    payload["message_id"] = save(sid, "bot", payload.get("title") or payload.get("text", ""), topic, conf, payload)
    return jsonify(payload)

@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    sid, text, fu = data.get("session_id", ""), str(data.get("message", "")).strip(), data.get("followup")
    if not SID.match(sid): return err("Invalid session id.")
    if not text: return err("Please type a question.")
    if len(text) > MAX_LEN: return err(f"Please keep your question under {MAX_LEN} characters.")
    last = last_topic(sid)
    if SELF.search(text):
        return reply(sid, text, {"type": "safety", "text": "You are not alone. Please talk to someone now. In India you can call Tele-MANAS on 14416, or call 112 if you are in immediate danger."})
    if fu in FOLLOW and last:
        return reply(sid, text, {"type": "followup", "title": KB["followup_labels"][fu], "text": KB["followups"][last["cat"]][fu]}, last["id"])
    if len(text.split()) < 4 and HELLO.match(text): return reply(sid, text, {"type": "greeting", "text": "Hello! Tell me what legal situation you are facing, and I’ll explain what you can do."})
    if THANKS.match(text): return reply(sid, text, {"type": "text", "text": "You’re welcome. If you have another question, just type it."})
    probs = sorted(BRAIN.predict(text).items(), key=lambda kv: -kv[1])
    (tid, p1), (sid2, p2) = probs[0], probs[1]
    alert = bool(DANGER.search(text))
    if p1 < CONF_MIN:
        if last and len(text.split()) <= 8:                      # weak match: try a typed follow-up
            for key, rx in FOLLOW.items():
                if rx.search(text):
                    return reply(sid, text, {"type": "followup", "title": KB["followup_labels"][key], "text": KB["followups"][last["cat"]][key]}, last["id"])
        return reply(sid, text, {"type": "unsure", "alert": alert})
    t = TOPICS[tid]
    out = {"type": "answer", "topic": {k: t[k] for k in ("id", "cat", "title", "summary", "know", "steps", "help")},
           "title": t["title"], "confidence": round(100 * min(p1, .96)), "alert": alert}
    if p2 >= 0.2: out["alternative"] = {"id": sid2, "title": TOPICS[sid2]["title"]}
    return reply(sid, text, out, tid, p1)

@app.post("/api/topic")
def pick_topic():                 # user tapped a suggestion such as "You may also mean"
    data = request.get_json(silent=True) or {}
    sid, t = data.get("session_id", ""), TOPICS.get(data.get("topic_id"))
    if not SID.match(sid) or not t: return err("Invalid request.")
    out = {"type": "answer", "topic": {k: t[k] for k in ("id", "cat", "title", "summary", "know", "steps", "help")}, "title": t["title"], "confidence": 100}
    return reply(sid, t["title"], out, t["id"], 1.0)

@app.post("/api/feedback")
def feedback():
    data = request.get_json(silent=True) or {}
    try: mid, helpful = int(data["message_id"]), 1 if data["helpful"] else 0
    except (KeyError, TypeError, ValueError): return err("Invalid feedback.")
    with db() as c: c.execute("INSERT OR REPLACE INTO feedback VALUES(?,?,?)", (mid, helpful, time.time()))
    return jsonify(ok=True)

@app.get("/api/history")
def history():
    sid = request.args.get("session_id", "")
    if not SID.match(sid): return err("Invalid session id.")
    with db() as c: rows = c.execute("SELECT * FROM (SELECT * FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 60) ORDER BY id", (sid,)).fetchall()
    return jsonify([{"role": r["role"], "text": r["text"], "payload": json.loads(r["payload"]) if r["payload"] else None} for r in rows])

@app.get("/api/topics")
def topics(): return jsonify(KB["categories"])

@app.get("/api/metrics")
def metrics(): return jsonify(json.loads((BASE / "model" / "metrics.json").read_text()))

@app.get("/api/stats")
def stats():
    with db() as c:
        q = lambda s: c.execute(s).fetchone()[0]
        return jsonify(sessions=q("SELECT COUNT(DISTINCT session_id) FROM messages"), questions=q("SELECT COUNT(*) FROM messages WHERE role='user'"),
                       helpful=q("SELECT COUNT(*) FROM feedback WHERE helpful=1"), not_helpful=q("SELECT COUNT(*) FROM feedback WHERE helpful=0"),
                       avg_confidence=round(q("SELECT COALESCE(AVG(confidence),0) FROM messages WHERE role='bot' AND confidence IS NOT NULL") * 100, 1))

@app.get("/api/health")
def health(): return jsonify(status="ok", topics=len(TOPICS))

@app.get("/")
def index(): return send_from_directory(app.static_folder, "index.html")

@app.errorhandler(404)
def nf(e): return err("Not found.", 404)
@app.errorhandler(500)
def ise(e): return err("Server error. Please try again.", 500)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
