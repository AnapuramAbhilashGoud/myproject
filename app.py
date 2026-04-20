from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from datetime import datetime
from twilio.rest import Client

app = Flask(__name__)
app.secret_key = "medcare_premium_2026"

# =========================
# TWILIO WHATSAPP SETTINGS
# =========================
TWILIO_ACCOUNT_SID = "AC9bb91c78cd153723245047d28aecd61e"
TWILIO_AUTH_TOKEN = "d202f73e6c6818a3bae92e69123b9b74"
TWILIO_WHATSAPP_NUMBER = "whatsapp:+14155238886"

DB_NAME = "hospital.db"


def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE,
            password TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            age INTEGER,
            gender TEXT,
            disease TEXT,
            phone TEXT,
            address TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            spec TEXT,
            experience TEXT,
            phone TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            p_name TEXT,
            d_name TEXT,
            date TEXT,
            time TEXT,
            phone TEXT,
            status TEXT DEFAULT 'Scheduled'
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS post_medication (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_name TEXT NOT NULL,
            doctor_name TEXT NOT NULL,
            medicine TEXT NOT NULL,
            food_to_take TEXT NOT NULL,
            food_to_avoid TEXT NOT NULL,
            precautions TEXT NOT NULL,
            next_visit_date TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS billing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_name TEXT NOT NULL,
            amount REAL NOT NULL,
            payment_method TEXT,
            payment_status TEXT DEFAULT 'Pending',
            date TEXT
        )
    """)

    existing_admin = cur.execute(
        "SELECT * FROM admin WHERE email = ?",
        ("admin@hospital.com",)
    ).fetchone()

    if not existing_admin:
        cur.execute(
            "INSERT INTO admin (email, password) VALUES (?, ?)",
            ("admin@hospital.com", "admin123")
        )

    conn.commit()

    # if old table exists without phone column, add it
    cols = [row["name"] for row in cur.execute("PRAGMA table_info(appointments)").fetchall()]
    if "phone" not in cols:
        cur.execute("ALTER TABLE appointments ADD COLUMN phone TEXT")
        conn.commit()

    conn.close()


def login_required():
    return "user" in session


def normalize_phone_number(phone):
    if not phone:
        return None

    phone = str(phone).strip().replace(" ", "").replace("-", "")

    if phone.startswith("+"):
        return phone

    if len(phone) == 10 and phone.isdigit():
        return "+91" + phone

    return phone


def send_whatsapp_to_patient(to_phone, message_text):
    try:
        if not to_phone:
            return False, "Phone number is empty"

        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

        print("SENDING TO:", to_phone)

        msg = client.messages.create(
            body=message_text,
            from_=TWILIO_WHATSAPP_NUMBER,
            to="whatsapp:" + to_phone
        )

        print("SUCCESS SID:", msg.sid)
        return True, "Message sent"

    except Exception as e:
        print("TWILIO ERROR:", str(e))
        return False, str(e)


# -------------------- AUTH --------------------

@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM admin WHERE email = ? AND password = ?",
            (email, password)
        ).fetchone()
        conn.close()

        if user:
            session["user"] = email
            flash("Login successful")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid credentials")

    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")

        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO admin (email, password) VALUES (?, ?)",
                (email, password)
            )
            conn.commit()
            flash("Signup successful! Please login.")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Email already registered!")
        finally:
            conn.close()

    return render_template("signup.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# -------------------- DASHBOARD --------------------

@app.route("/dashboard")
def dashboard():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    p_count = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    d_count = conn.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
    a_count = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
    m_count = conn.execute("SELECT COUNT(*) FROM post_medication").fetchone()[0]
    b_count = conn.execute("SELECT COUNT(*) FROM billing").fetchone()[0]

    conn.close()

    return render_template(
        "dashboard.html",
        p_count=p_count,
        d_count=d_count,
        a_count=a_count,
        m_count=m_count,
        b_count=b_count
    )


# -------------------- PATIENTS --------------------

@app.route("/patients", methods=["GET", "POST"])
def patients():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        name = request.form.get("name")
        age = request.form.get("age")
        gender = request.form.get("gender")
        disease = request.form.get("disease")
        phone = request.form.get("phone")
        address = request.form.get("address")

        conn.execute("""
            INSERT INTO patients (name, age, gender, disease, phone, address)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (name, age, gender, disease, phone, address))
        conn.commit()
        return redirect(url_for("patients"))

    data = conn.execute("SELECT * FROM patients ORDER BY id DESC").fetchall()
    conn.close()

    return render_template("patients.html", patients=data)


