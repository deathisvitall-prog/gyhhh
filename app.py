from flask import Flask, render_template, request, url_for, redirect, Response, abort, session, g
import os
import json
import sqlite3
import secrets
import functools
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

# ======================
# SAFE CONFIG (RENDER)
# ======================
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

# ======================
# PATHS
# ======================
BASE_DIR = os.getcwd()

DATA         = os.path.join(BASE_DIR, "data")
ADMIN_PASTES = os.path.join(DATA, "admin")
ANON_PASTES  = os.path.join(DATA, "other")
META_DIR     = os.path.join(DATA, "meta")
USERS_DB     = os.path.join(DATA, "users.db")

# Ensure folders exist (IMPORTANT FOR RENDER)
os.makedirs(DATA, exist_ok=True)
os.makedirs(ADMIN_PASTES, exist_ok=True)
os.makedirs(ANON_PASTES, exist_ok=True)
os.makedirs(META_DIR, exist_ok=True)

# ======================
# CONSTANTS
# ======================
RANKS = ["user", "moderator", "admin", "owner"]

RANK_COLORS = {
    "owner": "#ff3333",
    "admin": "#ff8800",
    "moderator": "#ffcc00",
    "user": "#44cc44",
    "anonymous": "#666666",
}

# ======================
# SAFE TEMPLATE LOAD
# ======================
template_path = os.path.join(DATA, "template")
if os.path.exists(template_path):
    with open(template_path, "r", encoding="utf-8") as f:
        _DEFAULT_POST_TEMPLATE = f.read()
else:
    _DEFAULT_POST_TEMPLATE = ""

# ======================
# DATABASE
# ======================
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(USERS_DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop("db", None)
    if db:
        db.close()

def init_db():
    db = sqlite3.connect(USERS_DB)
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            rank TEXT NOT NULL DEFAULT 'user',
            created_at TEXT NOT NULL
        )
    """)
    db.commit()
    db.close()

init_db()

# ======================
# USER HELPERS
# ======================
def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()

def login_required(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapper

@app.context_processor
def inject_globals():
    user = current_user()
    return dict(
        current_user=user,
        current_rank_color=RANK_COLORS.get(user["rank"] if user else "anonymous"),
        rank_colors=RANK_COLORS,
        RANKS=RANKS,
    )

# ======================
# META HELPERS
# ======================
def _save_meta(filename, author, rank):
    with open(os.path.join(META_DIR, filename + ".json"), "w", encoding="utf-8") as f:
        json.dump({"author": author, "rank": rank}, f)

def _load_meta(filename):
    path = os.path.join(META_DIR, filename + ".json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None

def _file_info(path, name):
    stats = os.stat(path)
    meta = _load_meta(name)
    return {
        "name": name,
        "size": round(stats.st_size / 1000, 2),
        "creation_date": datetime.utcfromtimestamp(int(stats.st_mtime)).strftime('%d-%m-%Y'),
        "creation_time": datetime.utcfromtimestamp(int(stats.st_mtime)).strftime('%H:%M:%S'),
        "author": meta["author"] if meta else None,
        "author_rank": meta["rank"] if meta else None,
    }

def _load_pastes(directory):
    if not os.path.exists(directory):
        return []

    posts = []
    for name in sorted(os.listdir(directory),
                       key=lambda n: os.path.getmtime(os.path.join(directory, n)),
                       reverse=True):
        path = os.path.join(directory, name)
        if os.path.isfile(path):
            posts.append(_file_info(path, name))
    return posts

# ======================
# ROUTES
# ======================
@app.route("/")
def index():
    query = request.args.get("q", "").strip()
    admin_posts = _load_pastes(ADMIN_PASTES)
    anon_posts = _load_pastes(ANON_PASTES)

    if query:
        q = query.lower()
        admin_posts = [p for p in admin_posts if q in p["name"].lower()]
        anon_posts = [p for p in anon_posts if q in p["name"].lower()]

    return render_template("index.html",
                           admin_posts_list=admin_posts,
                           anon_posts_list=anon_posts,
                           query=query)

@app.route("/new")
def new_paste():
    return render_template("new.html", paste_template_text=_DEFAULT_POST_TEMPLATE)

@app.route("/new_paste", methods=["POST"])
def new_paste_form_post():
    title = request.form.get("pasteTitle", "").replace("/", "_").strip()
    content = request.form.get("pasteContent", "")

    if not title or not content:
        return "Error: title and content required", 400

    user = current_user()
    is_admin = user and RANKS.index(user["rank"]) >= RANKS.index("admin")

    dest = ADMIN_PASTES if is_admin else ANON_PASTES

    with open(os.path.join(dest, title), "w", encoding="utf-8") as f:
        f.write(content)

    author = user["username"] if user else "Anonymous"
    rank = user["rank"] if user else "anonymous"
    _save_meta(title, author, rank)

    return redirect(url_for("index"))

# ======================
# AUTH (unchanged logic)
# ======================
@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            error = "Invalid login"
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("index"))

    return render_template("login.html", error=error)

@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        if password != confirm:
            error = "Passwords do not match"
        else:
            db = get_db()
            existing = db.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()

            if existing:
                error = "User exists"
            else:
                db.execute(
                    "INSERT INTO users (username, password_hash, rank, created_at) VALUES (?, ?, ?, ?)",
                    (username, generate_password_hash(password), "user",
                     datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
                )
                db.commit()
                return redirect(url_for("login"))

    return render_template("register.html", error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

# ======================
# ERROR HANDLERS
# ======================
@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404

@app.errorhandler(403)
def forbidden(e):
    return render_template("404.html"), 403

# ======================
# RUN LOCAL ONLY
# ======================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
