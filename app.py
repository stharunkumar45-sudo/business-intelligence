import os
import smtplib
from email.message import EmailMessage
from functools import wraps

from flask import (
    Flask, render_template, request, jsonify,
    session, redirect, url_for
)

from dotenv import load_dotenv

from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

from config import get_db_connection
from ai.chatbot import ask_business_question
from ai.prediction import predict_sales


# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

load_dotenv()

app = Flask(__name__)

app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY missing in .env file")

app.config['SESSION_PERMANENT'] = False
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'


# ==========================================
# SEND APPROVAL EMAIL
# ==========================================

def send_approval_email(user_email, username, subject):

    print("SMTP EMAIL FUNCTION CALLED", flush=True)

    sender_email = os.getenv("SMTP_EMAIL")
    sender_password = os.getenv("SMTP_APP_PASSWORD")

    if not sender_email or not sender_password:
        raise ValueError(
            "SMTP_EMAIL or SMTP_APP_PASSWORD missing in .env"
        )

    email = EmailMessage()

    email["Subject"] = "Your Request Has Been Approved!"
    email["From"] = sender_email
    email["To"] = user_email

    email.set_content(f"""
Hello {username},

Good news!

Your request has been accepted by the Admin.

Request Subject: {subject}

Your request status is now APPROVED.

Thank you for contacting us.

Regards,
Admin Team
AI Business Intelligence Assistant
THARUN WEB SOLUTIONS
""")

    print("Connecting to Gmail SMTP...", flush=True)

    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        timeout=20
    ) as smtp:

        smtp.login(sender_email, sender_password)

        print("Gmail login successful.", flush=True)

        smtp.send_message(email)

    print("Approval email sent successfully!", flush=True)


# ==========================================
# ADMIN LOGIN PROTECTION
# ==========================================

def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# USER LOGIN PROTECTION
# ==========================================

def user_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not session.get("user_logged_in"):
            return redirect(url_for("user_login"))

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# WELCOME PAGE
# ==========================================

@app.route('/')
def welcome():

    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))

    if session.get("user_logged_in"):
        return redirect(url_for("user_dashboard"))

    return render_template("welcome.html")


# ==========================================
# ADMIN LOGIN
# ==========================================

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():

    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))

    if session.get("user_logged_in"):
        return redirect(url_for("user_dashboard"))

    if request.method == 'POST':

        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        admin_username = os.getenv("ADMIN_USERNAME")
        admin_password_hash = os.getenv("ADMIN_PASSWORD_HASH")

        if (
            admin_username
            and admin_password_hash
            and username == admin_username
            and check_password_hash(admin_password_hash, password)
        ):

            session.clear()
            session['admin_logged_in'] = True
            session['admin_username'] = username

            return redirect(url_for('admin_dashboard'))

        return render_template(
            'admin_login.html',
            error="Invalid admin username or password!"
        )

    return render_template('admin_login.html')


# ==========================================
# ADMIN DASHBOARD
# ==========================================

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():

    return render_template('admin_dashboard.html')


# ==========================================
# ADMIN LOGOUT
# ==========================================

@app.route('/admin/logout')
@admin_required
def admin_logout():

    session.clear()
    return redirect(url_for('welcome'))


# ==========================================
# USER LOGIN
# ==========================================

@app.route('/user/login', methods=['GET', 'POST'])
def user_login():

    if session.get("user_logged_in"):
        return redirect(url_for("user_dashboard"))

    if session.get("admin_logged_in"):
        return redirect(url_for("admin_dashboard"))

    if request.method == 'POST':

        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        connection = None
        cursor = None
        user = None

        try:

            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute("""
                SELECT id, username, password_hash, role
                FROM app_users
                WHERE username = %s
            """, (username,))

            user = cursor.fetchone()

        except Exception as e:

            print("User Login Database Error:", repr(e), flush=True)

            return render_template(
                'user_login.html',
                error="Unable to connect to database. Try again."
            )

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

        if (
            user
            and user['role'] == 'user'
            and check_password_hash(user['password_hash'], password)
        ):

            session.clear()
            session['user_logged_in'] = True
            session['user_id'] = user['id']
            session['username'] = user['username']

            return redirect(url_for('user_dashboard'))

        return render_template(
            'user_login.html',
            error="Invalid username or password!"
        )

    return render_template('user_login.html')


# ==========================================
# USER DASHBOARD
# ==========================================

