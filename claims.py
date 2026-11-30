import sqlite3

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    abort,
)

from auth import login_required
from database import get_db, CLAIM_STATUSES

claims_bp = Blueprint("claims", __name__)


@claims_bp.route("/claim/<int:item_id>", methods=["GET", "POST"])
@login_required
def claim_item(item_id):
    user_id = session["user_id"]
    db = get_db()
    try:
        item = db.execute(
            """
            SELECT i.*, u.name AS reporter_name
            FROM items i
            JOIN users u ON i.user_id = u.id
            WHERE i.id = ?
            """,
            (item_id,),
        ).fetchone()

        if item is None:
            abort(404)

        if item["user_id"] == user_id:
            flash("You cannot submit a claim for an item you reported yourself.", "error")
            return redirect(url_for("items.item_detail", item_id=item_id))

        if item["item_type"] != "Found" or item["status"] not in ("Found", "Claim Pending"):
            flash("This item is not eligible for ownership claims.", "error")
            return redirect(url_for("items.item_detail", item_id=item_id))

        existing_claim = db.execute(
            "SELECT id, status FROM claims WHERE item_id = ? AND user_id = ?",
            (item_id, user_id),
        ).fetchone()
        if existing_claim is not None:
            flash(
                f"You have already submitted a claim for this item (Status: {existing_claim['status']}).",
                "error",
            )
            return redirect(url_for("items.item_detail", item_id=item_id))

        if request.method == "POST":
            description = request.form.get("description", "").strip()
            identifying_details = request.form.get("identifying_details", "").strip()
            verification_info = request.form.get("verification_info", "").strip()

            errors = []
            if len(description) < 15:
                errors.append(
                    "Explanation of ownership must contain at least 15 characters."
                )
            elif len(description) > 2000:
                errors.append("Explanation of ownership must not exceed 2000 characters.")

            if len(identifying_details) < 3:
                errors.append("Please provide identifying details (at least 3 characters).")
            elif len(identifying_details) > 1000:
                errors.append("Identifying details must not exceed 1000 characters.")

            if len(verification_info) > 1000:
                errors.append("Additional verification information must not exceed 1000 characters.")

            if errors:
                for err in errors:
                    flash(err, "error")
                return render_template(
                    "claim_item.html",
                    item=item,
                    form_data={
                        "description": description,
                        "identifying_details": identifying_details,
                        "verification_info": verification_info,
                    },
                )

            try:
                db.execute(
                    """
                    INSERT INTO claims (
                        item_id, user_id, description, identifying_details,
                        verification_info, status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, 'Pending', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    """,
                    (
                        item_id,
                        user_id,
                        description,
                        identifying_details,
                        verification_info or None,
                    ),
                )

                if item["status"] == "Found":
                    db.execute(
                        """
                        UPDATE items
                        SET status = 'Claim Pending', updated_at = CURRENT_TIMESTAMP
                        WHERE id = ? AND status = 'Found'
                        """,
                        (item_id,),
                    )

                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                flash("You have already submitted a claim for this item.", "error")
                return redirect(url_for("items.item_detail", item_id=item_id))

            flash(
                "Claim submitted! An administrator will review your verification details.",
                "success",
            )
            return redirect(url_for("claims.my_claims"))

        return render_template("claim_item.html", item=item, form_data={})
    finally:
        db.close()


@claims_bp.route("/my-claims")
@login_required
def my_claims():
    user_id = session["user_id"]
    status = request.args.get("status", "").strip()

    query = """
        SELECT c.*, i.item_name, i.category, i.location, i.item_date,
               i.image AS item_image, i.status AS item_status,
               r.name AS reviewer_name
        FROM claims c
        JOIN items i ON c.item_id = i.id
        LEFT JOIN users r ON c.reviewed_by = r.id
        WHERE c.user_id = ?
    """
    params = [user_id]

    if status and status in CLAIM_STATUSES:
        query += " AND c.status = ?"
        params.append(status)

    query += " ORDER BY c.created_at DESC, c.id DESC"

    db = get_db()
    try:
        claims = db.execute(query, params).fetchall()
        return render_template(
            "my_claims.html",
            claims=claims,
            statuses=CLAIM_STATUSES,
            selected_status=status,
        )
    finally:
        db.close()
