
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash
)
from werkzeug.security import check_password_hash, generate_password_hash
from database import get_db, init_db
from datetime import date, datetime, timedelta
import sqlite3

from structures.sll import SinglyLinkedList
from structures.dll import DoublyLinkedList
from structures.stack import Stack
from structures.queue import Queue
from structures.tree import CategoryTree
from structures.graph import Graph


app = Flask(__name__)
app.secret_key = "telcare-demo-secret-key"


# =====================================================
# HELPER
# =====================================================

@app.template_filter("tanggal_indo")
def tanggal_indo(value):
    if not value:
        return "-"

    try:
        tanggal = datetime.strptime(str(value), "%Y-%m-%d")

        bulan = [
            "Januari", "Februari", "Maret", "April",
            "Mei", "Juni", "Juli", "Agustus",
            "September", "Oktober", "November", "Desember"
        ]

        return (
            f"{tanggal.day} {bulan[tanggal.month - 1]} "
            f"{tanggal.year}"
        )

    except (ValueError, TypeError):
        return value


def get_current_user():
    if "user_id" not in session:
        return None

    connection = get_db()

    try:
        user = connection.execute(
            "SELECT * FROM users WHERE id = ?",
            (session["user_id"],)
        ).fetchone()

        return user
    finally:
        connection.close()


def login_required():
    if "user_id" not in session:
        flash("Silakan login terlebih dahulu.", "error")
        return False

    return True


def admin_required():
    if not login_required():
        return False

    if session.get("role") != "admin":
        flash("Akses hanya untuk admin.", "error")
        return False

    return True


def student_required():
    if not login_required():
        return False

    if session.get("role") != "student":
        flash("Akses hanya untuk mahasiswa.", "error")
        return False

    return True


def counselor_required():
    if not login_required():
        return False

    if session.get("role") != "counselor":
        flash("Akses hanya untuk konselor.", "error")
        return False

    return True


# =====================================================
# LOGIN
# =====================================================

@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = get_db()

        try:
            user = connection.execute(
                """
                SELECT users.*, counselors.is_active AS counselor_active
                FROM users
                LEFT JOIN counselors
                    ON users.counselor_id = counselors.id
                WHERE users.username = ?
                """,
                (username,)
            ).fetchone()
        finally:
            connection.close()

        if user and check_password_hash(user["password"], password):

            if user["role"] == "inactive":
                flash("Akun ini sudah dinonaktifkan.", "error")
                return redirect(url_for("login"))

            if (
                user["role"] == "counselor"
                and user["counselor_active"] != 1
            ):
                flash("Akun konselor sudah tidak aktif.", "error")
                return redirect(url_for("login"))

            session.clear()

            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            session["navigation_history"] = []

            flash("Login berhasil. Selamat datang!", "success")

            return redirect(url_for("dashboard"))

        flash("Username atau password salah.", "error")

    return render_template("login.html")


# =====================================================
# LOGOUT
# =====================================================

@app.route("/logout")
def logout():

    session.clear()

    flash("Kamu berhasil logout.", "success")

    return redirect(url_for("login"))


# =====================================================
# DASHBOARD
# =====================================================