@app.route("/edit_patient/<int:id>", methods=["GET", "POST"])
def edit_patient(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        name = request.form.get("name")
        age = request.form.get("age")
        gender = request.form.get("gender")
        disease = request.form.get("disease")
        phone = request.form.get("phone")
        address = request.form.get("address")

        conn.execute("""
            UPDATE patients
            SET name=?, age=?, gender=?, disease=?, phone=?, address=?
            WHERE id=?
        """, (name, age, gender, disease, phone, address, id))
        conn.commit()
        conn.close()
        return redirect(url_for("patients"))

    patient = conn.execute("SELECT * FROM patients WHERE id = ?", (id,)).fetchone()
    conn.close()

    return render_template("edit_patient.html", patient=patient)


@app.route("/delete_patient/<int:id>")
def delete_patient(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute("DELETE FROM patients WHERE id = ?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for("patients"))


# -------------------- DOCTORS --------------------

@app.route("/doctors", methods=["GET", "POST"])
def doctors():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        name = request.form.get("name")
        spec = request.form.get("spec")
        experience = request.form.get("experience")
        phone = request.form.get("phone")

        conn.execute("""
            INSERT INTO doctors (name, spec, experience, phone)
            VALUES (?, ?, ?, ?)
        """, (name, spec, experience, phone))
        conn.commit()
        return redirect(url_for("doctors"))

    data = conn.execute("SELECT * FROM doctors ORDER BY id DESC").fetchall()
    conn.close()

    return render_template("doctors.html", doctors=data)


@app.route("/edit_doctor/<int:id>", methods=["GET", "POST"])
def edit_doctor(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        name = request.form.get("name")
        spec = request.form.get("spec")
        experience = request.form.get("experience")
        phone = request.form.get("phone")

        conn.execute("""
            UPDATE doctors
            SET name=?, spec=?, experience=?, phone=?
            WHERE id=?
        """, (name, spec, experience, phone, id))
        conn.commit()
        conn.close()
        return redirect(url_for("doctors"))

    doctor = conn.execute("SELECT * FROM doctors WHERE id = ?", (id,)).fetchone()
    conn.close()

    return render_template("edit_doctor.html", doctor=doctor)


@app.route("/delete_doctor/<int:id>")
def delete_doctor(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute("DELETE FROM doctors WHERE id = ?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for("doctors"))


# -------------------- APPOINTMENTS --------------------

@app.route("/appointments", methods=["GET", "POST"])
def appointments():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        p_name = request.form.get("p_name", "").strip()
        d_name = request.form.get("d_name", "").strip()
        date = request.form.get("date", "").strip()
        time = request.form.get("time", "").strip()
        phone = request.form.get("phone", "").strip()

        if not phone:
            patient = conn.execute(
                "SELECT phone FROM patients WHERE name = ?",
                (p_name,)
            ).fetchone()

            if patient:
                phone = patient["phone"]

        conn.execute("""
            INSERT INTO appointments (p_name, d_name, date, time, phone)
            VALUES (?, ?, ?, ?, ?)
        """, (p_name, d_name, date, time, phone))
        conn.commit()

        phone_number = normalize_phone_number(phone)

        if phone_number:
            whatsapp_text = (
                f"Hello {p_name},\n"
                f"Your appointment has been booked successfully.\n"
                f"Doctor: {d_name}\n"
                f"Date: {date}\n"
                f"Time: {time}\n"
                f"Thank you."
            )

            success, info = send_whatsapp_to_patient(phone_number, whatsapp_text)

            if success:
                flash("Appointment booked and WhatsApp sent successfully")
            else:
                flash(f"Appointment booked but WhatsApp failed: {info}")
        else:
            flash("Appointment booked but phone not found")

        return redirect(url_for("appointments"))

    appointments_data = conn.execute("SELECT * FROM appointments ORDER BY id DESC").fetchall()
    patients_data = conn.execute("SELECT name, phone FROM patients").fetchall()
    doctors_data = conn.execute("SELECT name FROM doctors").fetchall()
    conn.close()

    return render_template(
        "appointments.html",
        appointments=appointments_data,
        patients=patients_data,
        doctors=doctors_data
    )


@app.route("/delete_appointment/<int:id>")
def delete_appointment(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute("DELETE FROM appointments WHERE id = ?", (id,))
    conn.commit()
    conn.close()

    flash("Appointment deleted successfully")
    return redirect(url_for("appointments"))
@app.route("/edit_appointment/<int:id>", methods=["GET", "POST"])
def edit_appointment(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        p_name = request.form.get("p_name", "").strip()
        d_name = request.form.get("d_name", "").strip()
        date = request.form.get("date", "").strip()
        time = request.form.get("time", "").strip()
        phone = request.form.get("phone", "").strip()
        status = request.form.get("status", "").strip()

        if not phone:
            patient = conn.execute(
                "SELECT phone FROM patients WHERE name = ?",
                (p_name,)
            ).fetchone()

            if patient:
                phone = patient["phone"]

        conn.execute("""
            UPDATE appointments
            SET p_name = ?, d_name = ?, date = ?, time = ?, phone = ?, status = ?
            WHERE id = ?
        """, (p_name, d_name, date, time, phone, status, id))
        conn.commit()
        conn.close()

        flash("Appointment updated successfully")
        return redirect(url_for("appointments"))

    appointment = conn.execute(
        "SELECT * FROM appointments WHERE id = ?",
        (id,)
    ).fetchone()

    patients_data = conn.execute("SELECT name FROM patients").fetchall()
    doctors_data = conn.execute("SELECT name FROM doctors").fetchall()
    conn.close()

    return render_template(
        "edit_appointment.html",
        appointment=appointment,
        patients=patients_data,
        doctors=doctors_data
    )


# -------------------- POST MEDICATION --------------------

@app.route("/post_medication", methods=["GET", "POST"])
def post_medication():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        patient_name = request.form.get("patient_name")
        doctor_name = request.form.get("doctor_name")
        medicine = request.form.get("medicine")
        food_to_take = request.form.get("food_to_take")
        food_to_avoid = request.form.get("food_to_avoid")
        precautions = request.form.get("precautions")
        next_visit_date = request.form.get("next_visit_date")

        conn.execute("""
            INSERT INTO post_medication
            (patient_name, doctor_name, medicine, food_to_take, food_to_avoid, precautions, next_visit_date)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            patient_name, doctor_name, medicine,
            food_to_take, food_to_avoid, precautions, next_visit_date
        ))
        conn.commit()

        patient = conn.execute(
            "SELECT phone FROM patients WHERE name = ?",
            (patient_name,)
        ).fetchone()

        if patient and patient["phone"]:
            phone_number = normalize_phone_number(patient["phone"])

            whatsapp_text = (
                f"MedCare HMS\n"
                f"Patient: {patient_name}\n"
                f"Doctor: {doctor_name}\n"
                f"Medicine: {medicine}\n"
                f"Food To Take: {food_to_take}\n"
                f"Food To Avoid: {food_to_avoid}\n"
                f"Precautions: {precautions}\n"
                f"Next Visit: {next_visit_date if next_visit_date else 'Not Mentioned'}"
            )

            success, info = send_whatsapp_to_patient(phone_number, whatsapp_text)

            if success:
                flash("Post medication saved and WhatsApp message sent successfully.")
            else:
                flash(f"Post medication saved, but WhatsApp message not sent. {info}")
        else:
            flash("Post medication saved, but patient phone number not found.")

        conn.close()
        return redirect(url_for("post_medication"))

    records = conn.execute("SELECT * FROM post_medication ORDER BY id DESC").fetchall()
    patients_data = conn.execute("SELECT name FROM patients").fetchall()
    doctors_data = conn.execute("SELECT name FROM doctors").fetchall()
    conn.close()

    return render_template(
        "post_medication.html",
        records=records,
        patients=patients_data,
        doctors=doctors_data
    )


@app.route("/edit_post_medication/<int:id>", methods=["GET", "POST"])
def edit_post_medication(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        patient_name = request.form.get("patient_name")
        doctor_name = request.form.get("doctor_name")
        medicine = request.form.get("medicine")
        food_to_take = request.form.get("food_to_take")
        food_to_avoid = request.form.get("food_to_avoid")
        precautions = request.form.get("precautions")
        next_visit_date = request.form.get("next_visit_date")

        conn.execute("""
            UPDATE post_medication
            SET patient_name=?, doctor_name=?, medicine=?, food_to_take=?,
                food_to_avoid=?, precautions=?, next_visit_date=?
            WHERE id=?
        """, (
            patient_name, doctor_name, medicine,
            food_to_take, food_to_avoid, precautions, next_visit_date, id
        ))
        conn.commit()

        patient = conn.execute(
            "SELECT phone FROM patients WHERE name = ?",
            (patient_name,)
        ).fetchone()

        if patient and patient["phone"]:
            phone_number = normalize_phone_number(patient["phone"])

            whatsapp_text = (
                f"MedCare HMS Update\n"
                f"Patient: {patient_name}\n"
                f"Doctor: {doctor_name}\n"
                f"Medicine: {medicine}\n"
                f"Food To Take: {food_to_take}\n"
                f"Food To Avoid: {food_to_avoid}\n"
                f"Precautions: {precautions}\n"
                f"Next Visit: {next_visit_date if next_visit_date else 'Not Mentioned'}"
            )

            success, info = send_whatsapp_to_patient(phone_number, whatsapp_text)

            if success:
                flash("Changes saved and WhatsApp message sent successfully.")
            else:
                flash(f"Changes saved, but WhatsApp message not sent. {info}")
        else:
            flash("Changes saved, but patient phone number not found.")

        conn.close()
        return redirect(url_for("post_medication"))

    record = conn.execute(
        "SELECT * FROM post_medication WHERE id = ?",
        (id,)
    ).fetchone()

    patients = conn.execute("SELECT name FROM patients").fetchall()
    doctors = conn.execute("SELECT name FROM doctors").fetchall()
    conn.close()

    return render_template(
        "edit_post_medication.html",
        record=record,
        patients=patients,
        doctors=doctors
    )


@app.route("/delete_post_medication/<int:id>")
def delete_post_medication(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute("DELETE FROM post_medication WHERE id = ?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for("post_medication"))


# -------------------- BILLING --------------------

@app.route("/billing", methods=["GET", "POST"])
def billing():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        patient_name = request.form.get("patient_name")
        amount = request.form.get("amount")
        payment_method = request.form.get("payment_method")
        payment_status = request.form.get("payment_status")
        date = request.form.get("date")

        if not date:
            date = datetime.now().strftime("%Y-%m-%d")

        conn.execute("""
            INSERT INTO billing (patient_name, amount, payment_method, payment_status, date)
            VALUES (?, ?, ?, ?, ?)
        """, (patient_name, amount, payment_method, payment_status, date))
        conn.commit()
        return redirect(url_for("billing"))

    bills = conn.execute("SELECT * FROM billing ORDER BY id DESC").fetchall()
    patients = conn.execute("SELECT name FROM patients").fetchall()
    conn.close()

    return render_template("billing.html", bills=bills, patients=patients)


@app.route("/edit_bill/<int:id>", methods=["GET", "POST"])
def edit_bill(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()

    if request.method == "POST":
        patient_name = request.form.get("patient_name")
        amount = request.form.get("amount")
        payment_method = request.form.get("payment_method")
        payment_status = request.form.get("payment_status")
        date = request.form.get("date")

        conn.execute("""
            UPDATE billing
            SET patient_name=?, amount=?, payment_method=?, payment_status=?, date=?
            WHERE id=?
        """, (patient_name, amount, payment_method, payment_status, date, id))
        conn.commit()
        conn.close()
        return redirect(url_for("billing"))

    bill = conn.execute("SELECT * FROM billing WHERE id = ?", (id,)).fetchone()
    patients = conn.execute("SELECT name FROM patients").fetchall()
    conn.close()

    return render_template("edit_bill.html", bill=bill, patients=patients)


@app.route("/delete_bill/<int:id>")
def delete_bill(id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute("DELETE FROM billing WHERE id = ?", (id,))
    conn.commit()
    conn.close()

    return redirect(url_for("billing"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)