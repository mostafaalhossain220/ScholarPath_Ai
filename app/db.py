
import sqlite3

import click
from flask import current_app, g


def get_db():
    """Open a database connection and reuse it during the request."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    """Close the database connection."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def migrate_opportunities_type(db):
    """
    Update the opportunities table CHECK constraint to support
    the new opportunity types without deleting existing records.
    """

    table = db.execute(
        """
        SELECT name FROM sqlite_master
        WHERE type = 'table' AND name = 'opportunities'
        """
    ).fetchone()

    if table is None:
        return

    table_info = db.execute(
        """
        SELECT sql FROM sqlite_master
        WHERE type = 'table' AND name = 'opportunities'
        """
    ).fetchone()

    if "'admission'" in (table_info["sql"] or ""):
        return

    print("Migrating opportunities table...")

    db.commit()
    db.execute("PRAGMA foreign_keys = OFF")

    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DROP TABLE IF EXISTS opportunities_new")

        db.execute(
            """
            CREATE TABLE opportunities_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                provider TEXT NOT NULL,
                type TEXT NOT NULL CHECK (
                    type IN (
                        'scholarship',
                        'phd',
                        'masters',
                        'admission',
                        'admission_and_scholarship'
                    )
                ),
                degree_level TEXT NOT NULL
                    CHECK (degree_level IN ('masters', 'phd')),
                field TEXT,
                country TEXT,
                funding TEXT,
                min_cgpa REAL,
                min_ielts REAL,
                deadline TEXT,
                description TEXT,
                requirements_text TEXT,
                source_url TEXT NOT NULL,
                last_checked TEXT
            )
            """
        )

        db.execute(
            """
            INSERT INTO opportunities_new (
                id, title, provider, type, degree_level, field,
                country, funding, min_cgpa, min_ielts, deadline,
                description, requirements_text, source_url, last_checked
            )
            SELECT
                id, title, provider, type, degree_level, field,
                country, funding, min_cgpa, min_ielts, deadline,
                description, requirements_text, source_url, last_checked
            FROM opportunities
            """
        )

        db.execute("DROP TABLE opportunities")
        db.execute(
            "ALTER TABLE opportunities_new RENAME TO opportunities"
        )

        db.commit()
        print("Opportunities table migration successful.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.execute("PRAGMA foreign_keys = ON")


# Columns added after the first release.
ADDED_COLUMNS = (
    ("users", "role", "TEXT NOT NULL DEFAULT 'student'"),
    ("profiles", "current_degree", "TEXT"),
    ("profiles", "graduation_status", "TEXT"),
    ("profiles", "language_test_status", "TEXT"),
    ("saved_opportunities", "tracking", "INTEGER NOT NULL DEFAULT 1"),
    ("saved_opportunities", "tracking_since", "TEXT"),
    ("alert_preferences", "frequency", "TEXT NOT NULL DEFAULT 'each_check'"),
    ("alert_preferences", "last_digest_at", "TEXT"),
)


def add_missing_columns(db):
    """Add newer columns without deleting existing records."""

    for table, column, definition in ADDED_COLUMNS:
        existing = {
            row[1]
            for row in db.execute(f"PRAGMA table_info({table})")
        }

        if column not in existing:
            db.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
            )
            print(f"Added column: {table}.{column}")

    db.commit()


def init_db():
    """Run migrations and initialize all database tables."""

    db = get_db()

    migrate_opportunities_type(db)

    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))

    add_missing_columns(db)

    violations = db.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if violations:
        raise RuntimeError(
            f"Database foreign key violations found: {violations}"
        )


@click.command("init-db")
def init_db_command():
    """Initialize and migrate the database."""

    init_db()
    click.echo("Database initialized successfully.")


@click.command("make-admin")
@click.argument("email")
def make_admin_command(email):
    """Promote an existing account to administrator."""

    db = get_db()

    user = db.execute(
        """
        SELECT id, name, email, role
        FROM users
        WHERE lower(email) = lower(?)
        """,
        (email.strip(),),
    ).fetchone()

    if user is None:
        click.echo("Error: No account found with that email.")
        return

    if user["role"] == "admin":
        click.echo("This account is already an admin.")
        return

    click.echo(f"Account: {user['name']} ({user['email']})")

    if not click.confirm("Promote this account to admin?"):
        click.echo("Cancelled.")
        return

    db.execute(
        "UPDATE users SET role = 'admin' WHERE id = ?",
        (user["id"],),
    )
    db.commit()

    click.echo("Admin role assigned successfully.")


def init_app(app):
    """Register database functions and CLI commands."""

    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(make_admin_command)