@app.route('/user/dashboard')
@user_required
def user_dashboard():

    return render_template(
        'user_dashboard.html',
        username=session.get('username')
    )


# ==========================================
# USER LOGOUT
# ==========================================

@app.route('/user/logout')
@user_required
def user_logout():

    session.clear()
    return redirect(url_for('welcome'))


# ==========================================
# CONTACT ADMIN
# ==========================================

@app.route('/contact-admin', methods=['GET', 'POST'])
def contact_admin():

    if request.method == 'POST':

        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        subject = request.form.get('subject', '').strip()
        message = request.form.get('message', '').strip()

        if not username or not email or not subject or not message:

            return render_template(
                'contact_admin.html',
                error="Please fill in all fields."
            )

        connection = None
        cursor = None

        try:

            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO admin_messages
                (username, email, subject, message)
                VALUES (%s, %s, %s, %s)
            """, (username, email, subject, message))

            connection.commit()

            return render_template(
                'contact_admin.html',
                success="Message sent successfully! Admin will contact you."
            )

        except Exception as e:

            if connection:
                connection.rollback()

            print("Contact Admin Error:", repr(e), flush=True)

            return render_template(
                'contact_admin.html',
                error="Unable to send message. Please try again."
            )

        finally:

            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template('contact_admin.html')


# ==========================================
# ADMIN - VIEW USER MESSAGES
# ==========================================

@app.route('/admin/messages')
@admin_required
def admin_messages():

    connection = None
    cursor = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM admin_messages
            ORDER BY created_at DESC
        """)

        messages = cursor.fetchall()

        return render_template(
            'admin_messages.html',
            messages=messages
        )

    except Exception as e:

        print("Admin Messages Error:", repr(e), flush=True)
        return "Unable to load user messages.", 500

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


# ==========================================
# ADMIN - APPROVE USER REQUEST + EMAIL RETRY
# ==========================================

@app.route('/admin/approve-message/<int:message_id>', methods=['POST'])
@admin_required
def admin_approve_message(message_id):

    connection = None
    cursor = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # GET REQUEST DETAILS

        cursor.execute("""
            SELECT id, username, email, subject, status, email_sent
            FROM admin_messages
            WHERE id = %s
        """, (message_id,))

        message = cursor.fetchone()

        if not message:
            return "Message not found.", 404

        if not message['email']:
            return "User email address is missing.", 400

        # PREVENT DUPLICATE EMAIL

        if message['email_sent']:
            return redirect(url_for('admin_messages'))

        # SEND APPROVAL EMAIL

        try:

            send_approval_email(
                message['email'],
                message['username'],
                message['subject']
            )

        except Exception as email_error:

            print(
                "APPROVAL EMAIL ERROR:",
                repr(email_error),
                flush=True
            )

            return (
                "Email failed. Check SMTP settings and try again.",
                500
            )

        # UPDATE DATABASE AFTER EMAIL SUCCESS

        cursor.execute("""
            UPDATE admin_messages
            SET status = 'Approved',
                email_sent = 1
            WHERE id = %s
        """, (message_id,))

        connection.commit()

        print(
            "Request approved and email sent successfully.",
            flush=True
        )

        return redirect(url_for('admin_messages'))

    except Exception as e:

        if connection:
            connection.rollback()

        print("APPROVE REQUEST ERROR:", repr(e), flush=True)

        return "Unable to approve request.", 500

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


# ==========================================
# BUSINESS HOME DASHBOARD
# ==========================================

@app.route('/dashboard')
@admin_required
def home():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                SUM(quantity * unit_price) AS revenue,
                COUNT(*) AS orders,
                COUNT(DISTINCT customer_name) AS customers,
                SUM(quantity * (unit_price - cost_price)) AS profit
            FROM sales
        """)

        data = cursor.fetchone()

    finally:

        cursor.close()
        connection.close()

    return render_template('index.html', data=data)


# ==========================================
# ANALYTICS
# ==========================================

@app.route('/analytics')
@admin_required
def analytics():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                category,
                SUM(quantity * unit_price) AS revenue,
                SUM(quantity) AS total_quantity,
                SUM(quantity * (unit_price - cost_price)) AS profit
            FROM sales
            GROUP BY category
        """)

        analytics_data = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    total_revenue = sum(
        float(item['revenue'] or 0)
        for item in analytics_data
    )

    total_profit = sum(
        float(item['profit'] or 0)
        for item in analytics_data
    )

    best_category = max(
        analytics_data,
        key=lambda x: float(x['revenue'] or 0),
        default=None
    )

    insights = [
        f"Total business revenue is ₹{total_revenue:,.2f}.",
        f"Total business profit is ₹{total_profit:,.2f}."
    ]

    if best_category:

        insights.append(
            f"{best_category['category']} is your highest revenue category."
        )

    insights.append(
        "Consider promoting your best-selling products to increase revenue."
    )

    return render_template(
        'analytics.html',
        analytics_data=analytics_data,
        insights=insights
    )