@app.route("/dashboard")
def dashboard():

    if not login_required():
        return redirect(url_for("login"))

    connection = get_db()

    # DASHBOARD ADMIN
    if session.get("role") == "admin":

        total_counselors = connection.execute(
            """
            SELECT COUNT(*)
            FROM counselors
            WHERE is_active = 1
            """
        ).fetchone()[0]

        total_bookings = connection.execute(
            "SELECT COUNT(*) FROM bookings"
        ).fetchone()[0]

        waiting_bookings = connection.execute(
            """
            SELECT COUNT(*)
            FROM bookings
            WHERE status = 'Menunggu'
            """
        ).fetchone()[0]

        completed_bookings = connection.execute(
            """
            SELECT COUNT(*)
            FROM bookings
            WHERE status = 'Selesai'
            """
        ).fetchone()[0]

        connection.close()

        return render_template(
            "dashboard.html",
            total_counselors=total_counselors,
            total_bookings=total_bookings,
            waiting_bookings=waiting_bookings,
            completed_bookings=completed_bookings
        )

   
    # DASHBOARD KONSELOR
    if session.get("role") == "counselor":

        counselor = connection.execute(
            """
            SELECT id
            FROM counselors
            WHERE id = (
                SELECT counselor_id
                FROM users
                WHERE id = ?
                AND role = 'counselor'
            )
            """,
            (session["user_id"],)
        ).fetchone()

        if not counselor:
            connection.close()
            session.clear()
            flash("Data konselor tidak ditemukan.", "error")
            return redirect(url_for("login"))

        counselor_id = counselor["id"]

        today = date.today().isoformat()
        current_time = datetime.now().strftime("%H:%M")

        # STATISTIK BOOKING HARI INI
        summary = connection.execute(
            """
            SELECT
                COUNT(*) AS total_patients,

                SUM(CASE
                    WHEN bookings.status = 'Menunggu'
                    THEN 1 ELSE 0
                END) AS waiting,

                SUM(CASE
                    WHEN bookings.status = 'Diproses'
                    THEN 1 ELSE 0
                END) AS processing,

                SUM(CASE
                    WHEN bookings.status = 'Selesai'
                    THEN 1 ELSE 0
                END) AS completed

            FROM bookings
            JOIN schedules
                ON bookings.schedule_id = schedules.id

            WHERE schedules.counselor_id = ?
            AND schedules.session_date = ?
            AND bookings.status != 'Dibatalkan'
            """,
            (counselor_id, today)
        ).fetchone()

        # JADWAL KONSELING TERDEKAT
        next_schedule = connection.execute(
            """
            SELECT
                schedules.id,
                schedules.session_date,
                schedules.start_time,
                schedules.end_time,
                schedules.mode,
                schedules.capacity,

                COUNT(
                    CASE
                        WHEN bookings.status != 'Dibatalkan'
                        THEN bookings.id
                    END
                ) AS total_patients

            FROM schedules

            LEFT JOIN bookings
                ON bookings.schedule_id = schedules.id

            WHERE schedules.counselor_id = ?
            AND schedules.is_active = 1
            AND (
                schedules.session_date > ?
                OR (
                    schedules.session_date = ?
                    AND schedules.end_time >= ?
                )
            )

            GROUP BY schedules.id

            ORDER BY
                schedules.session_date,
                schedules.start_time

            LIMIT 1
            """,
            (counselor_id, today, today, current_time)
        ).fetchone()

        # ANTREAN PASIEN HARI INI
        today_queue = connection.execute(
            """
            SELECT
                bookings.id,
                bookings.queue_number,
                bookings.category,
                bookings.status,
                users.full_name AS student_name,
                schedules.start_time,
                schedules.end_time,
                schedules.mode

            FROM bookings

            JOIN schedules
                ON bookings.schedule_id = schedules.id

            JOIN users
                ON bookings.user_id = users.id

            WHERE schedules.counselor_id = ?
            AND schedules.session_date = ?
            AND bookings.status != 'Dibatalkan'

            ORDER BY
                schedules.start_time,
                bookings.queue_number

            LIMIT 5
            """,
            (counselor_id, today)
        ).fetchall()

        connection.close()

        return render_template(
            "dashboard.html",
            summary=summary,
            next_schedule=next_schedule,
            today_queue=today_queue
        )


    # DASHBOARD MAHASISWA
    user_id = session["user_id"]

    total_bookings = connection.execute(
        """
        SELECT COUNT(*)
        FROM bookings
        WHERE user_id = ?
        """,
        (user_id,)
    ).fetchone()[0]

    active_bookings = connection.execute(
        """
        SELECT COUNT(*)
        FROM bookings
        WHERE user_id = ?
        AND status IN ('Menunggu', 'Diproses')
        """,
        (user_id,)
    ).fetchone()[0]

    connection.close()

    return render_template(
        "dashboard.html",
        total_bookings=total_bookings,
        active_bookings=active_bookings
    )


# =====================================================
# MANAJEMEN KONSELOR - ADMIN
# =====================================================

@app.route("/admin/counselors")
def counselors():

    if not admin_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        counselors_data = connection.execute(
            """
            SELECT
                counselors.*,
                counselors.full_name AS name,
                counselors.bio AS description,
                users.username AS account_username
            FROM counselors
            LEFT JOIN users
                ON users.counselor_id = counselors.id
                AND users.role = 'counselor'
            WHERE counselors.is_active = 1
            ORDER BY counselors.full_name ASC
            """
        ).fetchall()
    finally:
        connection.close()

    counselor_list = SinglyLinkedList()

    for counselor in counselors_data:
        counselor_list.append(dict(counselor))

    return render_template(
        "counselors.html",
        counselors=counselor_list.to_list()
    )


# =====================================================
# TAMBAH KONSELOR + AKUN LOGIN SEKALIGUS
# =====================================================

