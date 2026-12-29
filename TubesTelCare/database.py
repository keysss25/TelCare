
import sqlite3
from werkzeug.security import generate_password_hash
from datetime import date, datetime, timedelta


DATABASE = "telcare.db"


# =====================================================
# DATABASE CONNECTION
# =====================================================

def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# =====================================================
# COUNSELOR SEED DATA
# =====================================================

COUNSELORS = [
    ("Nafisha Khayla, S.Psi., M.Psi.", "Akademik dan Stres"),
    ("Raihana Nisyapuri Ardaniswari, S.Psi., M.Psi.", "Keluarga dan Relasi"),
    ("Naufalia Nafisa, S.Psi., M.Psi.", "Pengembangan Diri"),
    ("Adelia Putri, S.Psi., M.Psi.", "Karier dan Masa Depan"),
    ("Dinda Maharani, S.Psi., M.Psi.", "Akademik dan Stres"),
    ("Alya Rahmadani, S.Psi., M.Psi.", "Keluarga dan Relasi"),
    ("Farhan Akbar, S.Psi., M.Psi.", "Pengembangan Diri"),
    ("Rizky Pratama, S.Psi., M.Psi.", "Karier dan Masa Depan"),
    ("Nadia Safitri, S.Psi., M.Psi.", "Akademik dan Stres"),
    ("Fajar Ramadhan, S.Psi., M.Psi.", "Keluarga dan Relasi"),
    ("Intan Permata, S.Psi., M.Psi.", "Pengembangan Diri"),
    ("Daffa Alfarizi, S.Psi., M.Psi.", "Karier dan Masa Depan"),
    ("Citra Lestari, S.Psi., M.Psi.", "Akademik dan Stres"),
    ("Bagas Mahendra, S.Psi., M.Psi.", "Keluarga dan Relasi"),
    ("Zahra Aulia, S.Psi., M.Psi.", "Pengembangan Diri"),
]


# =====================================================
# AUTOMATIC SCHEDULE GENERATION
# =====================================================
def generate_auto_schedules(connection):
    existing_schedule_count = connection.execute("""
        SELECT COUNT(*) AS total FROM schedules
    """).fetchone()["total"]

    if existing_schedule_count > 0:
        return

    counselors = connection.execute("""
        SELECT id
        FROM counselors
        WHERE is_active = 1
        ORDER BY id ASC
    """).fetchall()

    if len(counselors) < 2:
        return

    start_date = date(2027, 1, 4)

    online_slots = [
        ("09:00", "10:00"),
        ("10:00", "11:00"),
        ("11:00", "12:00"),
    ]

    offline_slots = [
        ("09:00", "10:00"),
        ("10:00", "11:00"),
        ("11:00", "12:00"),
        ("13:00", "14:00"),
    ]

    for day in range(30):

        current_date = start_date + timedelta(days=day)
        date_string = current_date.strftime("%Y-%m-%d")

        online_counselor = counselors[day % len(counselors)]

        offline_counselor = counselors[
            (day + 1) % len(counselors)
        ]

        # ONLINE SCHEDULE
        for start_time, end_time in online_slots:

            existing = connection.execute("""
                SELECT id
                FROM schedules
                WHERE counselor_id = ?
                AND session_date = ?
                AND start_time = ?
                AND end_time = ?
                AND mode = 'Online'
            """, (
                online_counselor["id"],
                date_string,
                start_time,
                end_time
            )).fetchone()

            if not existing:
                connection.execute("""
                    INSERT INTO schedules (
                        counselor_id,
                        session_date,
                        start_time,
                        end_time,
                        mode,
                        capacity,
                        is_active
                    )
                    VALUES (?, ?, ?, ?, 'Online', 1, 1)
                """, (
                    online_counselor["id"],
                    date_string,
                    start_time,
                    end_time
                ))

        # OFFLINE SCHEDULE
        for start_time, end_time in offline_slots:

            existing = connection.execute("""
                SELECT id
                FROM schedules
                WHERE counselor_id = ?
                AND session_date = ?
                AND start_time = ?
                AND end_time = ?
                AND mode = 'Offline'
            """, (
                offline_counselor["id"],
                date_string,
                start_time,
                end_time
            )).fetchone()

            if not existing:
                connection.execute("""
                    INSERT INTO schedules (
                        counselor_id,
                        session_date,
                        start_time,
                        end_time,
                        mode,
                        capacity,
                        is_active
                    )
                    VALUES (?, ?, ?, ?, 'Offline', 1, 1)
                """, (
                    offline_counselor["id"],
                    date_string,
                    start_time,
                    end_time
                ))

    connection.commit()


