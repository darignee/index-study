from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from ..services import trash_count, trash_items
from ..trash import TRASH_KINDS, purge_all, purge_item, restore_item

trash_bp = Blueprint("trash", __name__, url_prefix="/recently-deleted")


def _index():
    return render_template(
        "sections/recently_deleted.html",
        items=trash_items(current_user.id),
        now=None,
    )


@trash_bp.route("/")
@login_required
def index():
    return _index()


@trash_bp.route("/<kind>/<int:item_id>/restore", methods=["POST"])
@login_required
def restore(kind, item_id):
    if kind not in TRASH_KINDS:
        abort(404)
    ok, message = restore_item(current_user.id, kind, item_id)
    flash(message, "success" if ok else "warning")
    return redirect(url_for("trash.index"))


@trash_bp.route("/<kind>/<int:item_id>/purge", methods=["POST"])
@login_required
def purge(kind, item_id):
    if kind not in TRASH_KINDS:
        abort(404)
    ok, message = purge_item(current_user.id, kind, item_id)
    flash(message, "info" if ok else "warning")
    return redirect(url_for("trash.index"))


@trash_bp.route("/clear", methods=["POST"])
@login_required
def clear():
    count = purge_all(current_user.id)
    flash(f"{count} item(s) permanently removed.", "info")
    return redirect(url_for("trash.index"))
