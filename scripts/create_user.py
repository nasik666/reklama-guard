"""Создать пользователя кабинета (начальник или инспектор).

    python scripts/create_user.py --username admin --full-name "Начальник отдела" --role chief
    python scripts/create_user.py --username ivan --full-name "Иван Петров" --role inspector

Пароль спрашивается в терминале (не попадает в историю команд). База: REKLAMA_DB или data/reklama.db.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reklama.store import Store  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", required=True)
    ap.add_argument("--full-name", required=True)
    ap.add_argument("--role", choices=["chief", "inspector"], default="inspector")
    ap.add_argument("--db", default=None)
    a = ap.parse_args()
    pw = getpass.getpass("Пароль (не меньше 8 символов): ")
    if pw != getpass.getpass("Повторите пароль: "):
        sys.exit("пароли не совпадают")
    try:
        u = Store(a.db).create_user(a.username, a.full_name, a.role, pw, actor="cli")
    except ValueError as e:
        sys.exit(str(e))
    print(f"создан: {u['username']} ({u['role']})")


if __name__ == "__main__":
    main()
