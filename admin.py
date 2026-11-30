from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
)

from auth import admin_required
from database import get_db, ITEM_CATEGORIES, ITEM_TYPES, ITEM_STATUSES, CLAIM_STATUSES
from items import delete_uploaded_image

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    try:
        stats = db.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM users) AS total_users,
                (SELECT COUNT(*) FROM users WHERE role = 'student') AS total_students,
                (SELECT COUNT(*) FROM users WHERE role = 'admin') AS total_admins,
                (SELECT COUNT(*) FROM items) AS total_items,
                (SELECT COUNT(*) FROM items WHERE item_type = 'Lost') AS total_lost,
                (SELECT COUNT(*) FROM items WHERE item_type = 'Found') AS total_found,
                (SELECT COUNT(*) FROM items WHERE status = 'Recovered') AS total_recovered,
                (SELECT COUNT(*) FROM claims) AS total_claims,
                (SELECT COUNT(*) FROM claims WHERE status = 'Pending') AS pending_claims,
                (SELECT COUNT(*) FROM claims WHERE status = 'Approved') AS approved_claims,
                (SELECT COUNT(*) FROM claims WHERE status = 'Rejected') AS rejected_claims
            """
        ).fetchone()

        recent_pending_claims = db.execute(
            """
            SELECT c.id, c.item_id, c.description, c.created_at,
                   i.item_name, i.location, u.name AS claimant_name, u.email AS claimant_email
            FROM claims c
            JOIN items i ON c.item_id = i.id
            JOIN users u ON c.user_id = u.id
            WHERE c.status = 'Pending'
            ORDER BY c.created_at DESC, c.id DESC
            LIMIT 5
            """
        ).fetchall()

        recent_items = db.execute(
            """
            SELECT i.id, i.item_name, i.category, i.item_type, i.status, i.location, i.created_at,
                   u.name AS reporter_name
            FROM items i
            JOIN users u ON i.user_id = u.id
            ORDER BY i.created_at DESC, i.id DESC
            LIMIT 6
            """
        ).fetchall()

        return render_template(
            "admin.html",
            name=session.get("name"),
            stats=stats,
            recent_pending_claims=recent_pending_claims,
            recent_items=recent_items,
        )
    finally:
        db.close()


@admin_bp.route("/admin/claims")
@admin_required
def claims_list():
    status_filter = request.args.get("status", "").strip()

    query = """
        SELECT c.*,
               i.item_name, i.category, i.location, i.item_date, i.status AS item_status,
               i.image AS item_image,
               u.name AS claimant_name, u.email AS claimant_email,
               r.name AS reviewer_name
        FROM claims c
        JOIN items i ON c.item_id = i.id
        JOIN users u ON c.user_id = u.id
        LEFT JOIN users r ON c.reviewed_by = r.id
        WHERE 1 = 1
    """
    params = []

    if status_filter and status_filter in CLAIM_STATUSES:
        query += " AND c.status = ?"
        params.append(status_filter)

    query += " ORDER BY (c.status = 'Pending') DESC, c.created_at DESC, c.id DESC"

    db = get_db()
    try:
        claims = db.execute(query, params).fetchall()
        counts = db.execute(
            """
            SELECT
                COUNT(*) AS all_count,
                SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN status = 'Approved' THEN 1 ELSE 0 END) AS approved_count,
                SUM(CASE WHEN status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_count
            FROM claims
            """
        ).fetchone()
        return render_template(
            "admin_claims.html",
            claims=claims,
            statuses=CLAIM_STATUSES,
            selected_status=status_filter,
            counts=counts,
        )
    finally:
        db.close()


@admin_bp.route("/admin/claims/<int:claim_id>/approve", methods=["POST"])
@admin_required
def approve_claim(claim_id):
    remark = request.form.get("admin_remarks", "").strip()
    if len(remark) > 500:
        flash("Administrator remarks must not exceed 500 characters.", "error")
        return redirect(url_for("admin.claims_list"))

    db = get_db()
    try:
        claim = db.execute(
            """
            SELECT c.*, i.status AS item_status
            FROM claims c
            JOIN items i ON c.item_id = i.id
            WHERE c.id = ?
            """,
            (claim_id,),
        ).fetchone()

        if claim is None:
            flash("Claim not found.", "error")
            return redirect(url_for("admin.claims_list"))

        if claim["status"] != "Pending":
            flash("Only pending claims can be approved.", "error")
            return redirect(url_for("admin.claims_list"))

        # Prevent conflicting approvals on an item
        conflicting = db.execute(
            """
            SELECT id FROM claims
            WHERE item_id = ? AND status = 'Approved' AND id != ?
            """,
            (claim["item_id"], claim_id),
        ).fetchone()
        if conflicting or claim["item_status"] in ("Recovered", "Closed"):
            flash(
                "Cannot approve this claim because the item already has an approved claim or is resolved.",
                "error",
            )
            return redirect(url_for("admin.claims_list"))

        final_remark = remark or "Claim verified and approved."
        reviewer_id = session["user_id"]

        db.execute(
            """
            UPDATE claims
            SET status = 'Approved',
                admin_remarks = ?,
                reviewed_by = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (final_remark, reviewer_id, claim_id),
        )

        # Reject any competing pending claims on the same item
        db.execute(
            """
            UPDATE claims
            SET status = 'Rejected',
                admin_remarks = 'Another claim was approved for this item.',
                reviewed_by = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE item_id = ? AND id != ? AND status = 'Pending'
            """,
            (reviewer_id, claim["item_id"], claim_id),
        )

        # Mark item as Recovered
        db.execute(
            """
            UPDATE items
            SET status = 'Recovered', updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (claim["item_id"],),
        )

        db.commit()
        flash("Claim approved and item marked as Recovered.", "success")
        return redirect(url_for("admin.claims_list"))
    finally:
        db.close()


@admin_bp.route("/admin/claims/<int:claim_id>/reject", methods=["POST"])
@admin_required
def reject_claim(claim_id):
    remark = request.form.get("admin_remarks", "").strip()
    if len(remark) > 500:
        flash("Administrator remarks must not exceed 500 characters.", "error")
        return redirect(url_for("admin.claims_list"))

    db = get_db()
    try:
        claim = db.execute(
            "SELECT * FROM claims WHERE id = ?",
            (claim_id,),
        ).fetchone()

        if claim is None:
            flash("Claim not found.", "error")
            return redirect(url_for("admin.claims_list"))

        if claim["status"] != "Pending":
            flash("Only pending claims can be rejected.", "error")
            return redirect(url_for("admin.claims_list"))

        final_remark = remark or "Claim could not be verified."
        reviewer_id = session["user_id"]

        db.execute(
            """
            UPDATE claims
            SET status = 'Rejected',
                admin_remarks = ?,
                reviewed_by = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (final_remark, reviewer_id, claim_id),
        )

        # Keep item available as Found if no other pending claims exist
        still_pending = db.execute(
            "SELECT COUNT(*) AS n FROM claims WHERE item_id = ? AND status = 'Pending'",
            (claim["item_id"],),
        ).fetchone()["n"]

        if still_pending == 0:
            db.execute(
                """
                UPDATE items
                SET status = 'Found', updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status = 'Claim Pending'
                """,
                (claim["item_id"],),
            )

        db.commit()
        flash("Claim rejected.", "success")
        return redirect(url_for("admin.claims_list"))
    finally:
        db.close()


