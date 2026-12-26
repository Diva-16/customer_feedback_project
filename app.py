import os
from datetime import datetime
from functools import wraps
from flask import Flask, jsonify, render_template, request, session, redirect, url_for
from dotenv import load_dotenv
from db import get_connection, DatabaseConnectionError
from werkzeug.security import generate_password_hash, check_password_hash
import re

load_dotenv()

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False
app.secret_key = os.getenv("FLASK_SECRET_KEY") or os.urandom(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False


def rows_to_dict(cursor):
    columns = [col[0] for col in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def product_image_fallback(product_name):
    """Return a product-specific local fallback if its photo URL is empty."""
    images = {
        "laptop pro": "laptop-pro.svg",
        "smartphone x": "smartphone-x.svg",
        "wireless headphones": "wireless-headphones.svg",
        "smart watch": "smart-watch.svg",
        "office chair": "office-chair.svg",
        "bluetooth speaker": "bluetooth-speaker.svg",
    }
    filename = images.get(str(product_name or "").strip().lower(), "product-placeholder.svg")
    return url_for("static", filename=f"images/{filename}")


def json_error(message, status=500, detail=None):
    payload = {"success": False, "message": message}
    if detail and os.getenv("FLASK_DEBUG", "false").lower() == "true":
        payload["detail"] = detail
    return jsonify(payload), status


def admin_required(view):
    """Protect admin pages and APIs using the administrator session."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            return json_error("Administrator sign-in is required.", 401)
        return view(*args, **kwargs)
    return wrapped


@app.route("/")
def index():
    if session.get("customer_id"):
        return redirect(url_for("products_page"))
    return render_template("login.html")


@app.route("/products")
def products_page():
    if not session.get("customer_id"):
        return redirect(url_for("index"))
    return render_template(
        "products.html",
        customer_name=session.get("customer_name", "Customer")
    )


@app.route("/product/<int:product_id>")
def product_page(product_id):
    if not session.get("customer_id"):
        return redirect(url_for("index"))
    return render_template(
        "product_detail.html",
        product_id=product_id,
        customer_name=session.get("customer_name", "Customer")
    )


@app.route("/api/auth/register", methods=["POST"])
def register_customer():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    phone = str(data.get("phone", "")).strip()
    password = str(data.get("password", ""))

    if not name or not email or not password:
        return json_error("Name, email and password are required.", 400)
    if len(name) > 100 or len(email) > 100 or len(phone) > 15:
        return json_error("Please check the length of your details.", 400)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return json_error("Enter a valid email address.", 400)
    if len(password) < 8:
        return json_error("Password must contain at least 8 characters.", 400)

    password_hash = generate_password_hash(password)

    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT customer_id, password_hash FROM CUSTOMER WHERE email = ?",
                email
            )
            existing = cur.fetchone()

            if existing:
                if existing[1]:
                    return json_error(
                        "An account already exists for this email. Please sign in.",
                        409
                    )
                # Existing project customers can activate their old customer
                # record by creating a password; their feedback stays linked.
                cur.execute(
                    """
                    UPDATE CUSTOMER
                    SET name = ?, phone = ?, password_hash = ?
                    WHERE customer_id = ?
                    """,
                    name, phone or None, password_hash, existing[0]
                )
                customer_id = existing[0]
            else:
                cur.execute(
                    """
                    INSERT INTO CUSTOMER (name, email, phone, password_hash)
                    VALUES (?, ?, ?, ?)
                    """,
                    name, email, phone or None, password_hash
                )
                cur.execute(
                    """
                    SELECT TOP 1 customer_id
                    FROM CUSTOMER
                    WHERE email = ?
                    ORDER BY customer_id DESC
                    """,
                    email
                )
                row = cur.fetchone()
                if row is None:
                    raise RuntimeError("Account was created but its customer ID could not be found.")
                customer_id = row[0]

            conn.commit()

        session.clear()
        session["customer_id"] = int(customer_id)
        session["customer_name"] = name
        session["customer_email"] = email
        return jsonify({
            "success": True,
            "message": "Account created successfully.",
            "customer": {"id": int(customer_id), "name": name, "email": email}
        }), 201
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return json_error("Could not create your account.", detail=str(exc))


@app.route("/api/auth/login", methods=["POST"])
def login_customer():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return json_error("Enter your email and password.", 400)

    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT customer_id, name, email, password_hash
                FROM CUSTOMER
                WHERE email = ?
                """,
                email
            )
            customer = cur.fetchone()

        if customer is None:
            return json_error("No account was found for this email. Create an account first.", 401)
        if not customer[3]:
            return json_error(
                "This existing customer record has no password yet. Use Create account to activate it.",
                401
            )
        if not check_password_hash(customer[3], password):
            return json_error("Incorrect email or password.", 401)

        session.clear()
        session["customer_id"] = int(customer[0])
        session["customer_name"] = customer[1]
        session["customer_email"] = customer[2]
        return jsonify({
            "success": True,
            "message": "Signed in successfully.",
            "customer": {
                "id": int(customer[0]),
                "name": customer[1],
                "email": customer[2]
            }
        })
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return json_error("Could not sign in.", detail=str(exc))


@app.route("/api/auth/me")
def current_customer():
    if not session.get("customer_id"):
        return json_error("Please sign in first.", 401)
    return jsonify({
        "success": True,
        "customer": {
            "id": session["customer_id"],
            "name": session.get("customer_name"),
            "email": session.get("customer_email")
        }
    })


@app.route("/api/auth/logout", methods=["POST"])
def logout_customer():
    session.clear()
    return jsonify({"success": True, "message": "Signed out successfully."})




@app.route("/admin")
def admin_dashboard_page():
    if not session.get("admin_id"):
        return redirect(url_for("index"))
    return render_template("admin.html", admin_name=session.get("admin_name", "Administrator"))


@app.route("/api/admin/auth/login", methods=["POST"])
def login_admin():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return json_error("Enter your administrator email and password.", 400)

    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT admin_id, name, role, admin_email, password_hash
                FROM ADMIN
                WHERE LOWER(admin_email) = ?
                """,
                email
            )
            admin = cur.fetchone()

        if admin is None or not admin[4]:
            return json_error("Administrator account not found. Ask the project owner to configure this admin account.", 401)
        if not check_password_hash(admin[4], password):
            return json_error("Incorrect administrator email or password.", 401)

        session.clear()
        session["admin_id"] = int(admin[0])
        session["admin_name"] = admin[1]
        session["admin_role"] = admin[2]
        session["admin_email"] = admin[3]
        return jsonify({
            "success": True,
            "message": "Administrator signed in successfully.",
            "admin": {"id": int(admin[0]), "name": admin[1], "role": admin[2]}
        })
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return json_error("Could not sign in as administrator.", detail=str(exc))


@app.route("/api/admin/auth/logout", methods=["POST"])
def logout_admin():
    session.clear()
    return jsonify({"success": True, "message": "Administrator signed out."})


@app.route("/api/health")
def health():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT DB_NAME() AS database_name, @@SERVERNAME AS server_name")
            row = cur.fetchone()
            return jsonify({
                "success": True,
                "status": "connected",
                "database": row.database_name,
                "server": row.server_name,
                "message": "Connected to SQL Server successfully."
            })
    except DatabaseConnectionError as exc:
        return json_error(str(exc), 503)
    except Exception as exc:
        return json_error("Database health check failed.", 503, str(exc))


@app.route("/api/dashboard")
@admin_required
def dashboard():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM CUSTOMER")
            customers = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM PRODUCT")
            products = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM FEEDBACK")
            feedback = cur.fetchone()[0]
            cur.execute("SELECT COALESCE(AVG(CAST(rating AS DECIMAL(5,2))), 0) FROM FEEDBACK")
            avg_rating = float(cur.fetchone()[0] or 0)
            cur.execute("SELECT COUNT(*) FROM BAD_REVIEW")
            issues = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM IMPROVEMENT_SUGGESTIONS")
            suggestions = cur.fetchone()[0]
            return jsonify({
                "success": True,
                "stats": {
                    "customers": customers,
                    "products": products,
                    "feedback": feedback,
                    "average_rating": round(avg_rating, 2),
                    "issues": issues,
                    "suggestions": suggestions,
                }
            })
    except Exception as exc:
        return json_error("Could not load dashboard data.", detail=str(exc))


@app.route("/api/products")
def products():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT p.product_id, p.name, p.category, p.description, p.image_url,
                       COUNT(f.feedback_id) AS feedback_count,
                       COALESCE(AVG(CAST(f.rating AS DECIMAL(5,2))), 0) AS average_rating
                FROM PRODUCT p
                LEFT JOIN FEEDBACK f ON f.product_id = p.product_id
                GROUP BY p.product_id, p.name, p.category, p.description, p.image_url
                ORDER BY p.product_id
            """)
            data = rows_to_dict(cur)
            for row in data:
                row["average_rating"] = float(row["average_rating"] or 0)
                row["image_url"] = row.get("image_url") or product_image_fallback(row.get("name"))
            return jsonify({"success": True, "products": data})
    except Exception as exc:
        return json_error("Could not load products.", detail=str(exc))