# ==========================================
# CUSTOMER ANALYTICS
# ==========================================

@app.route('/customers')
@admin_required
def customers():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                customer_name,
                COUNT(*) AS total_orders,
                SUM(quantity * unit_price) AS total_spent,
                SUM(quantity * (unit_price - cost_price)) AS total_profit
            FROM sales
            GROUP BY customer_name
            ORDER BY total_spent DESC
        """)

        customer_data = cursor.fetchall()

        cursor.execute("""
            SELECT
                city,
                COUNT(DISTINCT customer_name) AS total_customers,
                SUM(quantity * unit_price) AS revenue
            FROM sales
            GROUP BY city
            ORDER BY revenue DESC
        """)

        city_data = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    total_customers = len(customer_data)

    total_spending = sum(
        float(item['total_spent'] or 0)
        for item in customer_data
    )

    return render_template(
        'customers.html',
        customer_data=customer_data,
        city_data=city_data,
        total_customers=total_customers,
        total_spending=total_spending
    )


# ==========================================
# USER MANAGEMENT
# ==========================================

@app.route('/admin/users')
@admin_required
def manage_users():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, username, role, created_at
            FROM app_users
            ORDER BY id DESC
        """)

        users = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    return render_template(
        'manage_users.html',
        users=users
    )


# ==========================================
# ADD USER
# ==========================================

@app.route('/admin/users/add', methods=['POST'])
@admin_required
def add_user():

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    role = request.form.get('role', 'user')

    if not username or len(password) < 8:
        return "Username required and password must have at least 8 characters.", 400

    if role not in ['admin', 'user']:
        return "Invalid user role.", 400

    password_hash = generate_password_hash(password)

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            INSERT INTO app_users (username, password_hash, role)
            VALUES (%s, %s, %s)
        """, (username, password_hash, role))

        connection.commit()

    except Exception as e:

        connection.rollback()
        print("Add User Error:", repr(e), flush=True)

        return "Unable to add user. Username may already exist.", 400

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for('manage_users'))


# ==========================================
# EDIT USER
# ==========================================

@app.route('/admin/users/edit/<int:user_id>', methods=['POST'])
@admin_required
def edit_user(user_id):

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    role = request.form.get('role', 'user')

    if not username or role not in ['admin', 'user']:
        return "Invalid username or role.", 400

    if password and len(password) < 8:
        return "Password must contain at least 8 characters.", 400

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        if password:

            password_hash = generate_password_hash(password)

            cursor.execute("""
                UPDATE app_users
                SET username=%s, password_hash=%s, role=%s
                WHERE id=%s
            """, (username, password_hash, role, user_id))

        else:

            cursor.execute("""
                UPDATE app_users
                SET username=%s, role=%s
                WHERE id=%s
            """, (username, role, user_id))

        connection.commit()

    except Exception as e:

        connection.rollback()
        print("Edit User Error:", repr(e), flush=True)

        return "Unable to update user. Check whether username already exists.", 400

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for('manage_users'))


# ==========================================
# DELETE USER
# ==========================================

@app.route('/admin/users/delete/<int:user_id>', methods=['POST'])
@admin_required
def delete_user(user_id):

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            "DELETE FROM app_users WHERE id=%s",
            (user_id,)
        )

        connection.commit()

    except Exception as e:

        connection.rollback()
        print("Delete User Error:", repr(e), flush=True)

        return "Unable to delete user.", 500

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for('manage_users'))


# ==========================================
# BUSINESS CUSTOMER MANAGEMENT
# ==========================================

@app.route('/admin/customers')
@admin_required
def manage_customers():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT *
            FROM business_customers
            ORDER BY id DESC
        """)

        customers_list = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    return render_template(
        'manage_customers.html',
        customers=customers_list
    )


