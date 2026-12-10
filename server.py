"""Small same-origin web server and SQLite API for the Foodie prototype."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import mimetypes
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterator
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATABASE_PATH = DATA_DIR / "foodie.db"
SCHEMA_PATH = ROOT / "schema.sql"
SESSION_COOKIE = "foodie_session"
SESSION_DAYS = 30
PASSWORD_ITERATIONS = 310_000
MAX_REQUEST_BYTES = 16_384
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat()


def connect_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def database_connection() -> Iterator[sqlite3.Connection]:
    connection = connect_db()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database() -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with database_connection() as connection:
        connection.executescript(schema)
        author = connection.execute("SELECT id FROM users WHERE email = ?", ("emma@foodie.local",)).fetchone()
        if author is None:
            salt = secrets.token_bytes(16)
            author_id = connection.execute(
                "INSERT INTO users (full_name, username, email, password_hash, password_salt, profile_image, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("Emma Wilson", "emma.cooks", "emma@foodie.local", base64.b64encode(hash_password(secrets.token_urlsafe(32), salt)).decode("ascii"), base64.b64encode(salt).decode("ascii"), "img/Portrait photo.png", as_iso(utc_now())),
            ).lastrowid
        else:
            author_id = author["id"]

        recipe = connection.execute("SELECT id FROM recipes WHERE title = ?", ("Lemon ricotta pasta",)).fetchone()
        if recipe is None:
            category = connection.execute("SELECT id FROM categories WHERE slug = 'vegetarian'").fetchone()
            now = as_iso(utc_now())
            recipe_id = connection.execute(
                "INSERT INTO recipes (user_id, title, description, cover_image, category_id, cooking_time, prep_time, difficulty, servings, rating, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'published', ?, ?)",
                (author_id, "Lemon ricotta pasta", "Creamy, bright and ready in 25 minutes. Your new favorite way to bring a little sunshine to the dinner table.", "img/Pastatwo photo.png", category["id"] if category else None, 15, 10, "easy", 4, 4.9, now, now),
            ).lastrowid
            ingredients = [("400 g", "rigatoni pasta"), ("250 g", "ricotta"), ("1", "lemon, zest and juice"), ("100 g", "baby spinach"), ("100 g", "frozen peas"), ("40 g", "grated Parmesan"), ("2 tbsp", "olive oil"), (None, "Salt, pepper & fresh basil")]
            connection.executemany("INSERT INTO ingredients (recipe_id, amount, name, sort_order) VALUES (?, ?, ?, ?)", [(recipe_id, amount, name, index) for index, (amount, name) in enumerate(ingredients)])
            steps = ["Get the pasta going|Bring a large pot of salted water to a boil. Cook the rigatoni according to the package directions. Add the peas for the final 2 minutes. Reserve 250 ml of pasta water, then drain.", "Make the lemon ricotta sauce|In a large bowl, whisk together the ricotta, lemon zest, lemon juice, olive oil and Parmesan. Season with salt and plenty of black pepper.", "Bring it all together|Add the hot pasta, peas and spinach to the sauce. Toss gently, adding the reserved pasta water a little at a time until silky. The heat will wilt the spinach.", "Finish and enjoy|Divide between warm bowls. Top with fresh basil, extra Parmesan and a little more lemon zest. Serve straight away."]
            connection.executemany("INSERT INTO instructions (recipe_id, step_number, description) VALUES (?, ?, ?)", [(recipe_id, index, step) for index, step in enumerate(steps, 1)])
            connection.execute("INSERT INTO comments (user_id, recipe_id, content, created_at) VALUES (?, ?, ?, ?)", (author_id, recipe_id, "I love adding extra lemon zest at the end. If your sauce feels thick, another splash of pasta water works wonders!", as_iso(utc_now() - timedelta(days=2))))


def public_user(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "created_at": row["created_at"],
    }


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
    )


class FoodieHandler(BaseHTTPRequestHandler):
    server_version = "FoodieDevServer/1.0"

    def send_json(self, status: HTTPStatus, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict[str, object] | None:
        content_type = self.headers.get("Content-Type", "")
        if "application/json" not in content_type.lower():
            self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Send JSON data."})
            return None

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid request size."})
            return None

        if length <= 0 or length > MAX_REQUEST_BYTES:
            self.send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Request is too large or empty."})
            return None

        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON data."})
            return None

        if not isinstance(payload, dict):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid request data."})
            return None
        return payload

    def set_session_cookie(self, token: str, remember_me: bool) -> None:
        cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax"
        if remember_me:
            cookie += f"; Max-Age={SESSION_DAYS * 24 * 60 * 60}"
        self.send_header("Set-Cookie", cookie)

    def clear_session_cookie(self) -> None:
        self.send_header(
            "Set-Cookie",
            f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0",
        )

    def issue_session(self, user_id: int, remember_me: bool) -> str:
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        created_at = as_iso(utc_now())
        expires_at = as_iso(utc_now() + timedelta(days=SESSION_DAYS))
        with database_connection() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE expires_at IS NOT NULL AND expires_at <= ?",
                (created_at,),
            )
            connection.execute(
                "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (token_hash, user_id, created_at, expires_at),
            )
        return token

    def get_cookie_token(self) -> str | None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def get_current_user(self) -> sqlite3.Row | None:
        token = self.get_cookie_token()
        if not token:
            return None

        token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
        with database_connection() as connection:
            row = connection.execute(
                """
                SELECT users.*, sessions.expires_at AS session_expires_at FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if not row:
                return None

            if row["session_expires_at"]:
                expires_at = datetime.fromisoformat(row["session_expires_at"])
                if expires_at <= utc_now():
                    connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
                    return None
            return row

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/me/saved-recipes":
            user = self.get_current_user()
            if user is None:
                self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Not signed in."})
                return
            try:
                with database_connection() as connection:
                    saved = connection.execute(
                        "SELECT recipes.id, recipes.title, recipes.cover_image, recipes.cooking_time, recipes.prep_time, recipes.difficulty, categories.name AS category_name, users.full_name AS author_name FROM saved_recipes JOIN recipes ON recipes.id = saved_recipes.recipe_id JOIN users ON users.id = recipes.user_id LEFT JOIN categories ON categories.id = recipes.category_id WHERE saved_recipes.user_id = ? AND recipes.status = 'published' ORDER BY saved_recipes.created_at DESC",
                        (user["id"],),
                    ).fetchall()
                self.send_json(HTTPStatus.OK, {"recipes": [dict(row) for row in saved]})
            except sqlite3.Error:
                self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Database error."})
            return
        recipe_match = re.fullmatch(r"/api/recipes/(\d+)(?:/(comments))?", path)
        if recipe_match:
            try:
                self.get_recipe(int(recipe_match.group(1)), comments_only=bool(recipe_match.group(2)))
            except sqlite3.Error:
                self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Database error."})
            return
        if path == "/api/me":
            try:
                user = self.get_current_user()
            except sqlite3.Error:
                self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Database error."})
                return
            if user is None:
                self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Not signed in."})
            else:
                self.send_json(HTTPStatus.OK, {"user": public_user(user)})
            return

        self.serve_static(path)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        recipe_match = re.fullmatch(r"/api/recipes/(\d+)/(save|comments)", path)
        if path not in {"/api/register", "/api/login", "/api/logout"} and not recipe_match:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            return

        payload = self.read_json()
        if payload is None:
            return

        try:
            if path == "/api/register":
                self.register(payload)
            elif path == "/api/login":
                self.login(payload)
            elif recipe_match:
                recipe_id = int(recipe_match.group(1))
                if recipe_match.group(2) == "save":
                    self.toggle_saved_recipe(recipe_id, payload)
                else:
                    self.post_recipe_comment(recipe_id, payload)
            else:
                self.logout()
        except sqlite3.Error:
            self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Database error. Please try again."})

    def get_recipe(self, recipe_id: int, comments_only: bool = False) -> None:
        with database_connection() as connection:
            if comments_only:
                comments = connection.execute("SELECT comments.id, comments.content, comments.created_at, users.full_name, users.profile_image FROM comments JOIN users ON users.id = comments.user_id WHERE comments.recipe_id = ? ORDER BY comments.created_at DESC, comments.id DESC", (recipe_id,)).fetchall()
                self.send_json(HTTPStatus.OK, {"comments": [dict(row) for row in comments]})
                return
            recipe = connection.execute("SELECT recipes.*, users.full_name AS author_name, users.profile_image AS author_image FROM recipes JOIN users ON users.id = recipes.user_id WHERE recipes.id = ? AND recipes.status = 'published'", (recipe_id,)).fetchone()
            if recipe is None:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "Recipe not found."})
                return
            ingredients = connection.execute("SELECT amount, name FROM ingredients WHERE recipe_id = ? ORDER BY sort_order, id", (recipe_id,)).fetchall()
            instructions = connection.execute("SELECT step_number, description FROM instructions WHERE recipe_id = ? ORDER BY step_number", (recipe_id,)).fetchall()
            user = self.get_current_user()
            saved = False
            if user:
                saved = connection.execute("SELECT 1 FROM saved_recipes WHERE user_id = ? AND recipe_id = ?", (user["id"], recipe_id)).fetchone() is not None
            self.send_json(HTTPStatus.OK, {"recipe": dict(recipe), "ingredients": [dict(row) for row in ingredients], "instructions": [dict(row) for row in instructions], "saved": saved})

    def toggle_saved_recipe(self, recipe_id: int, payload: dict[str, object]) -> None:
        user = self.get_current_user()
        if user is None:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sign in to save recipes."})
            return
        saved = payload.get("saved") is True
        with database_connection() as connection:
            if not connection.execute("SELECT 1 FROM recipes WHERE id = ?", (recipe_id,)).fetchone():
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "Recipe not found."})
                return
            if saved:
                connection.execute("INSERT OR IGNORE INTO saved_recipes (user_id, recipe_id, created_at) VALUES (?, ?, ?)", (user["id"], recipe_id, as_iso(utc_now())))
            else:
                connection.execute("DELETE FROM saved_recipes WHERE user_id = ? AND recipe_id = ?", (user["id"], recipe_id))
        self.send_json(HTTPStatus.OK, {"saved": saved})

    def post_recipe_comment(self, recipe_id: int, payload: dict[str, object]) -> None:
        user = self.get_current_user()
        if user is None:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Sign in to post a comment."})
            return
        content = str(payload.get("content", "")).strip()
        if not content or len(content) > 2000:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Write a comment of up to 2,000 characters."})
            return
        created_at = as_iso(utc_now())
        with database_connection() as connection:
            if not connection.execute("SELECT 1 FROM recipes WHERE id = ? AND status = 'published'", (recipe_id,)).fetchone():
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "Recipe not found."})
                return
            cursor = connection.execute("INSERT INTO comments (user_id, recipe_id, content, created_at) VALUES (?, ?, ?, ?)", (user["id"], recipe_id, content, created_at))
            comment_id = cursor.lastrowid
        self.send_json(HTTPStatus.CREATED, {"comment": {"id": comment_id, "content": content, "created_at": created_at, "full_name": user["full_name"], "profile_image": user["profile_image"]}})

    def register(self, payload: dict[str, object]) -> None:
        full_name = str(payload.get("full_name", "")).strip()
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        confirm_password = str(payload.get("confirm_password", ""))
        terms_accepted = payload.get("terms") is True

        if not full_name or len(full_name) > 100:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a name up to 100 characters long."})
            return
        if not EMAIL_PATTERN.fullmatch(email) or len(email) > 254:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a valid email address."})
            return
        if len(password) < 8 or not any(character.isdigit() for character in password):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Use at least 8 characters and include one number."})
            return
        if password != confirm_password:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Passwords do not match."})
            return
        if not terms_accepted:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Accept the terms to create an account."})
            return

        salt = secrets.token_bytes(16)
        digest = hash_password(password, salt)
        created_at = as_iso(utc_now())
        try:
            with database_connection() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, password_salt, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        full_name,
                        email,
                        base64.b64encode(digest).decode("ascii"),
                        base64.b64encode(salt).decode("ascii"),
                        created_at,
                    ),
                )
                user_id = cursor.lastrowid
        except sqlite3.IntegrityError:
            self.send_json(HTTPStatus.CONFLICT, {"error": "An account with this email already exists."})
            return

        token = self.issue_session(user_id, remember_me=False)
        self.send_response(HTTPStatus.CREATED)
        self.set_session_cookie(token, remember_me=False)
        body = json.dumps(
            {"user": {"id": user_id, "full_name": full_name, "email": email, "created_at": created_at}},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def login(self, payload: dict[str, object]) -> None:
        email = str(payload.get("email", "")).strip().lower()
        password = str(payload.get("password", ""))
        remember_me = payload.get("remember_me") is True
        if not EMAIL_PATTERN.fullmatch(email) or not password:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Enter a valid email and password."})
            return

        with database_connection() as connection:
            user = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user:
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Email or password is incorrect."})
            return

        try:
            salt = base64.b64decode(user["password_salt"], validate=True)
            saved_digest = base64.b64decode(user["password_hash"], validate=True)
        except (ValueError, TypeError):
            self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Account password data is invalid."})
            return

        submitted_digest = hash_password(password, salt)
        if not hmac.compare_digest(submitted_digest, saved_digest):
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "Email or password is incorrect."})
            return

        token = self.issue_session(user["id"], remember_me)
        body = json.dumps({"user": public_user(user)}, ensure_ascii=False).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.set_session_cookie(token, remember_me)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def logout(self) -> None:
        token = self.get_cookie_token()
        if token:
            token_hash = hashlib.sha256(token.encode("ascii", errors="ignore")).hexdigest()
            with database_connection() as connection:
                connection.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        self.send_response(HTTPStatus.OK)
        self.clear_session_cookie()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", "2")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b"{}")

    def serve_static(self, url_path: str) -> None:
        decoded = unquote(url_path)
        if decoded == "/":
            decoded = "/index.html"
        relative_path = Path(decoded.lstrip("/"))
        if any(part.startswith(".") or part == "data" for part in relative_path.parts):
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        target = (ROOT / relative_path).resolve()
        try:
            target.relative_to(ROOT)
        except ValueError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            target.relative_to(DATA_DIR.resolve())
        except ValueError:
            pass
        else:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        body = target.read_bytes()
        content_type, _ = mimetypes.guess_type(target.name)
        if content_type is None:
            content_type = "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    initialize_database()
    host = "127.0.0.1"
    port = 8000
    server = ThreadingHTTPServer((host, port), FoodieHandler)
    print(f"Foodie is running at http://{host}:{port}")
    print(f"SQLite database: {DATABASE_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
