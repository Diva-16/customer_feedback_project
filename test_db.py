import pyodbc
from dotenv import load_dotenv
import os

load_dotenv()

server = os.getenv("DB_SERVER")
database = os.getenv("DB_NAME")
driver = os.getenv("DB_DRIVER")

connection_string = (
    f"DRIVER={{{driver}}};"
    f"SERVER={server};"
    f"DATABASE={database};"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

print("SERVER:", server)
print("DATABASE:", database)
print("DRIVER:", driver)

try:
    conn = pyodbc.connect(connection_string, timeout=10)

    print("\nDatabase connection successful!")

    cursor = conn.cursor()

    cursor.execute("SELECT DB_NAME()")
    print("Connected database:", cursor.fetchone()[0])

    cursor.execute("SELECT COUNT(*) FROM CUSTOMER")
    print("Customers:", cursor.fetchone()[0])

    cursor.close()
    conn.close()

except pyodbc.Error as e:
    print("\nCONNECTION FAILED")
    print(e)