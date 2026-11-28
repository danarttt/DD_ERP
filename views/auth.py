from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

import accounts
from db import get_db

bp = Blueprint("auth", __name__)


def next_page():
    """Return where to go after sign-in, ignoring addresses that leave this site."""
    target = request.values.get("next", "")
    # Browsers read "//host" and "/\host" as another site.
    if target.startswith("/") and not target.startswith(("//", "/\\")):
        return target
    return url_for("dashboard.index")


def start_session(user_id):
    session.clear()
    session["user_id"] = user_id


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("dashboard.index"))
    if request.method == "GET":
        return render_template("login.html", form={})

    user = accounts.authenticate(
        get_db(), request.form.get("email"), request.form.get("password")
    )
    if user is None:
        page = render_template("login.html", error="Wrong email or password.", form=request.form)
        return page, 400
    start_session(user["id"])
    return redirect(next_page(), code=303)


@bp.route("/login/demo", methods=["POST"])
def demo():
    db = get_db()
    with db:
        user_id = accounts.ensure_demo_user(db)
    start_session(user_id)
    return redirect(next_page(), code=303)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("dashboard.index"))
    if request.method == "GET":
        return render_template("register.html", form={})

    db = get_db()
    try:
        with db:
            user_id = accounts.register_user(
                db,
                request.form.get("name"),
                request.form.get("email"),
                request.form.get("password"),
            )
    except ValueError as error:
        return render_template("register.html", error=str(error), form=request.form), 400
    start_session(user_id)
    flash("Your account is ready.")
    return redirect(url_for("dashboard.index"), code=303)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"), code=303)
