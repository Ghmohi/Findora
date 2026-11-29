"""
MODULE E: Admin panel (Member 4)
Dashboard stats, claim approval/rejection, item status updates, delete listing, users list.
"""
import os
from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, current_app)

from database import query_db, execute_db
from auth import admin_required

admin_bp = Blueprint("admin", __name__)

ITEM_STATUSES = ["Lost", "Found", "Claim Pending", "Recovered", "Closed"]


def _back(tab):
    """Redirect back to the admin dashboard on the given tab."""
    return redirect(url_for("admin.admin_dashboard", tab=tab))


def _count(sql, args=()):
    row = query_db(sql, args, one=True)
    return row["n"] if row else 0


# ---------------------------------------------------------------- dashboard
@admin_bp.route("/admin")
@admin_required
def admin_dashboard():
    tab = request.args.get("tab", "overview")
    if tab not in ("overview", "claims", "items", "users"):
        tab = "overview"

    stats = {
        "users": _count("SELECT COUNT(*) AS n FROM users"),
        "items": _count("SELECT COUNT(*) AS n FROM items"),
        "lost": _count("SELECT COUNT(*) AS n FROM items WHERE status = 'Lost'"),
        "found": _count("SELECT COUNT(*) AS n FROM items WHERE status = 'Found'"),
        "pending_claims": _count("SELECT COUNT(*) AS n FROM claims WHERE claim_status = 'Pending'"),
        "recovered": _count("SELECT COUNT(*) AS n FROM items WHERE status = 'Recovered'"),
    }

    # Pending claims first, then newest
    claims = query_db(
        """SELECT c.claim_id, c.item_id, c.claim_description, c.claim_status,
                  c.admin_remark, c.created_at,
                  i.item_name, i.status AS item_status,
                  u.name AS claimant_name
           FROM claims c
           JOIN items i ON c.item_id = i.item_id
           JOIN users u ON c.claimant_id = u.user_id
           ORDER BY (c.claim_status = 'Pending') DESC, c.created_at DESC"""
    )

    items = query_db(
        """SELECT i.item_id, i.item_name, i.category, i.item_type, i.status,
                  i.location, i.created_at, u.name AS reporter
           FROM items i
           JOIN users u ON i.user_id = u.user_id
           ORDER BY i.created_at DESC"""
    )

    users = query_db(
        """SELECT u.user_id, u.name, u.email, u.role,
                  (SELECT COUNT(*) FROM items WHERE items.user_id = u.user_id) AS report_count
           FROM users u
           ORDER BY u.role, u.name"""
    )

    return render_template("admin.html", tab=tab, stats=stats, claims=claims,
                           items=items, users=users, statuses=ITEM_STATUSES)


# ------------------------------------------------------------ claim actions
@admin_bp.route("/admin/claim/<int:claim_id>/approve", methods=["POST"])
@admin_required
def approve_claim(claim_id):
    claim = query_db("SELECT * FROM claims WHERE claim_id = ?", (claim_id,), one=True)
    if claim is None:
        flash("Claim not found.", "error")
        return _back("claims")
    if claim["claim_status"] != "Pending":
        flash("Only pending claims can be approved.", "error")
        return _back("claims")

    remark = request.form.get("admin_remark", "").strip()

    # 1. Approve this claim
    execute_db(
        "UPDATE claims SET claim_status = 'Approved', admin_remark = ? WHERE claim_id = ?",
        (remark or "Claim verified and approved.", claim_id),
    )
    # 2. Reject any other pending claims on the same item
    execute_db(
        """UPDATE claims
           SET claim_status = 'Rejected',
               admin_remark = 'Another claim was approved for this item.'
           WHERE item_id = ? AND claim_id != ? AND claim_status = 'Pending'""",
        (claim["item_id"], claim_id),
    )
    # 3. Item is now Recovered
    execute_db("UPDATE items SET status = 'Recovered' WHERE item_id = ?", (claim["item_id"],))

    flash("Claim approved. Item marked as Recovered.", "success")
    return _back("claims")


@admin_bp.route("/admin/claim/<int:claim_id>/reject", methods=["POST"])
@admin_required
def reject_claim(claim_id):
    claim = query_db("SELECT * FROM claims WHERE claim_id = ?", (claim_id,), one=True)
    if claim is None:
        flash("Claim not found.", "error")
        return _back("claims")
    if claim["claim_status"] != "Pending":
        flash("Only pending claims can be rejected.", "error")
        return _back("claims")

    remark = request.form.get("admin_remark", "").strip()

    execute_db(
        "UPDATE claims SET claim_status = 'Rejected', admin_remark = ? WHERE claim_id = ?",
        (remark or "Claim could not be verified.", claim_id),
    )

    # Put the item back to Found only if no other claim is still waiting
    still_pending = _count(
        "SELECT COUNT(*) AS n FROM claims WHERE item_id = ? AND claim_status = 'Pending'",
        (claim["item_id"],),
    )
    if still_pending == 0:
        execute_db(
            "UPDATE items SET status = 'Found' WHERE item_id = ? AND status = 'Claim Pending'",
            (claim["item_id"],),
        )

    flash("Claim rejected.", "success")
    return _back("claims")


# ------------------------------------------------------------- item actions
@admin_bp.route("/admin/item/<int:item_id>/status", methods=["POST"])
@admin_required
def update_item_status(item_id):
    new_status = request.form.get("status", "")
    if new_status not in ITEM_STATUSES:
        flash("Invalid status.", "error")
        return _back("items")

    item = query_db("SELECT item_id FROM items WHERE item_id = ?", (item_id,), one=True)
    if item is None:
        flash("Item not found.", "error")
        return _back("items")

    execute_db("UPDATE items SET status = ? WHERE item_id = ?", (new_status, item_id))
    flash(f"Item status updated to {new_status}.", "success")
    return _back("items")


@admin_bp.route("/admin/item/<int:item_id>/delete", methods=["POST"])
@admin_required
def delete_item(item_id):
    item = query_db("SELECT * FROM items WHERE item_id = ?", (item_id,), one=True)
    if item is None:
        flash("Item not found.", "error")
        return _back("items")

    # Remove image file from disk, if any
    if item["image_filename"]:
        folder = os.path.join(current_app.root_path, "static", "uploads")
        path = os.path.join(folder, item["image_filename"])
        if os.path.exists(path):
            os.remove(path)

    # Claims first (foreign key), then the item
    execute_db("DELETE FROM claims WHERE item_id = ?", (item_id,))
    execute_db("DELETE FROM items WHERE item_id = ?", (item_id,))

    flash("Listing deleted.", "success")
    return _back("items")