@admin_bp.route("/admin/items")
@admin_required
def items_list():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    item_type = request.args.get("item_type", "").strip()
    status = request.args.get("status", "").strip()

    query = """
        SELECT i.*, u.name AS reporter_name, u.email AS reporter_email,
               (SELECT COUNT(*) FROM claims c WHERE c.item_id = i.id) AS claim_count
        FROM items i
        JOIN users u ON i.user_id = u.id
        WHERE 1 = 1
    """
    params = []

    if q:
        like_q = f"%{q}%"
        query += (
            " AND (LOWER(i.item_name) LIKE LOWER(?) "
            "OR LOWER(i.description) LIKE LOWER(?) "
            "OR LOWER(i.location) LIKE LOWER(?))"
        )
        params.extend([like_q, like_q, like_q])

    if category and category in ITEM_CATEGORIES:
        query += " AND i.category = ?"
        params.append(category)

    if item_type and item_type in ITEM_TYPES:
        query += " AND i.item_type = ?"
        params.append(item_type)

    if status and status in ITEM_STATUSES:
        query += " AND i.status = ?"
        params.append(status)

    query += " ORDER BY i.created_at DESC, i.id DESC"

    db = get_db()
    try:
        items = db.execute(query, params).fetchall()
        return render_template(
            "admin_items.html",
            items=items,
            categories=ITEM_CATEGORIES,
            item_types=ITEM_TYPES,
            statuses=ITEM_STATUSES,
            filters={
                "q": q,
                "category": category,
                "item_type": item_type,
                "status": status,
            },
        )
    finally:
        db.close()