@app.route("/api/products/<int:product_id>")
def product_details_api(product_id):
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT p.product_id, p.name, p.category, p.description, p.image_url,
                       COUNT(f.feedback_id) AS feedback_count,
                       COALESCE(AVG(CAST(f.rating AS DECIMAL(5,2))), 0) AS average_rating
                FROM PRODUCT p
                LEFT JOIN FEEDBACK f ON f.product_id = p.product_id
                WHERE p.product_id = ?
                GROUP BY p.product_id, p.name, p.category, p.description, p.image_url
            """, product_id)
            rows = rows_to_dict(cur)

            if not rows:
                return json_error("Product not found.", 404)

            product = rows[0]
            product["average_rating"] = float(product["average_rating"] or 0)
            product["image_url"] = product.get("image_url") or product_image_fallback(product.get("name"))
            return jsonify({"success": True, "product": product})
    except Exception as exc:
        return json_error("Could not load this product.", detail=str(exc))


@app.route("/api/my-feedback")
def my_feedback():
    customer_id = session.get("customer_id")
    if not customer_id:
        return json_error("Please sign in first.", 401)
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT f.feedback_id, p.name AS product_name, f.rating,
                       f.comments, f.feedback_date
                FROM FEEDBACK f
                INNER JOIN PRODUCT p ON p.product_id = f.product_id
                WHERE f.customer_id = ?
                ORDER BY f.feedback_date DESC, f.feedback_id DESC
            """, customer_id)
            return jsonify({"success": True, "feedback": rows_to_dict(cur)})
    except Exception as exc:
        return json_error("Could not load your feedback.", detail=str(exc))


