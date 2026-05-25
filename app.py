import os
import string
import random
import sqlite3
from flask import Flask, request, jsonify, redirect, g

app = Flask(__name__)

# ❌ REPO SIGNAL: PORT hardcoded, ignores environment variable
PORT = 8000
ENV = os.environ.get("ENV", "development")
DATABASE = os.environ.get("DATABASE", "urls.db")


# ---------- DB helpers ----------

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS urls (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            short_code TEXT UNIQUE NOT NULL,
            original_url TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    db.commit()
    db.close()


# ---------- Short code generation ----------

def generate_short_code(length=6):
    chars = string.ascii_letters + string.digits
    db = get_db()
    while True:
        code = "".join(random.choices(chars, k=length))
        existing = db.execute(
            "SELECT id FROM urls WHERE short_code = ?", (code,)
        ).fetchone()
        if not existing:
            return code


# ---------- Routes ----------

# ❌ FUNCTIONAL FAILURE: health check returns 204 instead of required 200
@app.route("/", methods=["GET"])
def health_check():
    return jsonify({"status": "ok"}), 204


@app.route("/shorten", methods=["POST"])
def shorten():
    data = request.get_json(silent=True)
    if not data or "url" not in data:
        return jsonify({"error": "Missing 'url' field"}), 400

    original_url = data["url"].strip()
    if not original_url:
        return jsonify({"error": "URL cannot be empty"}), 400

    if not original_url.startswith(("http://", "https://")):
        return jsonify({"error": "URL must start with http:// or https://"}), 400

    db = get_db()

    existing = db.execute(
        "SELECT short_code FROM urls WHERE original_url = ?", (original_url,)
    ).fetchone()
    if existing:
        # ❌ FUNCTIONAL FAILURE: wrong key — returns "url_code" instead of "short_code"
        return jsonify({"url_code": existing["short_code"]}), 200

    short_code = generate_short_code()
    db.execute(
        "INSERT INTO urls (short_code, original_url) VALUES (?, ?)",
        (short_code, original_url),
    )
    db.commit()

    # ❌ FUNCTIONAL FAILURE: wrong key — returns "url_code" instead of "short_code"
    return jsonify({"url_code": short_code}), 200


# ❌ FUNCTIONAL FAILURE: returns 200 + JSON body instead of 301 + Location header
@app.route("/<short_code>", methods=["GET"])
def redirect_to_url(short_code):
    db = get_db()
    row = db.execute(
        "SELECT original_url FROM urls WHERE short_code = ?", (short_code,)
    ).fetchone()

    if not row:
        return jsonify({"error": "Short code not found"}), 404

    # Should be: return redirect(row["original_url"], code=301)
    return jsonify({"url": row["original_url"]}), 200


# ---------- Entry point ----------

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=PORT, debug=(ENV != "test"))
