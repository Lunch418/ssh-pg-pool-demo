"""Пример: читаем из PostgreSQL через SSH-бастион, используя пул.

Параметры берутся из переменных окружения, чтобы не хардкодить.
Для локального стенда см. demo/README.md - там docker compose поднимает
PostgreSQL и бастион одной командой.
"""

import os
import time

from ssh_pg_pool import SSHPgPool


def env(name, default=None):
    v = os.environ.get(name, default)
    if v is None:
        raise SystemExit(f"не задана переменная окружения {name}")
    return v


def main():
    pool = SSHPgPool(
        ssh_host=env("SSH_HOST"),
        ssh_port=int(env("SSH_PORT", "22")),
        ssh_user=env("SSH_USER"),
        ssh_pkey=env("SSH_PKEY"),
        db_host=env("DB_HOST", "127.0.0.1"),
        db_port=int(env("DB_PORT", "5432")),
        db_name=env("DB_NAME"),
        db_user=env("DB_USER"),
        db_password=env("DB_PASSWORD"),
        size=4,
    )

    with pool:
        # Первый запрос платит за рукопожатия, следующие - почти бесплатные.
        for i in range(5):
            t = time.perf_counter()
            with pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT count(*) FROM demo_rows")
                    n = cur.fetchone()[0]
            ms = (time.perf_counter() - t) * 1000
            print(f"запрос {i + 1}: строк={n}, {ms:.1f} мс")

        # Смоделируем разрыв: прибьём все сессии в базе и убедимся, что
        # следующий запрос всё равно отработает - пул заменит трупы сам.
        print("\nрвём все соединения в базе...")
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND pid <> pg_backend_pid()"
                )
            conn.rollback()

        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM demo_rows")
                n = cur.fetchone()[0]
        print(f"после разрыва запрос прошёл: строк={n}")


if __name__ == "__main__":
    main()
