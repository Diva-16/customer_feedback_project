import re
from getpass import getpass

from werkzeug.security import generate_password_hash
from db import get_connection


def main():
    print("\nPulseFeedback — Configure an administrator account\n")
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT admin_id, name, role, admin_email FROM ADMIN ORDER BY admin_id")
        admins = cur.fetchall()

    if not admins:
        print("No administrator rows exist in the ADMIN table. Add an admin row in SSMS first.")
        return

    print("Existing administrator records:")
    for row in admins:
        print(f"  ID {row[0]} | {row[1]} | {row[2]} | Email: {row[3] or 'Not configured'}")

    try:
        admin_id = int(input("\nEnter the Admin ID to configure: ").strip())
    except ValueError:
        print("Admin ID must be a number.")
        return

    email = input("Administrator email: ").strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        print("Enter a valid email address.")
        return

    password = getpass("Create administrator password (minimum 8 characters): ")
    confirm = getpass("Confirm password: ")
    if len(password) < 8:
        print("Password must contain at least 8 characters.")
        return
    if password != confirm:
        print("Passwords do not match.")
        return

    password_hash = generate_password_hash(password)
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE ADMIN SET admin_email = ?, password_hash = ? WHERE admin_id = ?",
            email, password_hash, admin_id
        )
        if cur.rowcount != 1:
            conn.rollback()
            print("No administrator with that ID was found. Nothing was changed.")
            return
        conn.commit()

    print("\nAdministrator login configured successfully.")
    print("You can now select Administrator on the PulseFeedback login page.")


if __name__ == "__main__":
    main()
