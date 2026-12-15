github.com/alex-dev/my-awesome-project"""CampusVote - run:  pip install flask   then   python campusvote.py"""
import base64, csv, hashlib, io, json, os, random, secrets, threading
from datetime import datetime
from flask import Flask, request, session, redirect, render_template_string, flash, Response, abort
from werkzeug.security import generate_password_hash as hp, check_password_hash as ok

import time
os.environ["TZ"] = "Asia/Manila"  # server clocks are often UTC
if hasattr(time, "tzset"):
    time.tzset()

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 500_000
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "campusvote.json")
LOCK = threading.RLock()


def seed():
    pos = ["President", "Vice President", "Secretary"]
    names = ["Ana Reyes", "Ben Cruz", "Carla Lim", "Dan Ramos", "Ella Garcia", "Franz Tan"]
    return dict(status="setup", start="", end="", pos=pos, ballots=[], log=[],
                admins={"admin": {"pw": hp("admin123"), "role": "main"},
                        "student": {"pw": hp("student123"), "role": "student"}},
                voters={i: {"name": n, "pw": hp(p), "voted": False} for i, n, p in
                        [("2026-001", "Juan Dela Cruz", "1111"), ("2026-002", "Maria Santos", "2222")]},
                cands=[{"id": str(i + 1), "name": n, "pos": pos[i // 2], "photo": "",
                        "party": "Tinig" if i % 2 else "Sulong"} for i, n in enumerate(names)])


db = json.load(open(DATA)) if os.path.exists(DATA) else seed()


def save():
    with open(DATA + ".tmp", "w") as f:
        json.dump(db, f)
    os.replace(DATA + ".tmp", DATA)


def digest(prev, at, event):
    return hashlib.sha256((prev + at + event).encode()).hexdigest()


def audit(event):
    prev = db["log"][-1][2] if db["log"] else ""
    at = datetime.now().isoformat(timespec="seconds")
    db["log"].append([at, event, digest(prev, at, event)])


def intact():
    prev = ""
    for at, event, h in db["log"]:
        if digest(prev, at, event) != h:
            return False
        prev = h
    return True


def add_ballot(choices):
    code = secrets.token_hex(5).upper()
    db["ballots"].insert(random.randint(0, len(db["ballots"])), {"code": code, "c": choices})
    return code


def tally():
    out = {}
    for p in db["pos"]:
        rows = [(c, sum(b["c"].get(p) == c["id"] for b in db["ballots"]))
                for c in db["cands"] if c["pos"] == p]
        abstain = sum(b["c"].get(p) == "0" for b in db["ballots"])
        out[p] = (sorted(rows, key=lambda r: -r[1]), abstain)
    return out


PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>CampusVote</title><style>
body{font:16px system-ui;max-width:640px;margin:auto;padding:16px;background:#e9ecf7;color:#17214d}
h1{border-bottom:6px solid #f2c230}section{background:#fff;border-radius:6px;padding:14px;margin:14px 0}
input,select,button{font:inherit;padding:9px;margin:3px 0;border-radius:6px;border:2px solid #c3c9e2}
button{background:#4b2bbf;color:#fff;border:0}form.i{display:inline}img{width:40px;height:40px;border-radius:50%;vertical-align:middle}
label{display:block;padding:8px 0}label input{width:22px;height:22px;vertical-align:middle}small{overflow-wrap:anywhere}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}.grid div{background:#e9ecf7;border-radius:6px;padding:10px}big{display:block;font-size:2rem;font-weight:800}
.bar{height:10px;background:#e9ecf7;border-radius:5px}.bar i{display:block;height:100%;background:#4b2bbf;border-radius:5px}</style>
<h1>CampusVote</h1><a href=/lang>{{ 'English' if tl else 'Tagalog' }}</a>
{% if me %} | <a href=/logout>{{ T('Log out','Mag-logout') }}</a>{% endif %}
{% for m in get_flashed_messages() %}<p><b>{{m}}</b></p>{% endfor %}
{% macro f(a) %}<form method=post action="/do/{{a}}" enctype=multipart/form-data {{ 'class=i' if not caller }}>
<input type=hidden name=csrf value="{{csrf}}">{{ caller() if caller }}{% endmacro %}
{% macro x(a,k) %}<form class=i method=post action="/do/{{a}}"><input type=hidden name=csrf value="{{csrf}}"><input type=hidden name=k value="{{k}}"><button>×</button></form>{% endmacro %}
{% macro b(a,label) %}<form class=i method=post action="/do/{{a}}"><input type=hidden name=csrf value="{{csrf}}"><button>{{label}}</button></form>{% endmacro %}

{% if not me %}<section><h2>{{T('Sign in','Mag-sign in')}}</h2>
<form method=post action=/do/login><input type=hidden name=csrf value="{{csrf}}">
<input name=id placeholder="Student ID / username" required> <input name=pw type=password placeholder="PIN / password" required>
<button>{{T('Sign in','Pumasok')}}</button></form>
<p><small>Demo: 2026-001 / 1111, student / student123, admin / admin123</small></p></section>

{% elif role=='voter' %}
 {% if voter.voted %}<section><h2>{{T('Your vote is recorded','Naitala na ang boto mo')}}</h2>
 {% if session.receipt %}<p>Receipt: <b>{{session.receipt}}</b></p>{% endif %}
 {% call f('check') %}<input name=code placeholder="Receipt code"><button>{{T('Check','I-check')}}</button></form>{% endcall %}</section>
 {% elif db.status!='open' %}<section>{{T('Your ballot appears when voting is open.','Lalabas ang balota kapag bukas na ang botohan.')}}</section>
 {% else %}{% call f('vote') %}{% for p in db.pos %}{% set i=loop.index0 %}<section><h2>{{p}}</h2>
 {% for c in db.cands if c.pos==p %}<label><input type=radio name="p{{i}}" value="{{c.id}}" required>
 {% if c.photo %}<img src="{{c.photo}}">{% endif %} {{c.name}} <small>{{c.party}}</small></label>{% endfor %}
 <label><input type=radio name="p{{i}}" value="0" required> {{T('Abstain','Walang iboboto')}}</label></section>{% endfor %}
 <button onclick="return confirm('{{T('Submit final vote?','Isumite na ang boto?')}}')">{{T('Submit vote','Isumite ang boto')}}</button></form>{% endcall %}{% endif %}

{% else %}{% set total=db.voters|length %}{% set done=db.voters.values()|selectattr('voted')|list|length %}{% set pct=(done*100/total)|round|int if total else 0 %}
<section><h2>Dashboard</h2><div class=grid>
<div><big>{{total}}</big>{{T('Registered','Rehistrado')}}</div><div><big>{{done}}</big>{{T('Voted','Nakaboto')}}</div>
<div><big>{{total-done}}</big>{{T('Not yet','Hindi pa')}}</div><div><big>{{db.cands|length}}</big>{{T('Candidates','Kandidato')}}</div></div>
<p>Status: <b>{{db.status|upper}}</b></p><p>Turnout: <b>{{pct}}%</b></p><div class=bar><i style="width:{{pct}}%"></i></div>
{% for p,(rows,ab) in results.items() %}{% if rows and rows[0][1] %}<p>{{p}}: <b>{% for c,n in rows if n==rows[0][1] %}{{c.name}}{{', ' if not loop.last}}{% endfor %}</b>
({{ T('tied','tabla') if rows|length>1 and rows[1][1]==rows[0][1] else T('leading','nangunguna') }}, {{rows[0][1]}})</p>{% endif %}{% endfor %}</section>
{% if role=='main' %}<section><h2>{{T('Schedule and control','Iskedyul at kontrol')}}</h2>
 {% if db.status!='closed' %}{% call f('sched') %}Open <input type=datetime-local name=start value="{{db.start}}"><br>
 Close <input type=datetime-local name=end value="{{db.end}}"><button>Save</button></form>{% endcall %}
 {% if db.status=='setup' %}{{b('open',T('Open now','Buksan na'))}}{% else %}{{b('close',T('Close now','Isara na'))}} {{b('mock','Add mock votes')}}{% endif %}
 {% else %}{{b('reset',T('Start new election','Bagong eleksyon'))}}{% endif %}</section>
 <section><h2>{{T('Positions and candidates','Mga posisyon at kandidato')}}</h2>
 {% for p in db.pos %}<p><b>{{p}}</b> {% if db.status=='setup' %}{{x('delpos',p)}}{% endif %}</p>
 {% for c in db.cands if c.pos==p %}<div>{{c.name}} ({{c.party}}) {% if db.status=='setup' %}{{x('delcand',c.id)}}{% endif %}</div>{% endfor %}{% endfor %}
 {% if db.status=='setup' %}{% call f('addpos') %}<input name=pos placeholder="New position" required><button>+</button></form>{% endcall %}
 {% call f('addcand') %}<select name=pos>{% for p in db.pos %}<option>{{p}}</option>{% endfor %}</select>
 <input name=name placeholder="Candidate name" required> <input name=party placeholder="Partylist">
 <input type=file name=photo accept="image/*"> <button>Add candidate</button></form>{% endcall %}{% endif %}</section>
 <section><h2>Admin accounts</h2>{% for u,a in db.admins.items() if a.role=='student' %}<div>{{u}} {{x('deladmin',u)}}</div>{% endfor %}
 {% call f('addadmin') %}<input name=id placeholder=Username required> <input name=pw type=password placeholder=Password required><button>Add</button></form>{% endcall %}</section>{% endif %}
<section><h2>{{T('Voters','Mga botante')}}</h2>{% for i,v in db.voters.items() %}<div>{{v.name}} <small>{{i}}</small>: {{'✓' if v.voted else '—'}}</div>{% endfor %}
 {% if db.status!='closed' %}{% call f('addvoter') %}<input name=id placeholder="Student ID" required> <input name=name placeholder="Full name" required>
 <input name=pw type=password placeholder=PIN required><button>{{T('Register','Irehistro')}}</button></form>{% endcall %}{% endif %}</section>
<section><h2>{{T('Live results','Live na resulta')}}</h2>{% for p,(rows,ab) in results.items() %}<h3>{{p}}</h3>
 {% for c,n in rows %}<div>{% if c.photo %}<img src="{{c.photo}}">{% endif %} {{c.name}}: <b>{{n}}</b><div class=bar><i style="width:{{ n*100/db.ballots|length if db.ballots else 0 }}%"></i></div></div>{% endfor %}<small>Abstain: {{ab}}</small>{% endfor %}
 <p><a href=/csv>Download CSV</a></p></section>
<section><h2>Audit log</h2><p>{{'Log intact ✓' if intact else 'LOG WAS CHANGED!'}}</p>
 {% for at,e,h in db.log[-15:]|reverse %}<div><small>{{at}} {{e}} ({{h[:10]}})</small></div>{% endfor %}</section>
<script>setInterval(()=>{if(!/INPUT|SELECT/.test(document.activeElement.tagName)&&![...document.querySelectorAll('input:not([type=hidden]):not([type=datetime-local])')].some(i=>i.value))location.reload()},10000)</script>
{% endif %}"""


def role():
    u, kind = session.get("u"), session.get("kind")
    if kind == "admin" and u in db["admins"]:
        return db["admins"][u]["role"]
    return "voter" if kind == "voter" and u in db["voters"] else None


@app.before_request
def schedule():
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    with LOCK:
        if db["status"] == "setup" and db["start"] and now >= db["start"] and db["cands"]:
            db["status"] = "open"
            audit("Voting opened on schedule")
            save()
        if db["status"] == "open" and db["end"] and now >= db["end"]:
            db["status"] = "closed"
            audit("Voting closed on schedule")
            save()


@app.route("/")
def home():
    session.setdefault("csrf", secrets.token_hex(16))
    tl, r = session.get("tl", False), role()
    with LOCK:
        return render_template_string(
            PAGE, db=db, me=r, role=r, voter=db["voters"].get(session.get("u")),
            results=tally(), intact=intact(), csrf=session["csrf"], tl=tl,
            T=lambda en, fil: fil if tl else en)


@app.route("/lang")
def lang():
    session["tl"] = not session.get("tl")
    return redirect("/")


@app.route("/logout")
def logout():
    for key in ("u", "kind", "receipt"):
        session.pop(key, None)
    return redirect("/")


@app.route("/csv")
def export():
    if role() not in ("main", "student"):
        abort(403)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Position", "Candidate", "Votes"])
    safe = lambda s: "'" + s if s.startswith(("=", "+", "-", "@")) else s
    with LOCK:
        for p, (rows, ab) in tally().items():
            for c, n in rows:
                w.writerow([safe(p), safe(c["name"]), n])
            w.writerow([safe(p), "Abstain", ab])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=results.csv"})


@app.post("/do/<action>")
def do(action):
    if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "-")):
        abort(400)
    with LOCK:
        msg = handle(action, {k: v.strip() for k, v in request.form.items()})
        save()
    if msg:
        flash(msg)
    return redirect("/")


def handle(a, f):
    uid, pw, r = f.get("id", ""), f.get("pw", ""), role()
    taken = uid in db["admins"] or uid in db["voters"]
    setup = db["status"] == "setup"
    if a == "login":
        for kind in ("admin", "voter"):
            user = db[kind + "s"].get(uid)
            if user and ok(user["pw"], pw):
                session.update(u=uid, kind=kind)
                return
        return "Wrong ID or password."
    if a == "check" and r == "voter":
        found = any(b["code"] == f.get("code", "").upper() for b in db["ballots"])
        return "This ballot was counted." if found else "Code not found."
    if a == "vote" and r == "voter":
        voter = db["voters"][session["u"]]
        choices = {p: f.get(f"p{i}") for i, p in enumerate(db["pos"])}
        valid = all(v == "0" or any(c["id"] == v and c["pos"] == p for c in db["cands"])
                    for p, v in choices.items())
        if db["status"] != "open" or voter["voted"] or not valid:
            return "Vote not accepted."
        voter["voted"] = True
        session["receipt"] = add_ballot(choices)
        audit("Ballot cast")
        return
    if r not in ("main", "student"):
        abort(403)
    if a == "addvoter":
        if not (uid and pw and f.get("name")) or taken or db["status"] == "closed":
            return "Fill in all fields with an unused ID."
        db["voters"][uid] = {"name": f["name"], "pw": hp(pw), "voted": False}
        audit("Voter registered")
        return
    if r != "main":
        abort(403)
    if a == "sched" and db["status"] != "closed":
        if f["start"] and f["end"] and f["end"] <= f["start"]:
            return "Closing must be after opening."
        db.update(start=f["start"], end=f["end"])
    elif a == "open" and setup and db["cands"]:
        db.update(status="open", start="")
    elif a == "close" and db["status"] == "open":
        db["status"] = "closed"
    elif a == "mock" and db["status"] == "open":
        for _ in range(10):
            add_ballot({p: random.choice([c["id"] for c in db["cands"] if c["pos"] == p] + ["0"])
                        for p in db["pos"]})
            db["voters"]["mock-" + secrets.token_hex(4)] = {"name": "Mock voter", "pw": "!", "voted": True}
    elif a == "reset" and db["status"] == "closed":
        db.update(status="setup", start="", end="", ballots=[])
        db["voters"] = {k: dict(v, voted=False) for k, v in db["voters"].items() if not k.startswith("mock-")}
    elif a == "addadmin" and uid and pw and not taken:
        db["admins"][uid] = {"pw": hp(pw), "role": "student"}
    elif a == "deladmin" and db["admins"].get(f.get("k"), {}).get("role") == "student":
        del db["admins"][f["k"]]
    elif a == "addpos" and setup and f.get("pos") and f["pos"] not in db["pos"]:
        db["pos"].append(f["pos"])
    elif a == "delpos" and setup:
        db["pos"] = [p for p in db["pos"] if p != f.get("k")]
        db["cands"] = [c for c in db["cands"] if c["pos"] != f.get("k")]
    elif a == "addcand" and setup and f.get("name") and f.get("pos") in db["pos"]:
        file, photo = request.files.get("photo"), ""
        if file and file.filename and file.mimetype in ("image/jpeg", "image/png"):
            photo = f"data:{file.mimetype};base64," + base64.b64encode(file.read()).decode()
        db["cands"].append({"id": secrets.token_hex(4), "name": f["name"], "pos": f["pos"],
                            "party": f.get("party", ""), "photo": photo})
    elif a == "delcand" and setup:
        db["cands"] = [c for c in db["cands"] if c["id"] != f.get("k")]
    else:
        return "Action not allowed."
    audit("Admin action: " + a)


@app.errorhandler(413)
def too_big(_):
    return "Photo is too large (max 500 KB). Go back and try a smaller one.", 413


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
