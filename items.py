import os
import uuid
from datetime import datetime, date
from pathlib import Path

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    abort,
    current_app,
)
from werkzeug.utils import secure_filename

from auth import login_required
from database import get_db, ITEM_CATEGORIES, ITEM_TYPES, ITEM_STATUSES

items_bp = Blueprint("items", __name__)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}


def _is_valid_image_magic(header, ext):
    """Verify image file signature bytes match an allowed image format."""
    if ext == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {"jpg", "jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if ext == "gif":
        return header.startswith(b"GIF87a") or header.startswith(b"GIF89a")
    if ext == "webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def validate_and_save_image(file_storage):
    """
    Validate an uploaded image file (extension, size <= 5MB, magic bytes)
    and save it with a secure UUID filename inside static/uploads.
    Returns (saved_filename, error_message).
    """
    if not file_storage or not file_storage.filename or not file_storage.filename.strip():
        return None, None

    original_name = secure_filename(file_storage.filename)
    if "." not in original_name:
        return None, "Invalid image file. Allowed formats: PNG, JPG, JPEG, GIF, WEBP."

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return None, "Unsupported file type. Only PNG, JPG, JPEG, GIF, and WEBP images are allowed."

    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)

    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024)
    if size == 0:
        return None, "Uploaded image file is empty."
    if size > max_bytes:
        return None, "Image size must not exceed 5 MB."

    header = stream.read(16)
    stream.seek(0)
    if not _is_valid_image_magic(header, ext):
        return None, "Invalid or corrupted image file contents."

    unique_filename = f"{uuid.uuid4().hex}.{ext}"
    upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
    upload_folder.mkdir(parents=True, exist_ok=True)
    target_path = upload_folder / unique_filename
    file_storage.save(str(target_path))
    return unique_filename, None


def delete_uploaded_image(filename):
    """Safely remove an uploaded image from static/uploads if it exists."""
    if not filename:
        return
    safe_name = os.path.basename(filename)
    if not safe_name:
        return
    upload_folder = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    target_path = (upload_folder / safe_name).resolve()
    if target_path.parent == upload_folder and target_path.is_file():
        target_path.unlink()


def _validate_item_form(form):
    """Validate item reporting/editing form fields and return (data_dict, errors_list)."""
    item_name = form.get("item_name", "").strip()
    category = form.get("category", "").strip()
    description = form.get("description", "").strip()
    location = form.get("location", "").strip()
    item_date = form.get("item_date", "").strip()
    item_type = form.get("item_type", "").strip().title()

    errors = []

    if not item_name or len(item_name) < 2 or len(item_name) > 120:
        errors.append("Item name must be between 2 and 120 characters.")

    if category not in ITEM_CATEGORIES:
        errors.append("Please select a valid category.")

    if not description or len(description) < 10 or len(description) > 2000:
        errors.append("Description must be between 10 and 2000 characters.")

    if not location or len(location) < 2 or len(location) > 120:
        errors.append("Location must be between 2 and 120 characters.")

    if item_type not in ITEM_TYPES:
        errors.append("Item type must be either Lost or Found.")

    if not item_date:
        errors.append("Date lost/found is required.")
    else:
        try:
            parsed_date = datetime.strptime(item_date, "%Y-%m-%d").date()
            if parsed_date > date.today():
                errors.append("Date lost/found cannot be in the future.")
        except ValueError:
            errors.append("Enter a valid date in YYYY-MM-DD format.")

    data = {
        "item_name": item_name,
        "category": category,
        "description": description,
        "location": location,
        "item_date": item_date,
        "item_type": item_type,
    }
    return data, errors