@app.route("/api/customers")
@admin_required
def customers():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT customer_id, name, email, phone FROM CUSTOMER ORDER BY name")
            return jsonify({"success": True, "customers": rows_to_dict(cur)})
    except Exception as exc:
        return json_error("Could not load customers.", detail=str(exc))


@app.route("/api/feedback", methods=["GET"])
@admin_required
def feedback_list():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT f.feedback_id, f.customer_id, c.name AS customer_name,
                       f.product_id, p.name AS product_name, p.category,
                       f.rating, f.comments, f.feedback_date
                FROM FEEDBACK f
                INNER JOIN CUSTOMER c ON c.customer_id = f.customer_id
                INNER JOIN PRODUCT p ON p.product_id = f.product_id
                ORDER BY f.feedback_date DESC, f.feedback_id DESC
            """)
            return jsonify({"success": True, "feedback": rows_to_dict(cur)})
    except Exception as exc:
        return json_error("Could not load feedback.", detail=str(exc))


@app.route("/api/feedback", methods=["POST"])
def add_feedback():
    customer_id = session.get("customer_id")
    if not customer_id:
        return json_error("Please sign in before submitting feedback.", 401)

    data = request.get_json(silent=True) or {}
    product_id = data.get("product_id")
    rating = data.get("rating")
    comments = str(data.get("comments", "")).strip()

    if not product_id or rating is None:
        return json_error("Product and rating are required.", 400)

    try:
        product_id = int(product_id)
        rating = int(rating)
    except (ValueError, TypeError):
        return json_error("Product and rating must be valid numbers.", 400)

    if not 1 <= rating <= 5:
        return json_error("Rating must be between 1 and 5.", 400)
    if len(comments) > 1000:
        return json_error("Comments are limited to 1000 characters.", 400)

    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT product_id FROM PRODUCT WHERE product_id = ?",
                product_id
            )
            if cur.fetchone() is None:
                return json_error("Selected product does not exist.", 404)

            cur.execute(
                """
                INSERT INTO FEEDBACK (
                    customer_id, product_id, rating, comments, feedback_date
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                customer_id,
                product_id,
                rating,
                comments or None,
                datetime.now()
            )

            # TR_AUTO_GOOD_REVIEW and TR_AUTO_BAD_REVIEW in the supplied
            # SQL script categorise the new feedback automatically.
            conn.commit()

            return jsonify({
                "success": True,
                "message": "Thank you! Your feedback was submitted successfully."
            }), 201
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return json_error("Could not save feedback.", detail=str(exc))