@admin_bp.route("/admin/items/<int:item_id>/status", methods=["POST"])
@admin_required
def update_item_status(item_id):
    new_status = request.form.get("status", "").strip()
    if new_status not in ITEM_STATUSES:
        flash("Invalid item status selected.", "error")
        return redirect(url_for("admin.items_list"))

    db = get_db()
    try:
        item = db.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
        if item is None:
            flash("Item not found.", "error")
            return redirect(url_for("admin.items_list"))

        db.execute(
            """
            UPDATE items
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (new_status, item_id),
        )
        db.commit()
        flash(f"Item #{item_id} status updated to {new_status}.", "success")
        return redirect(url_for("admin.items_list"))
    finally:
        db.close()


@admin_bp.route("/admin/items/<int:item_id>/delete", methods=["POST"])
@admin_required
def delete_item(item_id):
    db = get_db()
    try:
        item = db.execute(
            "SELECT id, image FROM items WHERE id = ?",
            (item_id,),
        ).fetchone()
        if item is None:
            flash("Item not found.", "error")
            return redirect(url_for("admin.items_list"))

        image_to_delete = item["image"]
        db.execute("DELETE FROM claims WHERE item_id = ?", (item_id,))
        db.execute("DELETE FROM items WHERE id = ?", (item_id,))
        db.commit()

        if image_to_delete:
            delete_uploaded_image(image_to_delete)

        flash("Item listing and any related claims have been deleted.", "success")
        return redirect(url_for("admin.items_list"))
    finally:
        db.close()


@admin_bp.route("/admin/users")
@admin_required
def users_list():
    q = request.args.get("q", "").strip()

    query = """
        SELECT u.id, u.name, u.email, u.role, u.student_id, u.department, u.created_at,
               (SELECT COUNT(*) FROM items WHERE items.user_id = u.id) AS report_count,
               (SELECT COUNT(*) FROM claims WHERE claims.user_id = u.id) AS claim_count
        FROM users u
        WHERE 1 = 1
    """
    params = []

    if q:
        like_q = f"%{q}%"
        query += " AND (LOWER(u.name) LIKE LOWER(?) OR LOWER(u.email) LIKE LOWER(?))"
        params.extend([like_q, like_q])

    query += " ORDER BY (u.role = 'admin') DESC, u.created_at DESC, u.id DESC"

    db = get_db()
    try:
        users = db.execute(query, params).fetchall()
        return render_template(
            "admin_users.html",
            users=users,
            q=q,
            current_admin_id=session["user_id"],
        )
    finally:
        db.close()


@admin_bp.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    if user_id == session["user_id"]:
        flash("You cannot delete your own administrator account.", "error")
        return redirect(url_for("admin.users_list"))

    db = get_db()
    try:
        user = db.execute(
            "SELECT id, name, role FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user is None:
            flash("User not found.", "error")
            return redirect(url_for("admin.users_list"))

        if user["role"] == "admin":
            flash("Administrator accounts cannot be deleted.", "error")
            return redirect(url_for("admin.users_list"))

        # Collect images for items owned by this student
        images = [
            row["image"]
            for row in db.execute(
                "SELECT image FROM items WHERE user_id = ? AND image IS NOT NULL",
                (user_id,),
            ).fetchall()
        ]

        # Find items where this user has a pending claim so we can update status if needed
        affected_items = [
            row["item_id"]
            for row in db.execute(
                "SELECT DISTINCT item_id FROM claims WHERE user_id = ? AND status = 'Pending'",
                (user_id,),
            ).fetchall()
        ]

        db.execute("DELETE FROM claims WHERE user_id = ?", (user_id,))
        db.execute(
            "DELETE FROM claims WHERE item_id IN (SELECT id FROM items WHERE user_id = ?)",
            (user_id,),
        )
        db.execute("DELETE FROM items WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))

        for item_id in affected_items:
            remaining = db.execute(
                "SELECT COUNT(*) AS n FROM claims WHERE item_id = ? AND status = 'Pending'",
                (item_id,),
            ).fetchone()["n"]
            if remaining == 0:
                db.execute(
                    """
                    UPDATE items
                    SET status = 'Found', updated_at = CURRENT_TIMESTAMP
                    WHERE id = ? AND status = 'Claim Pending'
                    """,
                    (item_id,),
                )

        db.commit()

        for img in images:
            delete_uploaded_image(img)

        flash(f"Student account '{user['name']}' has been deleted.", "success")
        return redirect(url_for("admin.users_list"))
    finally:
        db.close()