# ==========================================
# ADD BUSINESS CUSTOMER
# ==========================================

@app.route('/admin/customers/add', methods=['POST'])
@admin_required
def add_customer():

    customer_name = request.form.get('customer_name', '').strip()
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()
    city = request.form.get('city', '').strip()
    address = request.form.get('address', '').strip()

    if not customer_name:
        return "Customer name is required.", 400

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            INSERT INTO business_customers
            (customer_name, email, phone, city, address)
            VALUES (%s, %s, %s, %s, %s)
        """, (customer_name, email, phone, city, address))

        connection.commit()

    except Exception as e:

        connection.rollback()
        print("Add Customer Error:", repr(e), flush=True)

        return "Unable to add customer.", 500

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for('manage_customers'))


# ==========================================
# EDIT BUSINESS CUSTOMER
# ==========================================

@app.route('/admin/customers/edit/<int:customer_id>', methods=['POST'])
@admin_required
def edit_customer(customer_id):

    customer_name = request.form.get('customer_name', '').strip()
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()
    city = request.form.get('city', '').strip()
    address = request.form.get('address', '').strip()

    if not customer_name:
        return "Customer name is required.", 400

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute("""
            UPDATE business_customers
            SET customer_name=%s,
                email=%s,
                phone=%s,
                city=%s,
                address=%s
            WHERE id=%s
        """, (
            customer_name,
            email,
            phone,
            city,
            address,
            customer_id
        ))

        connection.commit()

    except Exception as e:

        connection.rollback()
        print("Edit Customer Error:", repr(e), flush=True)

        return "Unable to update customer.", 500

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for('manage_customers'))


# ==========================================
# DELETE BUSINESS CUSTOMER
# ==========================================

@app.route('/admin/customers/delete/<int:customer_id>', methods=['POST'])
@admin_required
def delete_customer(customer_id):

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            "DELETE FROM business_customers WHERE id=%s",
            (customer_id,)
        )

        connection.commit()

    except Exception as e:

        connection.rollback()
        print("Delete Customer Error:", repr(e), flush=True)

        return "Unable to delete customer.", 500

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for('manage_customers'))


# ==========================================
# AI CHATBOT
# ==========================================

@app.route('/chatbot')
@admin_required
def chatbot():

    return render_template('chatbot.html')


@app.route('/api/chat', methods=['POST'])
@admin_required
def chat_api():

    try:

        data = request.get_json(silent=True) or {}
        question = data.get('message', '').strip()

        if not question:
            return jsonify({
                "answer": "Please enter your question."
            }), 400

        answer = ask_business_question(question)

        return jsonify({
            "answer": answer
        })

    except Exception as e:

        print("Chat API Error:", repr(e), flush=True)

        return jsonify({
            "answer": "Sorry! Something went wrong. Please try again."
        }), 500


# ==========================================
# SALES PREDICTION
# ==========================================

@app.route('/prediction')
@admin_required
def prediction():

    try:

        prediction_data = predict_sales()

        return render_template(
            'prediction.html',
            prediction_data=prediction_data
        )

    except Exception as e:

        print("Prediction Error:", repr(e), flush=True)
        return f"Sales Prediction Error: {e}", 500


# ==========================================
# REPORTS
# ==========================================

@app.route('/reports')
@admin_required
def reports():

    return render_template('reports.html')


@app.route('/api/reports')
@admin_required
def report_api():

    connection = None
    cursor = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                SUM(quantity * unit_price) AS revenue,
                COUNT(*) AS orders,
                COUNT(DISTINCT customer_name) AS customers,
                SUM(quantity * (unit_price - cost_price)) AS profit
            FROM sales
        """)

        data = cursor.fetchone()

        return jsonify({
            "revenue": float(data['revenue'] or 0),
            "orders": data['orders'] or 0,
            "customers": data['customers'] or 0,
            "profit": float(data['profit'] or 0)
        })

    except Exception as e:

        print("Reports Error:", repr(e), flush=True)

        return jsonify({
            "error": "Unable to generate business report."
        }), 500

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


# ==========================================
# START APPLICATION
# ==========================================

if __name__ == '__main__':

    try:

        connection = get_db_connection()
        print("MySQL Connected Successfully!", flush=True)
        connection.close()

    except Exception as e:

        print("MySQL Connection Failed:", repr(e), flush=True)

    app.run(debug=True)