from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from contacts import validate_task
from db import get_db

bp = Blueprint("tasks", __name__)

VIEWS = [("open", "Open"), ("done", "Done"), ("all", "All")]
FILTERS = {"open": "WHERE t.done = 0", "done": "WHERE t.done = 1", "all": ""}


def current_view():
    show = request.values.get("show")
    return show if show in FILTERS else "open"


def render_index(error=None):
    db = get_db()
    show = current_view()
    tasks = db.execute(
        "SELECT t.id, t.title, t.due_date, t.done, t.customer_id, c.name AS customer_name "
        "FROM tasks t LEFT JOIN customers c ON c.id = t.customer_id "
        f"{FILTERS[show]} ORDER BY t.done, t.due_date IS NULL, t.due_date, t.id"
    ).fetchall()
    done, total = db.execute("SELECT COALESCE(SUM(done), 0), COUNT(*) FROM tasks").fetchone()
    customers = db.execute(
        "SELECT id, name FROM customers ORDER BY name COLLATE NOCASE, id"
    ).fetchall()
    return render_template(
        "tasks.html", tasks=tasks, customers=customers, show=show, views=VIEWS,
        counts={"open": total - done, "done": done, "all": total},
        error=error, form=request.form,
    ), 400 if error else 200


def go_back():
    """Return to the page that sent the form, but never to another site."""
    target = request.form.get("next", "")
    if target.startswith("/") and not target.startswith(("//", "/\\")):
        return redirect(target, code=303)
    show = current_view()
    return redirect(url_for("tasks.index", show=None if show == "open" else show), code=303)


@bp.route("/tasks", methods=["GET"])
def index():
    return render_index()


@bp.route("/tasks", methods=["POST"])
def create():
    db = get_db()
    try:
        task = validate_task(db, request.form)
    except ValueError as error:
        return render_index(str(error))
    with db:
        db.execute(
            "INSERT INTO tasks (title, due_date, customer_id) "
            "VALUES (:title, :due_date, :customer_id)",
            task,
        )
    flash("Task added.")
    return go_back()


@bp.route("/tasks/<int:task_id>/toggle", methods=["POST"])
def toggle(task_id):
    db = get_db()
    with db:
        updated = db.execute("UPDATE tasks SET done = 1 - done WHERE id = ?", (task_id,))
    if updated.rowcount == 0:
        abort(404)
    return go_back()


@bp.route("/tasks/<int:task_id>/delete", methods=["POST"])
def delete(task_id):
    db = get_db()
    with db:
        deleted = db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    if deleted.rowcount == 0:
        abort(404)
    flash("Task deleted.")
    return go_back()