@app.route("/api/reviews")
@admin_required
def reviews():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT gr.review_id, gr.feedback_id, c.name AS customer_name,
                       p.name AS product_name, f.rating, gr.highlight,
                       f.feedback_date
                FROM GOOD_REVIEW gr
                INNER JOIN FEEDBACK f ON f.feedback_id = gr.feedback_id
                INNER JOIN CUSTOMER c ON c.customer_id = f.customer_id
                INNER JOIN PRODUCT p ON p.product_id = f.product_id
                ORDER BY f.feedback_date DESC
            """)
            good = rows_to_dict(cur)
            cur.execute("""
                SELECT br.review_id, br.feedback_id, c.name AS customer_name,
                       p.name AS product_name, f.rating, br.issue, br.severity,
                       f.feedback_date
                FROM BAD_REVIEW br
                INNER JOIN FEEDBACK f ON f.feedback_id = br.feedback_id
                INNER JOIN CUSTOMER c ON c.customer_id = f.customer_id
                INNER JOIN PRODUCT p ON p.product_id = f.product_id
                ORDER BY f.feedback_date DESC
            """)
            bad = rows_to_dict(cur)
            cur.execute("""
                SELECT s.suggestion_id, s.feedback_id, c.name AS customer_name,
                       p.name AS product_name, s.suggestion_text, f.feedback_date
                FROM IMPROVEMENT_SUGGESTIONS s
                INNER JOIN FEEDBACK f ON f.feedback_id = s.feedback_id
                INNER JOIN CUSTOMER c ON c.customer_id = f.customer_id
                INNER JOIN PRODUCT p ON p.product_id = f.product_id
                ORDER BY f.feedback_date DESC
            """)
            suggestions = rows_to_dict(cur)
            return jsonify({"success": True, "good": good, "bad": bad, "suggestions": suggestions})
    except Exception as exc:
        return json_error("Could not load review data.", detail=str(exc))


@app.route("/api/analytics")
@admin_required
def analytics():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT rating, COUNT(*) AS count
                FROM FEEDBACK
                GROUP BY rating
                ORDER BY rating
            """)
            ratings = rows_to_dict(cur)
            cur.execute("""
                SELECT p.name AS product_name,
                       COUNT(f.feedback_id) AS feedback_count,
                       COALESCE(AVG(CAST(f.rating AS DECIMAL(5,2))), 0) AS average_rating
                FROM PRODUCT p
                LEFT JOIN FEEDBACK f ON f.product_id = p.product_id
                GROUP BY p.product_id, p.name
                ORDER BY average_rating DESC, p.name
            """)
            product_ratings = rows_to_dict(cur)
            for row in product_ratings:
                row["average_rating"] = float(row["average_rating"] or 0)
            cur.execute("""
                SELECT COALESCE(severity, 'Unspecified') AS severity, COUNT(*) AS count
                FROM BAD_REVIEW
                GROUP BY severity
                ORDER BY count DESC
            """)
            severity = rows_to_dict(cur)
            return jsonify({
                "success": True,
                "ratings": ratings,
                "product_ratings": product_ratings,
                "severity": severity
            })
    except Exception as exc:
        return json_error("Could not load analytics.", detail=str(exc))


@app.route("/api/admins")
@admin_required
def admins():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT admin_id, name, role FROM ADMIN ORDER BY name")
            return jsonify({"success": True, "admins": rows_to_dict(cur)})
    except Exception as exc:
        return json_error("Could not load admins.", detail=str(exc))


@app.route("/api/reports", methods=["GET"])
@admin_required
def reports():
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT r.report_id, r.admin_id, a.name AS admin_name,
                       a.role, r.generated_date, r.summary
                FROM REPORT r
                INNER JOIN ADMIN a ON a.admin_id = r.admin_id
                ORDER BY r.generated_date DESC, r.report_id DESC
            """)
            return jsonify({"success": True, "reports": rows_to_dict(cur)})
    except Exception as exc:
        return json_error("Could not load reports.", detail=str(exc))


@app.route("/api/reports", methods=["POST"])
@admin_required
def create_report():
    data = request.get_json(silent=True) or {}
    admin_id = data.get("admin_id")
    summary = str(data.get("summary", "")).strip()
    if not admin_id or not summary:
        return json_error("Admin and summary are required.", 400)
    try:
        admin_id = int(admin_id)
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT admin_id FROM ADMIN WHERE admin_id = ?", admin_id)
            if cur.fetchone() is None:
                return json_error("Selected admin does not exist.", 400)
            cur.execute("""
                INSERT INTO REPORT (admin_id, generated_date, summary)
                VALUES (?, ?, ?)
            """, admin_id, datetime.now(), summary[:2000])
            cur.execute("SELECT CAST(SCOPE_IDENTITY() AS INT)")
            report_id = cur.fetchone()[0]
            conn.commit()
            return jsonify({"success": True, "report_id": report_id, "message": "Report saved."}), 201
    except Exception as exc:
        return json_error("Could not save report.", detail=str(exc))


@app.errorhandler(404)
def not_found(error):
    if request.path.startswith("/api/"):
        return json_error("API endpoint not found.", 404)
    return render_template("login.html"), 404


if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "true").lower() == "true"
    app.run(host=host, port=port, debug=debug)
