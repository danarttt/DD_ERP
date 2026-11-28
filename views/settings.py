from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

import accounts
from db import get_db, save_settings
from validation import clean_text, parse_whole_number

bp = Blueprint("settings", __name__)

DEMO_NOTE = "This is the shared demo account. Create your own account to try this."


def settings_page(error=None):
    page = render_template(
        "settings.html",
        error=error,
        form=request.form if error else {},
        demo=accounts.is_demo(g.user),
        demo_note=DEMO_NOTE,
    )
    return (page, 400) if error else page


def saved(message):
    flash(message)
    return redirect(url_for("settings.index"), code=303)


@bp.route("/settings", methods=["GET"])
def index():
    return settings_page()


@bp.route("/settings/profile", methods=["POST"])
def update_profile():
    if accounts.is_demo(g.user):
        return settings_page(DEMO_NOTE)
    db = get_db()
    try:
        with db:
            accounts.update_profile(
                db, g.user["id"], request.form.get("name"), request.form.get("email")
            )
    except ValueError as error:
        return settings_page(str(error))
    return saved("Profile saved.")


@bp.route("/settings/password", methods=["POST"])
def change_password():
    if accounts.is_demo(g.user):
        return settings_page(DEMO_NOTE)
    db = get_db()
    try:
        with db:
            accounts.change_password(
                db,
                g.user["id"],
                request.form.get("current_password"),
                request.form.get("new_password"),
            )
    except ValueError as error:
        return settings_page(str(error))
    return saved("Password changed.")


@bp.route("/settings/workspace", methods=["POST"])
def update_workspace():
    try:
        company = clean_text(request.form.get("company"), "a company name", 40)
        currency = clean_text(request.form.get("currency"), "a currency symbol", 3)
        low_stock = parse_whole_number(request.form.get("low_stock"))
        if low_stock is None or low_stock > 1000:
            raise ValueError("Enter a low stock threshold from 0 to 1000.")
    except ValueError as error:
        return settings_page(str(error))
    db = get_db()
    with db:
        save_settings(db, {"company": company, "currency": currency, "low_stock": low_stock})
    return saved("Workspace settings saved.")


@bp.route("/settings/delete-account", methods=["POST"])
def delete_account():
    if accounts.is_demo(g.user):
        return settings_page(DEMO_NOTE)
    if request.form.get("confirm") != "yes":
        return settings_page("Tick the box to confirm that you want to delete your account.")
    db = get_db()
    with db:
        accounts.delete_user(db, g.user["id"])
    session.clear()
    flash("Your account has been deleted.")
    return redirect(url_for("auth.login"), code=303)
