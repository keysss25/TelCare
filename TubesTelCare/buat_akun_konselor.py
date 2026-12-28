
import sqlite3
from werkzeug.security import generate_password_hash

DATABASE = "telcare.db"


def main():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("BEGIN IMMEDIATE")

        counselors = connection.execute("""
            SELECT id, full_name
            FROM counselors
            WHERE is_active = 1
            ORDER BY id
        """).fetchall()

        created = 0
        updated = 0

        for counselor in counselors:
            counselor_id = counselor["id"]
            full_name = counselor["full_name"]

            # Username dan password berdasarkan nama depan
            first_name = full_name.split()[0].lower()
            username = first_name
            password = first_name + "123"

            account = connection.execute("""
                SELECT id, username
                FROM users
                WHERE counselor_id = ?
            """, (counselor_id,)).fetchone()

            if account:
                # Perbarui akun yang sudah ada
                connection.execute("""
                    UPDATE users
                    SET password = ?,
                        full_name = ?,
                        role = 'counselor'
                    WHERE id = ?
                """, (
                    generate_password_hash(password),
                    full_name,
                    account["id"]
                ))

                username = account["username"]
                updated += 1

                print(f"DIUPDATE: {username} | {password}")

            else:
                # Pastikan username belum digunakan
                suffix = 1
                while connection.execute("""
                    SELECT id FROM users WHERE username = ?
                """, (username,)).fetchone():
                    suffix += 1
                    username = f"{first_name}{suffix}"

                connection.execute("""
                    INSERT INTO users (
                        username,
                        password,
                        full_name,
                        role,
                        counselor_id
                    )
                    VALUES (?, ?, ?, 'counselor', ?)
                """, (
                    username,
                    generate_password_hash(password),
                    full_name,
                    counselor_id
                ))

                created += 1

                print(f"DIBUAT: {username} | {password}")

        connection.commit()

        total = connection.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE role = 'counselor'
        """).fetchone()[0]

        print("\n================================")
        print("PROSES SELESAI")
        print("Akun baru     :", created)
        print("Akun diupdate :", updated)
        print("Total akun    :", total)
        print("================================")

    except Exception as error:
        connection.rollback()
        print("GAGAL:", error)

    finally:
        connection.close()


if __name__ == "__main__":
    main()
