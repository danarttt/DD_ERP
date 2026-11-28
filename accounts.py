import re
import secrets
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

from validation import clean_text

DEMO_EMAIL = "demo@dd-erp.example"
DEMO_NAME = "Demo User"
EMAIL_TAKEN = "An account with this email already exists."


def clean_name(name):
    return clean_text(name, "your name", 60)


def clean_email(email):
    email = clean_text(email, "an email address", 254).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    return email


def check_new_password(password):
    # Passwords are kept exactly as typed, so they do not go through clean_text.
    if not isinstance(password, str) or not 6 <= len(password) <= 128:
        raise ValueError("Use a password between 6 and 128 characters.")
    return password


def is_demo(user):
    return user is not None and user["email"] == DEMO_EMAIL


def register_user(db, name, email, password):
    name = clean_name(name)
    email = clean_email(email)
    password = check_new_password(password)
    # The demo address is reserved even before the demo account is first used.
    if email == DEMO_EMAIL:
        raise ValueError(EMAIL_TAKEN)
    try:
        return db.execute(
            "INSERT INTO users (email, name, password_hash) VALUES (?, ?, ?)",
            (email, name, generate_password_hash(password)),
        ).lastrowid
    except sqlite3.IntegrityError as error:
        raise ValueError(EMAIL_TAKEN) from error


def authenticate(db, email, password):
    if not isinstance(email, str) or not isinstance(password, str):
        return None
    user = db.execute(
        "SELECT id, email, name, password_hash FROM users WHERE email = ?",
        (email.strip().lower(),),
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        return None
    return user


def ensure_demo_user(db):
    """Return the id of the shared demo account, creating it on first use."""
    # Nobody knows the random password, so the account opens only through the demo button.
    db.execute(
        "INSERT INTO users (email, name, password_hash) VALUES (?, ?, ?) "
        "ON CONFLICT(email) DO NOTHING",
        (DEMO_EMAIL, DEMO_NAME, generate_password_hash(secrets.token_urlsafe(32))),
    )
    return db.execute("SELECT id FROM users WHERE email = ?", (DEMO_EMAIL,)).fetchone()["id"]


def update_profile(db, user_id, name, email):
    name = clean_name(name)
    email = clean_email(email)
    taken = db.execute(
        "SELECT 1 FROM users WHERE email = ? AND id != ?", (email, user_id)
    ).fetchone()
    if taken or email == DEMO_EMAIL:
        raise ValueError(EMAIL_TAKEN)
    try:
        db.execute("UPDATE users SET name = ?, email = ? WHERE id = ?", (name, email, user_id))
    except sqlite3.IntegrityError as error:
        raise ValueError(EMAIL_TAKEN) from error


def change_password(db, user_id, current, new):
    user = db.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    if (
        user is None
        or not isinstance(current, str)
        or not check_password_hash(user["password_hash"], current)
    ):
        raise ValueError("The current password is wrong.")
    new = check_new_password(new)
    db.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new), user_id)
    )


def delete_user(db, user_id):
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))
