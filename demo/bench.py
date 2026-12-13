"""Замер: туннель на каждый запрос против пула.

Числа зависят от стенда (здесь бастион и база локально в docker, так что
разница скромнее, чем на бастионе за сетью), но порядок виден.
"""

import os
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import psycopg2
import sshtunnel

from ssh_pg_pool import SSHPgPool


def env(name, default=None):
    v = os.environ.get(name, default)
    if v is None:
        raise SystemExit(f"не задана переменная окружения {name}")
    return v


SSH = dict(ssh_host=env("SSH_HOST"), ssh_port=int(env("SSH_PORT", "22")),
           ssh_user=env("SSH_USER"), ssh_pkey=env("SSH_PKEY"))
DB = dict(db_host=env("DB_HOST", "127.0.0.1"), db_port=int(env("DB_PORT", "5432")),
          db_name=env("DB_NAME"), db_user=env("DB_USER"), db_password=env("DB_PASSWORD"))
N = 8


def query(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT 1")
        cur.fetchone()
    conn.rollback()


def per_request():
    t = time.perf_counter()
    with sshtunnel.SSHTunnelForwarder(
        (SSH["ssh_host"], SSH["ssh_port"]), ssh_username=SSH["ssh_user"],
        ssh_pkey=SSH["ssh_pkey"],
        remote_bind_address=(DB["db_host"], DB["db_port"]),
    ) as tun:
        conn = psycopg2.connect(host="127.0.0.1", port=tun.local_bind_port,
                                dbname=DB["db_name"], user=DB["db_user"],
                                password=DB["db_password"], connect_timeout=10)
        query(conn)
        conn.close()
    return (time.perf_counter() - t) * 1000


def main():
    print("Туннель на каждый запрос (полный цикл каждый раз):")
    a = [per_request() for _ in range(N)]
    print(f"  медиана {statistics.median(a):.0f} мс, худший {max(a):.0f} мс")

    pool = SSHPgPool(**SSH, **DB, size=4)
    with pool:
        def one():
            t = time.perf_counter()
            with pool.connection() as conn:
                query(conn)
            return (time.perf_counter() - t) * 1000
        b = [one() for _ in range(N)]
    print("Пул (туннель поднят один раз на старте):")
    print(f"  медиана {statistics.median(b):.1f} мс, худший {max(b):.1f} мс")

    print(f"\nПул быстрее примерно в {statistics.median(a)/statistics.median(b):.0f} раз на этом стенде.")


if __name__ == "__main__":
    main()