# =====================================================
# DATABASE INITIALIZATION
# =====================================================

def init_db():

    connection = get_db()
    cursor = connection.cursor()

    # USERS
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student',
            counselor_id INTEGER REFERENCES counselors(id)
        )
    """)

    # COUNSELORS
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS counselors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            specialization TEXT NOT NULL,
            bio TEXT,
            is_active INTEGER DEFAULT 1
        )
    """)

    # SCHEDULES
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            counselor_id INTEGER NOT NULL,
            session_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            mode TEXT NOT NULL,
            capacity INTEGER DEFAULT 3,
            is_active INTEGER DEFAULT 1,
            FOREIGN KEY (counselor_id)
                REFERENCES counselors(id)
        )
    """)

    # BOOKINGS
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            schedule_id INTEGER NOT NULL,
            queue_number INTEGER NOT NULL,
            category TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'Menunggu',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (user_id)
                REFERENCES users(id),

            FOREIGN KEY (schedule_id)
                REFERENCES schedules(id),

            UNIQUE(schedule_id, queue_number)
        )
    """)

        # Tambahkan kolom phone_number jika belum tersedia
    cursor.execute("PRAGMA table_info(bookings)")
    columns = [column["name"] for column in cursor.fetchall()]

    if "phone_number" not in columns:
        cursor.execute("""
            ALTER TABLE bookings
            ADD COLUMN phone_number TEXT
        """)
    # =================================================
    # MIGRATION FOR EXISTING DATABASE
    # =================================================

    cursor.execute("PRAGMA table_info(users)")
    user_columns = [
        column["name"]
        for column in cursor.fetchall()
    ]

    if "counselor_id" not in user_columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN counselor_id INTEGER REFERENCES counselors(id)
        """)

    # One counselor can only have one login account
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_counselor_id
        ON users(counselor_id)
        WHERE counselor_id IS NOT NULL
    """)

    # =================================================
    # SEED ADMIN AND STUDENT
    # =================================================

    cursor.execute("""
        INSERT OR IGNORE INTO users (
            username,
            password,
            full_name,
            role
        )
        VALUES (?, ?, ?, ?)
    """, (
        "mahasiswa",
        generate_password_hash("telcare123"),
        "Mahasiswa TEL-U",
        "student"
    ))

    cursor.execute("""
        INSERT OR IGNORE INTO users (
            username,
            password,
            full_name,
            role
        )
        VALUES (?, ?, ?, ?)
    """, (
        "admin",
        generate_password_hash("admin123"),
        "Administrator TEL-CARE",
        "admin"
    ))

    # =================================================
    # SEED COUNSELORS
    # =================================================

    counselor_count = cursor.execute("""
        SELECT COUNT(*) AS total
        FROM counselors
    """).fetchone()["total"]

    if counselor_count == 0:

        for full_name, specialization in COUNSELORS:

            cursor.execute("""
                INSERT INTO counselors (
                    full_name,
                    specialization,
                    bio,
                    is_active
                )
                VALUES (?, ?, ?, 1)
            """, (
                full_name,
                specialization,
                "Konselor TEL-CARE yang siap membantu mahasiswa."
            ))

    connection.commit()

    # Generate initial schedules without replacing existing ones
    generate_auto_schedules(connection)

    connection.close()


# =====================================================
# BOOKING HELPERS
# =====================================================

def get_booking_count(connection, schedule_id):

    result = connection.execute("""
        SELECT COUNT(*) AS total
        FROM bookings
        WHERE schedule_id = ?
        AND status IN ('Menunggu', 'Diproses', 'Selesai')
    """, (schedule_id,)).fetchone()

    return result["total"]


def get_remaining_capacity(connection, schedule_id):

    schedule = connection.execute("""
        SELECT capacity
        FROM schedules
        WHERE id = ?
    """, (schedule_id,)).fetchone()

    if not schedule:
        return 0

    total_bookings = get_booking_count(
        connection,
        schedule_id
    )

    return max(0, schedule["capacity"] - total_bookings)


def get_next_queue_number(connection, schedule_id):

    result = connection.execute("""
        SELECT MAX(queue_number) AS last_number
        FROM bookings
        WHERE schedule_id = ?
    """, (schedule_id,)).fetchone()

    if result["last_number"] is None:
        return 1

    return result["last_number"] + 1
