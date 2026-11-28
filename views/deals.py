from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

import crm
import pipeline
from db import get_db
from validation import parse_whole_number

bp = Blueprint("deals", __name__)


def action_label(stage):
    if stage in ("won", "lost"):
        return f"Mark as {stage}"
    return f"Move to {crm.STAGE_LABELS[stage]}"


def load_deal(db, deal_id):
    if deal_id > pipeline.MAX_ID:
        abort(404)
    deal = db.execute(
        "SELECT d.*, c.name AS customer_name FROM deals d "
        "JOIN customers c ON c.id = d.customer_id WHERE d.id = ?",
        (deal_id,),
    ).fetchone()
    if deal is None:
        abort(404)
    return deal


def show_index(error=None, form=None):
    db = get_db()
    deals = db.execute(
        "SELECT d.*, c.name AS customer_name FROM deals d "
        "JOIN customers c ON c.id = d.customer_id ORDER BY d.updated_at DESC, d.id DESC"
    ).fetchall()
    columns = []
    for stage, label in crm.STAGES:
        cards = [deal for deal in deals if deal["stage"] == stage]
        following = pipeline.NEXT_STAGE.get(stage)
        columns.append({
            "stage": stage,
            "label": label,
            "deals": cards,
            "total": sum(deal["amount"] for deal in cards),
            "next_stage": following,
            "next_label": action_label(following) if following else None,
        })
    customers = db.execute("SELECT id, name, company FROM customers ORDER BY name, id").fetchall()
    if form is None:
        form = {"customer_id": request.args.get("customer_id", "")}
    return render_template(
        "deals.html",
        view="list" if request.args.get("view") == "list" else "board",
        deals=deals,
        columns=columns,
        customers=customers,
        error=error,
        form=form,
    ), 400 if error else 200


def show_deal(deal_id, error=None, form=None):
    db = get_db()
    deal = load_deal(db, deal_id)
    items = db.execute(
        "SELECT i.id, i.quantity, p.sku, p.name, p.stock FROM deal_items i "
        "JOIN parts p ON p.id = i.part_id WHERE i.deal_id = ? ORDER BY p.sku",
        (deal_id,),
    ).fetchall()
    movements = db.execute(
        "SELECT m.created_at, m.quantity, p.sku, p.name FROM movements m "
        "JOIN parts p ON p.id = m.part_id WHERE m.deal_id = ? ORDER BY m.id",
        (deal_id,),
    ).fetchall()
    if deal["stage"] == "won":
        targets = []
    elif deal["stage"] == "lost":
        targets = list(crm.OPEN_STAGES)
    else:
        targets = [stage for stage, label in crm.STAGES if stage != deal["stage"]]
    return render_template(
        "deal.html",
        deal=deal,
        items=items,
        movements=movements,
        is_open=deal["stage"] in crm.OPEN_STAGES,
        targets=[(stage, action_label(stage)) for stage in targets],
        customers=db.execute("SELECT id, name, company FROM customers ORDER BY name, id").fetchall(),
        parts=db.execute("SELECT id, sku, name, stock FROM parts ORDER BY sku").fetchall(),
        error=error,
        form=form or {},
    ), 400 if error else 200


@bp.route("/deals", methods=["GET"])
def index():
    return show_index()


@bp.route("/deals", methods=["POST"])
def create():
    db = get_db()
    try:
        with db:
            deal_id = pipeline.add_deal(db, pipeline.validate_deal(db, request.form))
    except ValueError as error:
        return show_index(str(error), request.form)
    flash("Deal created.")
    return redirect(url_for("deals.detail", deal_id=deal_id), code=303)


@bp.route("/deals/<int:deal_id>", methods=["GET"])
def detail(deal_id):
    return show_deal(deal_id)


@bp.route("/deals/<int:deal_id>", methods=["POST"])
def update(deal_id):
    db = get_db()
    load_deal(db, deal_id)
    try:
        with db:
            pipeline.update_deal(db, deal_id, pipeline.validate_deal(db, request.form))
    except ValueError as error:
        return show_deal(deal_id, str(error), request.form)
    flash("Deal saved.")
    return redirect(url_for("deals.detail", deal_id=deal_id), code=303)


@bp.route("/deals/<int:deal_id>/stage", methods=["POST"])
def set_stage(deal_id):
    db = get_db()
    deal = load_deal(db, deal_id)
    stage = request.form.get("stage")
    try:
        with db:
            pipeline.move_to_stage(db, deal, stage)
    except ValueError as error:
        return show_deal(deal_id, str(error))
    if stage == "won":
        flash("Deal won. Its parts were issued from stock.")
    else:
        flash(f"Deal moved to {crm.STAGE_LABELS[stage]}.")
    target = request.form.get("next", "")
    # Only a path on this site: "//host" and "/\host" would lead to another one.
    if not target.startswith("/") or target[1:2] in ("/", "\\"):
        target = url_for("deals.detail", deal_id=deal_id)
    return redirect(target, code=303)


@bp.route("/deals/<int:deal_id>/items", methods=["POST"])
def add_item(deal_id):
    db = get_db()
    load_deal(db, deal_id)
    try:
        with db:
            pipeline.set_item(
                db,
                deal_id,
                parse_whole_number(request.form.get("part_id")),
                parse_whole_number(request.form.get("quantity")),
            )
    except ValueError as error:
        return show_deal(deal_id, str(error), request.form)
    flash("Part saved on the deal.")
    return redirect(url_for("deals.detail", deal_id=deal_id), code=303)


@bp.route("/deals/<int:deal_id>/items/<int:item_id>/delete", methods=["POST"])
def delete_item(deal_id, item_id):
    db = get_db()
    load_deal(db, deal_id)
    if item_id > pipeline.MAX_ID or not db.execute(
        "SELECT 1 FROM deal_items WHERE id = ? AND deal_id = ?", (item_id, deal_id)
    ).fetchone():
        abort(404)
    try:
        with db:
            pipeline.remove_item(db, deal_id, item_id)
    except ValueError as error:
        return show_deal(deal_id, str(error))
    flash("Part removed from the deal.")
    return redirect(url_for("deals.detail", deal_id=deal_id), code=303)