@app.route("/admin/counselors/add", methods=["POST"])
def add_counselor():

    if not admin_required():
        return redirect(url_for("login"))

    full_name = request.form.get("full_name", "").strip()
    specialization = request.form.get("specialization", "").strip()
    bio = request.form.get("bio", "").strip()
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not all([
        full_name,
        specialization,
        username,
        password
    ]):
        flash("Lengkapi seluruh data wajib konselor dan akun.", "error")
        return redirect(url_for("counselors"))

    if len(password) < 6:
        flash("Password minimal 6 karakter.", "error")
        return redirect(url_for("counselors"))

    connection = get_db()

    try:
        connection.execute("BEGIN IMMEDIATE")

        existing_user = connection.execute(
            """
            SELECT id
            FROM users
            WHERE username = ?
            """,
            (username,)
        ).fetchone()

        if existing_user:
            flash("Username sudah digunakan.", "error")
            return redirect(url_for("counselors"))

        cursor = connection.execute(
            """
            INSERT INTO counselors (
                full_name,
                specialization,
                bio,
                is_active
            )
            VALUES (?, ?, ?, 1)
            """,
            (full_name, specialization, bio)
        )

        counselor_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO users (
                username,
                password,
                full_name,
                role,
                counselor_id
            )
            VALUES (?, ?, ?, 'counselor', ?)
            """,
            (
                username,
                generate_password_hash(password),
                full_name,
                counselor_id
            )
        )

        connection.commit()

        flash(
            "Konselor dan satu akun login berhasil ditambahkan.",
            "success"
        )

    except sqlite3.IntegrityError:
        connection.rollback()
        flash(
            "Gagal menambahkan konselor. Username mungkin sudah digunakan.",
            "error"
        )

    except Exception as error:
        connection.rollback()
        flash(f"Terjadi kesalahan: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("counselors"))


# =====================================================
# EDIT DATA KONSELOR
# =====================================================

@app.route(
    "/admin/counselors/edit/<int:counselor_id>",
    methods=["POST"]
)
def edit_counselor(counselor_id):

    if not admin_required():
        return redirect(url_for("login"))

    full_name = request.form.get("full_name", "").strip()
    specialization = request.form.get("specialization", "").strip()
    bio = request.form.get("bio", "").strip()

    if not full_name or not specialization:
        flash("Nama dan spesialisasi wajib diisi.", "error")
        return redirect(url_for("counselors"))

    connection = get_db()

    try:
        counselor = connection.execute(
            """
            SELECT id
            FROM counselors
            WHERE id = ? AND is_active = 1
            """,
            (counselor_id,)
        ).fetchone()

        if not counselor:
            flash("Konselor tidak ditemukan atau sudah nonaktif.", "error")
            return redirect(url_for("counselors"))

        connection.execute(
            """
            UPDATE counselors
            SET full_name = ?,
                specialization = ?,
                bio = ?
            WHERE id = ?
            """,
            (full_name, specialization, bio, counselor_id)
        )

        connection.execute(
            """
            UPDATE users
            SET full_name = ?
            WHERE counselor_id = ?
            AND role = 'counselor'
            """,
            (full_name, counselor_id)
        )

        connection.commit()

        if session.get("counselor_id") == counselor_id:
            session["full_name"] = full_name

        flash("Data konselor berhasil diperbarui.", "success")

    except Exception as error:
        connection.rollback()
        flash(f"Gagal memperbarui konselor: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("counselors"))

# =====================================================
# UBAH USERNAME AKUN KONSELOR - ADMIN
# =====================================================

@app.route(
    "/admin/counselors/<int:counselor_id>/username",
    methods=["POST"]
)
def update_counselor_username(counselor_id):

    if not admin_required():
        return redirect(url_for("login"))

    username = request.form.get("username", "").strip().lower()

    if not username:
        flash("Username tidak boleh kosong.", "error")
        return redirect(url_for("counselors"))

    if len(username) < 3:
        flash("Username minimal 3 karakter.", "error")
        return redirect(url_for("counselors"))

    if not all(
        char.isalnum() or char in "._"
        for char in username
    ):
        flash(
            "Username hanya boleh berisi huruf, angka, titik, dan underscore.",
            "error"
        )
        return redirect(url_for("counselors"))

    connection = get_db()

    try:
        counselor = connection.execute(
            """
            SELECT id
            FROM counselors
            WHERE id = ?
            AND is_active = 1
            """,
            (counselor_id,)
        ).fetchone()

        if not counselor:
            flash("Konselor tidak ditemukan atau sudah nonaktif.", "error")
            return redirect(url_for("counselors"))

        account = connection.execute(
            """
            SELECT id
            FROM users
            WHERE counselor_id = ?
            AND role = 'counselor'
            """,
            (counselor_id,)
        ).fetchone()

        if not account:
            flash("Akun login konselor tidak ditemukan.", "error")
            return redirect(url_for("counselors"))

        existing_username = connection.execute(
            """
            SELECT id
            FROM users
            WHERE username = ?
            AND id != ?
            """,
            (username, account["id"])
        ).fetchone()

        if existing_username:
            flash("Username sudah digunakan akun lain.", "error")
            return redirect(url_for("counselors"))

        connection.execute(
            """
            UPDATE users
            SET username = ?
            WHERE id = ?
            """,
            (username, account["id"])
        )

        connection.commit()

        flash("Username akun konselor berhasil diperbarui.", "success")

    except sqlite3.Error as error:
        connection.rollback()
        flash(f"Gagal mengubah username: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("counselors"))


# =====================================================
# RESET PASSWORD AKUN KONSELOR - ADMIN
# =====================================================

@app.route(
    "/admin/counselors/<int:counselor_id>/password",
    methods=["POST"]
)
def reset_counselor_password(counselor_id):

    if not admin_required():
        return redirect(url_for("login"))

    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not password or not confirm_password:
        flash("Password dan konfirmasi password wajib diisi.", "error")
        return redirect(url_for("counselors"))

    if len(password) < 6:
        flash("Password minimal 6 karakter.", "error")
        return redirect(url_for("counselors"))

    if password != confirm_password:
        flash("Konfirmasi password tidak cocok.", "error")
        return redirect(url_for("counselors"))

    connection = get_db()

    try:
        counselor = connection.execute(
            """
            SELECT id
            FROM counselors
            WHERE id = ?
            AND is_active = 1
            """,
            (counselor_id,)
        ).fetchone()

        if not counselor:
            flash("Konselor tidak ditemukan atau sudah nonaktif.", "error")
            return redirect(url_for("counselors"))

        account = connection.execute(
            """
            SELECT id
            FROM users
            WHERE counselor_id = ?
            AND role = 'counselor'
            """,
            (counselor_id,)
        ).fetchone()

        if not account:
            flash("Akun login konselor tidak ditemukan.", "error")
            return redirect(url_for("counselors"))

        hashed_password = generate_password_hash(password)

        connection.execute(
            """
            UPDATE users
            SET password = ?
            WHERE id = ?
            """,
            (hashed_password, account["id"])
        )

        connection.commit()

        flash("Password akun konselor berhasil direset.", "success")

    except sqlite3.Error as error:
        connection.rollback()
        flash(f"Gagal mereset password: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("counselors"))


# =====================================================
# BUAT AKUN UNTUK KONSELOR LAMA
# =====================================================

@app.route(
    "/admin/counselors/account/<int:counselor_id>",
    methods=["POST"]
)
def create_counselor_account(counselor_id):

    if not admin_required():
        return redirect(url_for("login"))

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")

    if not username or not password:
        flash("Username dan password wajib diisi.", "error")
        return redirect(url_for("counselors"))

    if len(password) < 6:
        flash("Password minimal 6 karakter.", "error")
        return redirect(url_for("counselors"))

    connection = get_db()

    try:
        connection.execute("BEGIN IMMEDIATE")

        counselor = connection.execute(
            """
            SELECT id, full_name
            FROM counselors
            WHERE id = ?
            AND is_active = 1
            """,
            (counselor_id,)
        ).fetchone()

        if not counselor:
            flash("Konselor tidak ditemukan atau sudah nonaktif.", "error")
            return redirect(url_for("counselors"))

        existing_account = connection.execute(
            """
            SELECT id
            FROM users
            WHERE counselor_id = ?
            AND role = 'counselor'
            """,
            (counselor_id,)
        ).fetchone()

        if existing_account:
            flash("Konselor ini sudah memiliki akun login.", "error")
            return redirect(url_for("counselors"))

        connection.execute(
            """
            INSERT INTO users (
                username,
                password,
                full_name,
                role,
                counselor_id
            )
            VALUES (?, ?, ?, 'counselor', ?)
            """,
            (
                username,
                generate_password_hash(password),
                counselor["full_name"],
                counselor_id
            )
        )

        connection.commit()

        flash("Akun konselor lama berhasil dibuat.", "success")

    except sqlite3.IntegrityError:
        connection.rollback()
        flash("Username sudah digunakan.", "error")

    except Exception as error:
        connection.rollback()
        flash(f"Gagal membuat akun: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("counselors"))


# =====================================================
# NONAKTIFKAN KONSELOR
# =====================================================

@app.route(
    "/admin/counselors/delete/<int:counselor_id>",
    methods=["POST"]
)
def delete_counselor(counselor_id):

    if not admin_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        connection.execute("BEGIN IMMEDIATE")

        counselor = connection.execute(
            """
            SELECT id
            FROM counselors
            WHERE id = ?
            """,
            (counselor_id,)
        ).fetchone()

        if not counselor:
            flash("Konselor tidak ditemukan.", "error")
            return redirect(url_for("counselors"))

        connection.execute(
            """
            UPDATE counselors
            SET is_active = 0
            WHERE id = ?
            """,
            (counselor_id,)
        )

        connection.execute(
            """
            UPDATE users
            SET role = 'inactive'
            WHERE counselor_id = ?
            AND role = 'counselor'
            """,
            (counselor_id,)
        )

        connection.commit()

        flash("Konselor berhasil dinonaktifkan.", "success")

    except Exception as error:
        connection.rollback()
        flash(f"Gagal menonaktifkan konselor: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("counselors"))


# =====================================================
# DIREKTORI KONSELOR - MAHASISWA
# =====================================================

@app.route("/counselors")
def counselor_directory():

    if not student_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        counselors_data = connection.execute(
            """
            SELECT
                *,
                full_name AS name,
                bio AS description
            FROM counselors
            WHERE is_active = 1
            ORDER BY full_name ASC
            """
        ).fetchall()
    finally:
        connection.close()

    counselor_list = SinglyLinkedList()
    specialty_tree = CategoryTree()
    specialty_graph = Graph()

    for counselor in counselors_data:

        counselor_dict = dict(counselor)
        counselor_list.append(counselor_dict)

        specialty = counselor_dict.get(
            "specialization",
            "Umum"
        )

        if specialty not in specialty_tree.get_categories():
            specialty_tree.add_category(specialty)

        specialty_graph.add_edge(
            counselor_dict["full_name"],
            specialty
        )

    return render_template(
        "counselor_directory.html",
        counselors=counselor_list.to_list(),
        specialty_tree=specialty_tree,
        specialty_graph=specialty_graph
    )


# =====================================================
# MANAJEMEN JADWAL - ADMIN
# =====================================================

@app.route("/admin/schedules")
def schedules():

    if not admin_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        schedules_data = connection.execute(
            """
            SELECT
                schedules.*,
                counselors.full_name AS counselor_name,

                schedules.capacity - (
                    SELECT COUNT(*)
                    FROM bookings
                    WHERE bookings.schedule_id = schedules.id
                    AND bookings.status != 'Dibatalkan'
                ) AS remaining

            FROM schedules

            JOIN counselors
                ON schedules.counselor_id = counselors.id

            ORDER BY
                schedules.session_date,
                schedules.start_time
            """
        ).fetchall()

        counselors_data = connection.execute(
            """
            SELECT
                *,
                full_name AS name,
                bio AS description
            FROM counselors
            WHERE is_active = 1
            ORDER BY full_name ASC
            """
        ).fetchall()
    finally:
        connection.close()

    schedule_list = DoublyLinkedList()

    for item in schedules_data:
        schedule_list.append(dict(item))

    return render_template(
        "schedules.html",
        schedules=schedule_list.to_list(),
        counselors=counselors_data
    )


# =====================================================
# TAMBAH KETERSEDIAAN KONSELOR
# OTOMATIS MEMBUAT SLOT PER 1 JAM
# =====================================================

@app.route("/admin/schedules/add", methods=["POST"])
def add_schedule():

    if not admin_required():
        return redirect(url_for("login"))

    counselor_id = request.form.get("counselor_id", "").strip()
    session_date = request.form.get("session_date", "").strip()
    start_time = request.form.get("start_time", "").strip()
    end_time = request.form.get("end_time", "").strip()
    mode = request.form.get("mode", "").strip()
    capacity = request.form.get("capacity", "3").strip() or "3"

    if not all([
        counselor_id,
        session_date,
        start_time,
        end_time,
        mode
    ]):
        flash("Semua data jadwal wajib diisi.", "error")
        return redirect(url_for("schedules"))

    if mode not in ["Online", "Offline"]:
        flash("Mode konseling tidak valid.", "error")
        return redirect(url_for("schedules"))

    try:
        counselor_id = int(counselor_id)
        capacity = int(capacity)

        if capacity <= 0:
            raise ValueError

    except ValueError:
        flash("Kapasitas harus berupa angka lebih dari nol.", "error")
        return redirect(url_for("schedules"))

    try:
        selected_date = datetime.strptime(
            session_date,
            "%Y-%m-%d"
        ).date()

        start_datetime = datetime.strptime(
            start_time,
            "%H:%M"
        )

        end_datetime = datetime.strptime(
            end_time,
            "%H:%M"
        )

    except ValueError:
        flash("Format tanggal atau jam tidak valid.", "error")
        return redirect(url_for("schedules"))

    if selected_date < date.today():
        flash("Tanggal jadwal tidak boleh berada di masa lalu.", "error")
        return redirect(url_for("schedules"))

    if start_datetime >= end_datetime:
        flash("Jam selesai harus setelah jam mulai.", "error")
        return redirect(url_for("schedules"))

    duration_seconds = (
        end_datetime - start_datetime
    ).total_seconds()

    if (
        start_datetime.minute != 0
        or end_datetime.minute != 0
        or duration_seconds % 3600 != 0
    ):
        flash(
            "Rentang waktu harus menggunakan jam penuh "
            "dan berdurasi kelipatan 1 jam.",
            "error"
        )
        return redirect(url_for("schedules"))

    connection = get_db()

    try:
        connection.execute("BEGIN IMMEDIATE")

        counselor = connection.execute(
            """
            SELECT id
            FROM counselors
            WHERE id = ?
            AND is_active = 1
            """,
            (counselor_id,)
        ).fetchone()

        if not counselor:
            flash(
                "Konselor tidak ditemukan atau tidak aktif.",
                "error"
            )
            return redirect(url_for("schedules"))

        current_time = start_datetime
        generated_slots = []

        while current_time < end_datetime:

            next_time = current_time + timedelta(hours=1)

            slot_start = current_time.strftime("%H:%M")
            slot_end = next_time.strftime("%H:%M")

            overlapping = connection.execute(
                """
                SELECT id
                FROM schedules
                WHERE counselor_id = ?
                AND session_date = ?
                AND mode = ?
                AND is_active = 1
                AND start_time < ?
                AND end_time > ?
                LIMIT 1
                """,
                (
                    counselor_id,
                    session_date,
                    mode,
                    slot_end,
                    slot_start
                )
            ).fetchone()

            if overlapping:
                flash(
                    f"Jadwal bentrok pada pukul "
                    f"{slot_start}–{slot_end}.",
                    "error"
                )
                return redirect(url_for("schedules"))

            generated_slots.append((
                counselor_id,
                session_date,
                slot_start,
                slot_end,
                mode,
                capacity
            ))

            current_time = next_time

        connection.executemany(
            """
            INSERT INTO schedules (
                counselor_id,
                session_date,
                start_time,
                end_time,
                mode,
                capacity,
                is_active
            )
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            generated_slots
        )

        connection.commit()

        flash(
            f"{len(generated_slots)} sesi berdurasi satu jam berhasil dibuat.",
            "success"
        )

    except sqlite3.Error as error:
        connection.rollback()
        flash(f"Gagal menambahkan jadwal: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("schedules"))


# =====================================================
# HAPUS JADWAL - ADMIN
# =====================================================

@app.route(
    "/admin/schedules/delete/<int:schedule_id>",
    methods=["POST"]
)
def delete_schedule(schedule_id):

    if not admin_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        existing_booking = connection.execute(
            """
            SELECT id
            FROM bookings
            WHERE schedule_id = ?
            LIMIT 1
            """,
            (schedule_id,)
        ).fetchone()

        if existing_booking:
            flash(
                "Jadwal tidak dapat dihapus karena sudah memiliki booking.",
                "error"
            )
            return redirect(url_for("schedules"))

        connection.execute(
            """
            DELETE FROM schedules
            WHERE id = ?
            """,
            (schedule_id,)
        )

        connection.commit()
        flash("Jadwal berhasil dihapus.", "success")

    except sqlite3.Error as error:
        connection.rollback()
        flash(f"Gagal menghapus jadwal: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("schedules"))


# =====================================================
# BOOKING KONSELING - MAHASISWA
# =====================================================

@app.route("/booking", methods=["GET", "POST"])
def booking():

    if session.get("role") not in ["student", "counselor"]:
        return redirect(url_for("login"))

    if request.method == "POST":

        connection = get_db()

        schedule_id = request.form.get("schedule_id")
        category = request.form.get("category")
        description = request.form.get(
            "description", ""
        ).strip()

        # Ambil nomor telepon
        phone_number = request.form.get(
            "phone_number", ""
        ).strip()

        # Validasi data booking
        if (
            not schedule_id
            or not category
            or not description
            or not phone_number
        ):
            connection.close()
            flash("Lengkapi seluruh data booking.", "error")
            return redirect(url_for("booking"))

        # Validasi sederhana nomor telepon
        if not phone_number.replace("+", "").replace("-", "").replace(" ", "").isdigit():
            connection.close()
            flash("Format nomor telepon tidak valid.", "error")
            return redirect(url_for("booking"))

        try:
            connection.execute("BEGIN IMMEDIATE")

            schedule = connection.execute(
                """
                SELECT *
                FROM schedules
                WHERE id = ?
                AND is_active = 1
                AND session_date >= ?
                """,
                (schedule_id, date.today().isoformat())
            ).fetchone()

            if not schedule:
                flash(
                    "Jadwal tidak ditemukan atau sudah tidak tersedia.",
                    "error"
                )
                return redirect(url_for("booking"))

            existing = connection.execute(
                """
                SELECT id
                FROM bookings
                WHERE user_id = ?
                AND schedule_id = ?
                AND status IN ('Menunggu', 'Diproses')
                """,
                (session["user_id"], schedule_id)
            ).fetchone()

            if existing:
                flash(
                    "Kamu sudah memiliki booking aktif pada jadwal ini.",
                    "error"
                )
                return redirect(url_for("my_bookings"))

            current_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM bookings
                WHERE schedule_id = ?
                AND status != 'Dibatalkan'
                """,
                (schedule_id,)
            ).fetchone()[0]

            if current_count >= schedule["capacity"]:
                flash("Maaf, jadwal tersebut sudah penuh.", "error")
                return redirect(
                    url_for(
                        "booking",
                        selected_date=schedule["session_date"]
                    )
                )

            last_queue = connection.execute(
                """
                SELECT MAX(queue_number)
                FROM bookings
                WHERE schedule_id = ?
                """,
                (schedule_id,)
            ).fetchone()[0]

            queue_number = (last_queue or 0) + 1

            # Simpan booking beserta nomor telepon
            connection.execute(
                """
                INSERT INTO bookings (
                    user_id,
                    schedule_id,
                    queue_number,
                    category,
                    description,
                    phone_number,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, 'Menunggu')
                """,
                (
                    session["user_id"],
                    schedule_id,
                    queue_number,
                    category,
                    description,
                    phone_number
                )
            )

            connection.commit()

            flash(
                f"Booking berhasil! Nomor antrean kamu Q-{queue_number:03d}.",
                "success"
            )

            return redirect(url_for("my_bookings"))

        except sqlite3.Error:
            connection.rollback()
            flash(
                "Booking gagal disimpan. Silakan coba kembali.",
                "error"
            )
            return redirect(url_for("booking"))

        finally:
            connection.close()

    selected_date = request.args.get("selected_date", "").strip()
    selected_mode = request.args.get("mode", "").strip()

    today = date.today().isoformat()

    if selected_mode not in ["", "Online", "Offline"]:
        selected_mode = ""

    schedules_data = []

    if selected_date:

        try:
            parsed_date = datetime.strptime(
                selected_date,
                "%Y-%m-%d"
            ).date()

            if parsed_date < date.today():
                flash("Tanggal konseling tidak boleh di masa lalu.", "error")
                selected_date = ""

        except ValueError:
            flash("Format tanggal tidak valid.", "error")
            selected_date = ""

    if selected_date:

        connection = get_db()

        try:
            schedules_data = connection.execute(
                """
                SELECT
                    schedules.*,
                    counselors.full_name AS full_name,
                    counselors.specialization,

                    schedules.capacity - (
                        SELECT COUNT(*)
                        FROM bookings
                        WHERE bookings.schedule_id = schedules.id
                        AND bookings.status != 'Dibatalkan'
                    ) AS remaining

                FROM schedules

                JOIN counselors
                    ON schedules.counselor_id = counselors.id

                WHERE schedules.session_date = ?
                AND schedules.session_date >= ?
                AND schedules.is_active = 1

                AND schedules.capacity > (
                    SELECT COUNT(*)
                    FROM bookings
                    WHERE bookings.schedule_id = schedules.id
                    AND bookings.status != 'Dibatalkan'
                )

                AND (? = '' OR schedules.mode = ?)

                AND counselors.is_active = 1

                ORDER BY
                    schedules.mode,
                    counselors.full_name,
                    schedules.start_time
                """,
                (
                    selected_date,
                    today,
                    selected_mode,
                    selected_mode
                )
            ).fetchall()

        finally:
            connection.close()

    return render_template(
        "booking.html",
        schedules=schedules_data,
        selected_date=selected_date,
        selected_mode=selected_mode,
        today=today
    )



# =====================================================
# JADWAL SAYA - MAHASISWA
# =====================================================

@app.route("/my-bookings")
def my_bookings():

    if not student_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        bookings_data = connection.execute(
            """
            SELECT
                bookings.*,
                schedules.session_date,
                schedules.start_time,
                schedules.end_time,
                schedules.mode,
                counselors.full_name AS counselor_name
            FROM bookings

            JOIN schedules
                ON bookings.schedule_id = schedules.id

            JOIN counselors
                ON schedules.counselor_id = counselors.id

            WHERE bookings.user_id = ?
            AND bookings.status IN ('Menunggu', 'Diproses')

            ORDER BY
                schedules.session_date,
                schedules.start_time
            """,
            (session["user_id"],)
        ).fetchall()
    finally:
        connection.close()

    return render_template(
        "my_bookings.html",
        bookings=bookings_data
    )


# =====================================================
# JADWAL SAYA - KONSELOR
# =====================================================


# =====================================================
# JADWAL SAYA - KONSELOR
# =====================================================

@app.route("/counselor/schedule")
def counselor_schedule():

    if not counselor_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        counselor = connection.execute(
            """
            SELECT counselor_id
            FROM users
            WHERE id = ?
            AND role = 'counselor'
            """,
            (session["user_id"],)
        ).fetchone()

        if not counselor or not counselor["counselor_id"]:
            flash("Data konselor tidak ditemukan.", "error")
            return redirect(url_for("dashboard"))

        counselor_id = counselor["counselor_id"]
        today = date.today().isoformat()

        # RINGKASAN BOOKING HARI INI
        summary = connection.execute(
            """
            SELECT
                COUNT(bookings.id) AS total_patients,

                SUM(
                    CASE WHEN bookings.status = 'Menunggu'
                    THEN 1 ELSE 0 END
                ) AS waiting,

                SUM(
                    CASE WHEN bookings.status = 'Diproses'
                    THEN 1 ELSE 0 END
                ) AS processing,

                SUM(
                    CASE WHEN bookings.status = 'Selesai'
                    THEN 1 ELSE 0 END
                ) AS completed

            FROM schedules

            LEFT JOIN bookings
                ON bookings.schedule_id = schedules.id
                AND bookings.status != 'Dibatalkan'

            WHERE schedules.counselor_id = ?
            AND schedules.session_date = ?
            """,
            (counselor_id, today)
        ).fetchone()

        # JADWAL DAN DATA PASIEN MILIK KONSELOR
        schedules_data = connection.execute(
            """
            SELECT
                schedules.id AS schedule_id,
                schedules.session_date,
                schedules.start_time,
                schedules.end_time,
                schedules.mode,
                schedules.capacity,

                bookings.id AS booking_id,
                bookings.queue_number,
                bookings.category,
                bookings.description,
                bookings.phone_number,
                bookings.status,

                users.full_name AS student_name

            FROM schedules

            LEFT JOIN bookings
                ON bookings.schedule_id = schedules.id
                AND bookings.status != 'Dibatalkan'

            LEFT JOIN users
                ON bookings.user_id = users.id

            WHERE schedules.counselor_id = ?

            ORDER BY
                schedules.session_date,
                schedules.start_time,
                bookings.queue_number
            """,
            (counselor_id,)
        ).fetchall()

    finally:
        connection.close()

    return render_template(
        "counselor_schedule.html",
        schedules=schedules_data,
        summary=summary,
        today=today
    )


# =====================================================
# PEMBATALAN BOOKING
# =====================================================

@app.route(
    "/booking/cancel/<int:booking_id>",
    methods=["POST"]
)
def cancel_booking(booking_id):

    if not student_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        booking_data = connection.execute(
            """
            SELECT *
            FROM bookings
            WHERE id = ?
            AND user_id = ?
            """,
            (booking_id, session["user_id"])
        ).fetchone()

        if not booking_data:
            flash("Booking tidak ditemukan.", "error")
            return redirect(url_for("my_bookings"))

        if booking_data["status"] != "Menunggu":
            flash(
                "Booking yang sudah diproses tidak dapat dibatalkan.",
                "error"
            )
            return redirect(url_for("my_bookings"))

        connection.execute(
            """
            UPDATE bookings
            SET status = 'Dibatalkan'
            WHERE id = ?
            """,
            (booking_id,)
        )

        connection.commit()
        flash("Booking berhasil dibatalkan.", "success")

    except sqlite3.Error as error:
        connection.rollback()
        flash(f"Gagal membatalkan booking: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("my_bookings"))


# =====================================================
# ANTREAN - ADMIN
# =====================================================

@app.route("/admin/queue")
def admin_queue():

    if not admin_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        queue_data = connection.execute(
            """
            SELECT
                bookings.id,
                bookings.queue_number,
                bookings.category,
                bookings.status,
                bookings.created_at,

                users.full_name AS student_name,
                counselors.full_name AS counselor_name,

                schedules.session_date,
                schedules.start_time,
                schedules.end_time,
                schedules.mode

            FROM bookings

            JOIN users
                ON bookings.user_id = users.id

            JOIN schedules
                ON bookings.schedule_id = schedules.id

            JOIN counselors
                ON schedules.counselor_id = counselors.id

            WHERE bookings.status IN ('Menunggu', 'Diproses')

            ORDER BY
                schedules.session_date,
                schedules.start_time,
                bookings.queue_number
            """
        ).fetchall()
    finally:
        connection.close()

    booking_queue = Queue()

    for item in queue_data:
        booking_queue.enqueue(dict(item))

    bookings = booking_queue.get_all()

    return render_template(
        "queue.html",
        bookings=bookings
    )


# =====================================================
# UPDATE STATUS ANTREAN - ADMIN
# =====================================================

@app.route(
    "/admin/queue/update/<int:booking_id>",
    methods=["POST"]
)
def update_queue_status(booking_id):

    if not admin_required():
        return redirect(url_for("login"))

    status = request.form.get("status")

    allowed_status = [
        "Menunggu",
        "Diproses",
        "Selesai",
        "Dibatalkan"
    ]

    if status not in allowed_status:
        flash("Status tidak valid.", "error")
        return redirect(url_for("admin_queue"))

    connection = get_db()

    try:
        booking_data = connection.execute(
            """
            SELECT id
            FROM bookings
            WHERE id = ?
            """,
            (booking_id,)
        ).fetchone()

        if not booking_data:
            flash("Data antrean tidak ditemukan.", "error")
            return redirect(url_for("admin_queue"))

        connection.execute(
            """
            UPDATE bookings
            SET status = ?
            WHERE id = ?
            """,
            (status, booking_id)
        )

        connection.commit()
        flash("Status antrean berhasil diperbarui.", "success")

    except sqlite3.Error as error:
        connection.rollback()
        flash(f"Gagal memperbarui status: {error}", "error")

    finally:
        connection.close()

    return redirect(url_for("admin_queue"))


# =====================================================
# RIWAYAT BOOKING - MAHASISWA
# =====================================================

@app.route("/history")
def history():

    if not student_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        history_data = connection.execute(
            """
            SELECT
                bookings.*,
                schedules.session_date,
                schedules.start_time,
                schedules.end_time,
                schedules.mode,
                counselors.full_name AS counselor_name

            FROM bookings

            JOIN schedules
                ON bookings.schedule_id = schedules.id

            JOIN counselors
                ON schedules.counselor_id = counselors.id

            WHERE bookings.user_id = ?
            AND bookings.status IN ('Selesai', 'Dibatalkan')

            ORDER BY bookings.id DESC
            """,
            (session["user_id"],)
        ).fetchall()
    finally:
        connection.close()

    return render_template(
        "history.html",
        bookings=history_data
    )


# =====================================================
# PROFIL
# =====================================================

@app.route("/profile", methods=["GET", "POST"])
def profile():

    if not login_required():
        return redirect(url_for("login"))

    connection = get_db()

    try:
        if request.method == "POST":

            full_name = request.form.get(
                "full_name",
                ""
            ).strip()

            if not full_name:
                flash("Nama lengkap tidak boleh kosong.", "error")
                return redirect(url_for("profile"))

            connection.execute(
                """
                UPDATE users
                SET full_name = ?
                WHERE id = ?
                """,
                (full_name, session["user_id"])
            )

            # Jika akun konselor, sinkronkan nama ke tabel counselors
            if session.get("role") == "counselor":

                connection.execute(
                    """
                    UPDATE counselors
                    SET full_name = ?
                    WHERE id = (
                        SELECT counselor_id
                        FROM users
                        WHERE id = ?
                    )
                    """,
                    (full_name, session["user_id"])
                )

            connection.commit()

            session["full_name"] = full_name

            flash("Profil berhasil diperbarui.", "success")

            return redirect(url_for("profile"))

        user = connection.execute(
            """
            SELECT id, username, full_name, role, counselor_id
            FROM users
            WHERE id = ?
            """,
            (session["user_id"],)
        ).fetchone()

    finally:
        connection.close()

    if not user:

        session.clear()

        flash(
            "Akun tidak ditemukan. Silakan login kembali.",
            "error"
        )

        return redirect(url_for("login"))

    return render_template(
        "profile.html",
        user=user
    )


# =====================================================
# RUN APPLICATION
# =====================================================

if __name__ == "__main__":
    init_db()

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True,
        use_reloader=False
    )
