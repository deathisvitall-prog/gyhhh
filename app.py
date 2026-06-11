from flask import Flask, request, redirect, session

app = Flask(__name__)
app.secret_key = "change-this-later"

# simple memory storage (resets on restart, but stable on Render)
users = {}
posts = []

# -------------------
# HOME PAGE
# -------------------
@app.route("/")
def home():
    user = session.get("user")

    posts_html = ""
    for p in posts:
        posts_html += f"<p><b>{p['user']}:</b> {p['text']}</p>"

    return f"""
    <h1>Flask is Running on Render ✅</h1>

    {"Logged in as: " + user if user else "Not logged in"}

    <br><br>

    <a href="/login">Login</a> |
    <a href="/register">Register</a> |
    <a href="/logout">Logout</a>

    <hr>

    <h3>Create Post</h3>
    <form method="POST" action="/post">
        <input name="text" placeholder="say something">
        <button type="submit">Post</button>
    </form>

    <hr>

    <h3>Posts</h3>
    {posts_html}
    """

# -------------------
# REGISTER
# -------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u = request.form["user"]
        p = request.form["pass"]

        if u in users:
            return "User already exists"

        users[u] = p
        return redirect("/login")

    return """
    <h2>Register</h2>
    <form method="POST">
        <input name="user" placeholder="username">
        <input name="pass" type="password" placeholder="password">
        <button>Register</button>
    </form>
    """

# -------------------
# LOGIN
# -------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form["user"]
        p = request.form["pass"]

        if users.get(u) == p:
            session["user"] = u
            return redirect("/")
        return "Invalid login"

    return """
    <h2>Login</h2>
    <form method="POST">
        <input name="user" placeholder="username">
        <input name="pass" type="password" placeholder="password">
        <button>Login</button>
    </form>
    """

# -------------------
# LOGOUT
# -------------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# -------------------
# CREATE POST
# -------------------
@app.route("/post", methods=["POST"])
def post():
    user = session.get("user")
    if not user:
        return redirect("/login")

    text = request.form["text"]
    posts.insert(0, {"user": user, "text": text})

    return redirect("/")

# -------------------
# RENDER START FIX
# -------------------
if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
