import os
import pyodbc
from dotenv import load_dotenv

load_dotenv()


class DatabaseConnectionError(Exception):
    """Friendly database connection error."""
    pass


def _truthy(value):
    return str(value or "").strip().lower() in {
        "1", "true", "yes", "y", "on"
    }


def _available_drivers():
    try:
        return pyodbc.drivers()
    except Exception:
        return []


def _pick_driver(configured):
    drivers = _available_drivers()

    # Use the driver specified in .env if it is installed.
    if configured and configured in drivers:
        return configured

    # Prefer Driver 17 because we already confirmed it works.
    if "ODBC Driver 17 for SQL Server" in drivers:
        return "ODBC Driver 17 for SQL Server"

    # Fall back to Driver 18 if Driver 17 is unavailable.
    if "ODBC Driver 18 for SQL Server" in drivers:
        return "ODBC Driver 18 for SQL Server"

    return configured or "ODBC Driver 17 for SQL Server"


def get_connection():

    server = os.getenv("DB_SERVER", "").strip()
    database = os.getenv("DB_NAME", "CustomerFeedbackDB").strip()
    configured_driver = os.getenv("DB_DRIVER", "").strip()

    driver = _pick_driver(configured_driver)

    if not server:
        raise DatabaseConnectionError(
            "DB_SERVER is missing in .env."
        )

    if not database:
        raise DatabaseConnectionError(
            "DB_NAME is missing in .env."
        )

    connection_parts = [
        f"DRIVER={{{driver}}}",
        f"SERVER={server}",
        f"DATABASE={database}",
    ]

    # Windows Authentication
    if _truthy(os.getenv("DB_TRUSTED_CONNECTION", "yes")):

        connection_parts.append("Trusted_Connection=yes")

    # SQL Server Authentication
    else:

        username = os.getenv("DB_USER", "").strip()
        password = os.getenv("DB_PASSWORD", "")

        if not username or not password:
            raise DatabaseConnectionError(
                "SQL Server Authentication is enabled, "
                "but DB_USER or DB_PASSWORD is missing in .env."
            )

        connection_parts.extend([
            f"UID={username}",
            f"PWD={password}"
        ])

    # Encryption
    encrypt = _truthy(os.getenv("DB_ENCRYPT", "no"))

    connection_parts.append(
        f"Encrypt={'yes' if encrypt else 'no'}"
    )

    # Required for the local SQL Express certificate.
    connection_parts.append(
        "TrustServerCertificate=yes"
    )

    # Connection timeout
    timeout = os.getenv("DB_TIMEOUT", "10")

    connection_parts.append(
        f"Connection Timeout={timeout}"
    )

    connection_string = ";".join(connection_parts) + ";"

    try:

        return pyodbc.connect(
            connection_string
        )

    except pyodbc.InterfaceError as exc:

        drivers = ", ".join(
            _available_drivers()
        ) or "No SQL Server ODBC drivers detected"

        raise DatabaseConnectionError(
            f"ODBC connection failed.\n\n"
            f"Actual ODBC error:\n{str(exc)}\n\n"
            f"Selected Driver: {driver}\n"
            f"Installed Drivers: {drivers}"
        ) from exc

    except pyodbc.OperationalError as exc:

        message = str(exc)
        lower_message = message.lower()

        if "login failed" in lower_message:

            friendly = (
                "SQL Server login failed. "
                "Verify DB_USER and DB_PASSWORD."
            )

        elif "cannot open database" in lower_message:

            friendly = (
                f"SQL Server could not open database "
                f"'{database}'. Verify that the database exists "
                f"and the login has access."
            )

        elif (
            "server was not found" in lower_message
            or "error: 26" in lower_message
            or "error locating server" in lower_message
        ):

            friendly = (
                f"SQL Server instance '{server}' could not be found. "
                f"Verify the instance name and that SQL Server Express "
                f"is running."
            )

        else:

            friendly = (
                f"SQL Server rejected the connection.\n\n"
                f"Actual error:\n{message}"
            )

        raise DatabaseConnectionError(
            friendly
        ) from exc

    except pyodbc.Error as exc:

        raise DatabaseConnectionError(
            f"Could not connect to SQL Server.\n\n"
            f"Actual error:\n{str(exc)}"
        ) from exc