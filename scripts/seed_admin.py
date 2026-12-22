"""Interactive helper to initialize the database and create an Administrator account.

No default password is stored anywhere in the repository.
"""

import getpass
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app  # noqa: E402
from app.ai.settings_service import ensure_default_providers  # noqa: E402
from app.auth.service import ROLE_ADMIN, create_user  # noqa: E402
from app.db import init_db, transaction  # noqa: E402


def main() -> int:
    app = create_app()
    with app.app_context():
        init_db()
        username = input("Admin username: ").strip()
        password = getpass.getpass("Admin password (min 8 chars): ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords do not match.")
            return 1

        try:
            with transaction() as conn:
                create_user(
                    conn,
                    username=username,
                    password=password,
                    role=ROLE_ADMIN,
                    min_password_length=int(app.config["MIN_PASSWORD_LENGTH"]),
                    actor_id=None,
                )
                ensure_default_providers(conn, app.config)
        except Exception as exc:  # noqa: BLE001
            print(f"Could not create admin user: {exc}")
            return 1

        if not (app.config.get("AI_ENCRYPTION_KEY") or "").strip():
            print(
                "Note: AI_ENCRYPTION_KEY is not set in .env yet. Set it before saving "
                "API keys in /admin/ai-settings."
            )

        print(f"Administrator account '{username}' created.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