@items_bp.route("/dashboard")
@login_required
def dashboard():
    user_id = session["user_id"]
    db = get_db()
    try:
        counts = db.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM items WHERE user_id = ? AND item_type = 'Lost') AS total_lost,
                (SELECT COUNT(*) FROM items WHERE user_id = ? AND item_type = 'Found') AS total_found,
                (SELECT COUNT(*) FROM items WHERE user_id = ? AND status IN ('Lost', 'Found', 'Claim Pending')) AS active_listings,
                (SELECT COUNT(*) FROM claims WHERE user_id = ?) AS total_claims
            """,
            (user_id, user_id, user_id, user_id),
        ).fetchone()

        my_recent_reports = db.execute(
            """
            SELECT id, item_name, category, location, item_date, item_type, image, status, created_at
            FROM items
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 6
            """,
            (user_id,),
        ).fetchall()

        campus_recent_items = db.execute(
            """
            SELECT i.id, i.item_name, i.category, i.location, i.item_date, i.item_type,
                   i.image, i.status, i.created_at, u.name AS reporter_name
            FROM items i
            JOIN users u ON i.user_id = u.id
            ORDER BY i.created_at DESC, i.id DESC
            LIMIT 6
            """,
        ).fetchall()

        recent_claims = db.execute(
            """
            SELECT c.id, c.item_id, c.status, c.admin_remarks, c.created_at,
                   i.item_name, i.status AS item_status, i.location
            FROM claims c
            JOIN items i ON c.item_id = i.id
            WHERE c.user_id = ?
            ORDER BY c.created_at DESC, c.id DESC
            LIMIT 5
            """,
            (user_id,),
        ).fetchall()

        return render_template(
            "dashboard.html",
            name=session.get("name"),
            counts=counts,
            my_recent_reports=my_recent_reports,
            campus_recent_items=campus_recent_items,
            recent_claims=recent_claims,
        )
    finally:
        db.close()


@items_bp.route("/items")
@login_required
def browse_items():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    item_type = request.args.get("item_type", "").strip()
    location = request.args.get("location", "").strip()
    status = request.args.get("status", "").strip()
    sort = request.args.get("sort", "newest").strip().lower()

    if sort not in ("newest", "oldest"):
        sort = "newest"

    query = """
        SELECT i.id, i.user_id, i.item_name, i.category, i.description, i.location,
               i.item_date, i.item_type, i.image, i.status, i.created_at,
               u.name AS reporter_name
        FROM items i
        JOIN users u ON i.user_id = u.id
        WHERE 1 = 1
    """
    params = []

    if q:
        like_q = f"%{q}%"
        query += " AND (LOWER(i.item_name) LIKE LOWER(?) OR LOWER(i.description) LIKE LOWER(?))"
        params.extend([like_q, like_q])

    if category and category in ITEM_CATEGORIES:
        query += " AND i.category = ?"
        params.append(category)

    if item_type and item_type in ITEM_TYPES:
        query += " AND i.item_type = ?"
        params.append(item_type)

    if location:
        query += " AND LOWER(i.location) LIKE LOWER(?)"
        params.append(f"%{location}%")

    if status and status in ITEM_STATUSES:
        query += " AND i.status = ?"
        params.append(status)

    if sort == "oldest":
        query += " ORDER BY i.created_at ASC, i.id ASC"
    else:
        query += " ORDER BY i.created_at DESC, i.id DESC"

    db = get_db()
    try:
        items = db.execute(query, params).fetchall()
        locations = [
            row["location"]
            for row in db.execute(
                "SELECT DISTINCT location FROM items ORDER BY location ASC"
            ).fetchall()
        ]
        return render_template(
            "items.html",
            items=items,
            categories=ITEM_CATEGORIES,
            item_types=ITEM_TYPES,
            statuses=ITEM_STATUSES,
            locations=locations,
            filters={
                "q": q,
                "category": category,
                "item_type": item_type,
                "location": location,
                "status": status,
                "sort": sort,
            },
        )
    finally:
        db.close()


@items_bp.route("/report", methods=["GET", "POST"])
@login_required
def report_item():
    preselected_type = request.args.get("type", "").strip().title()
    if preselected_type not in ITEM_TYPES:
        preselected_type = "Lost"

    if request.method == "POST":
        data, errors = _validate_item_form(request.form)
        image_file = request.files.get("image")

        saved_image = None
        if not errors and image_file and image_file.filename:
            saved_image, img_err = validate_and_save_image(image_file)
            if img_err:
                errors.append(img_err)

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "report_item.html",
                mode="create",
                categories=ITEM_CATEGORIES,
                item_types=ITEM_TYPES,
                form_data=data,
                today=date.today().isoformat(),
            )

        initial_status = data["item_type"]  # 'Lost' or 'Found'
        db = get_db()
        try:
            cursor = db.execute(
                """
                INSERT INTO items (
                    user_id, item_name, category, description, location,
                    item_date, item_type, image, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """,
                (
                    session["user_id"],
                    data["item_name"],
                    data["category"],
                    data["description"],
                    data["location"],
                    data["item_date"],
                    data["item_type"],
                    saved_image,
                    initial_status,
                ),
            )
            db.commit()
            new_id = cursor.lastrowid
            flash(f"{data['item_type']} item reported successfully!", "success")
            return redirect(url_for("items.item_detail", item_id=new_id))
        except Exception:
            if saved_image:
                delete_uploaded_image(saved_image)
            raise
        finally:
            db.close()

    return render_template(
        "report_item.html",
        mode="create",
        categories=ITEM_CATEGORIES,
        item_types=ITEM_TYPES,
        form_data={"item_type": preselected_type, "item_date": date.today().isoformat()},
        today=date.today().isoformat(),
    )


@items_bp.route("/item/<int:item_id>")
@login_required
def item_detail(item_id):
    db = get_db()
    try:
        item = db.execute(
            """
            SELECT i.*, u.name AS reporter_name, u.email AS reporter_email
            FROM items i
            JOIN users u ON i.user_id = u.id
            WHERE i.id = ?
            """,
            (item_id,),
        ).fetchone()

        if item is None:
            abort(404)

        user_id = session["user_id"]
        is_owner = item["user_id"] == user_id
        is_admin = session.get("role") == "admin"

        existing_claim = db.execute(
            """
            SELECT id, status, description, identifying_details, verification_info,
                   admin_remarks, created_at, updated_at
            FROM claims
            WHERE item_id = ? AND user_id = ?
            """,
            (item_id, user_id),
        ).fetchone()

        claim_count = db.execute(
            "SELECT COUNT(*) AS n FROM claims WHERE item_id = ?",
            (item_id,),
        ).fetchone()["n"]

        can_edit_or_delete = (
            is_owner and item["status"] in ("Lost", "Found") and claim_count == 0
        )
        can_claim = (
            not is_owner
            and item["item_type"] == "Found"
            and item["status"] in ("Found", "Claim Pending")
            and existing_claim is None
        )

        return render_template(
            "item_detail.html",
            item=item,
            is_owner=is_owner,
            is_admin=is_admin,
            existing_claim=existing_claim,
            claim_count=claim_count,
            can_edit_or_delete=can_edit_or_delete,
            can_claim=can_claim,
        )
    finally:
        db.close()


@items_bp.route("/item/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(item_id):
    db = get_db()
    try:
        item = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if item is None:
            abort(404)

        if item["user_id"] != session["user_id"]:
            abort(403)

        claim_count = db.execute(
            "SELECT COUNT(*) AS n FROM claims WHERE item_id = ?",
            (item_id,),
        ).fetchone()["n"]

        if item["status"] not in ("Lost", "Found") or claim_count > 0:
            flash(
                "This report cannot be edited because it already has claims or is no longer active.",
                "error",
            )
            return redirect(url_for("items.item_detail", item_id=item_id))

        if request.method == "POST":
            data, errors = _validate_item_form(request.form)
            remove_image = request.form.get("remove_image") == "1"
            image_file = request.files.get("image")

            new_image = item["image"]
            uploaded_new = None

            if not errors and image_file and image_file.filename:
                uploaded_new, img_err = validate_and_save_image(image_file)
                if img_err:
                    errors.append(img_err)
                else:
                    new_image = uploaded_new
            elif not errors and remove_image:
                new_image = None

            if errors:
                for err in errors:
                    flash(err, "error")
                return render_template(
                    "report_item.html",
                    mode="edit",
                    item=item,
                    categories=ITEM_CATEGORIES,
                    item_types=ITEM_TYPES,
                    form_data=data,
                    today=date.today().isoformat(),
                )

            new_status = data["item_type"]
            db.execute(
                """
                UPDATE items
                SET item_name = ?, category = ?, description = ?, location = ?,
                    item_date = ?, item_type = ?, image = ?, status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
                """,
                (
                    data["item_name"],
                    data["category"],
                    data["description"],
                    data["location"],
                    data["item_date"],
                    data["item_type"],
                    new_image,
                    new_status,
                    item_id,
                    session["user_id"],
                ),
            )
            db.commit()

            # Remove superseded image after DB update succeeds
            if (uploaded_new or remove_image) and item["image"] and item["image"] != new_image:
                delete_uploaded_image(item["image"])

            flash("Item report updated successfully.", "success")
            return redirect(url_for("items.item_detail", item_id=item_id))

        return render_template(
            "report_item.html",
            mode="edit",
            item=item,
            categories=ITEM_CATEGORIES,
            item_types=ITEM_TYPES,
            form_data=dict(item),
            today=date.today().isoformat(),
        )
    finally:
        db.close()


@items_bp.route("/item/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_item(item_id):
    db = get_db()
    try:
        item = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if item is None:
            abort(404)

        if item["user_id"] != session["user_id"]:
            abort(403)

        claim_count = db.execute(
            "SELECT COUNT(*) AS n FROM claims WHERE item_id = ?",
            (item_id,),
        ).fetchone()["n"]

        if item["status"] not in ("Lost", "Found") or claim_count > 0:
            flash(
                "This report cannot be deleted because it has associated claims or is resolved.",
                "error",
            )
            return redirect(url_for("items.item_detail", item_id=item_id))

        image_to_delete = item["image"]
        db.execute(
            "DELETE FROM items WHERE id = ? AND user_id = ?",
            (item_id, session["user_id"]),
        )
        db.commit()

        if image_to_delete:
            delete_uploaded_image(image_to_delete)

        flash("Your item report has been deleted.", "success")
        return redirect(url_for("items.my_reports"))
    finally:
        db.close()


@items_bp.route("/my-reports")
@login_required
def my_reports():
    user_id = session["user_id"]
    item_type = request.args.get("item_type", "").strip()
    status = request.args.get("status", "").strip()

    query = """
        SELECT i.*,
               (SELECT COUNT(*) FROM claims c WHERE c.item_id = i.id) AS claim_count
        FROM items i
        WHERE i.user_id = ?
    """
    params = [user_id]

    if item_type and item_type in ITEM_TYPES:
        query += " AND i.item_type = ?"
        params.append(item_type)

    if status and status in ITEM_STATUSES:
        query += " AND i.status = ?"
        params.append(status)

    query += " ORDER BY i.created_at DESC, i.id DESC"

    db = get_db()
    try:
        reports = db.execute(query, params).fetchall()
        return render_template(
            "my_reports.html",
            reports=reports,
            item_types=ITEM_TYPES,
            statuses=ITEM_STATUSES,
            filters={"item_type": item_type, "status": status},
        )
    finally:
        db.close()
