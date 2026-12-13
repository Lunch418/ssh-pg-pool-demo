"""Пул соединений к PostgreSQL через SSH-бастион.

Две идеи, ради которых всё и затевалось:

1. Туннель до бастиона поднимается ОДИН раз и живёт. Соединения с базой
   переиспользуются, а не создаются заново на каждый запрос - рукопожатия
   SSH и PostgreSQL дорогие, и платить за них на каждый SELECT не надо.

2. Соединению из пула нельзя верить на слово. Перед выдачей оно быстро
   проверяется, и если мёртвое (бастион моргнул, база прибила сессию по
   таймауту) - молча пересоздаётся. Пользователь разрыва не видит.

Это учебный пример к статье, а не продакшн-библиотека. Намеренно просто:
один файл, стандартная очередь, никакой магии. Берите идеи, а не копируйте
в прод как есть.
"""

import contextlib
import queue
import threading

import psycopg2
import sshtunnel


class SSHPgPool:
    def __init__(
        self,
        *,
        ssh_host,
        ssh_port=22,
        ssh_user,
        ssh_pkey=None,
        ssh_password=None,
        db_host="127.0.0.1",
        db_port=5432,
        db_name,
        db_user,
        db_password,
        size=4,
        ssh_keepalive=15.0,
    ):
        self._size = size
        self._db = dict(dbname=db_name, user=db_user, password=db_password)
        self._lock = threading.Lock()
        self._conns = []
        self._free = queue.Queue()

        # Один туннель на весь пул. set_keepalive не даёт бастиону
        # закрыть сессию за простой.
        self._tunnel = sshtunnel.SSHTunnelForwarder(
            (ssh_host, ssh_port),
            ssh_username=ssh_user,
            ssh_pkey=ssh_pkey,
            ssh_password=ssh_password,
            remote_bind_address=(db_host, db_port),
            set_keepalive=ssh_keepalive,
        )
        self._tunnel.start()

        for _ in range(size):
            conn = self._connect()
            self._conns.append(conn)
            self._free.put(conn)

    def _connect(self):
        # Локальный конец туннеля. keepalives_* - чтобы и TCP-соединение
        # с базой не убивали за простой.
        return psycopg2.connect(
            host="127.0.0.1",
            port=self._tunnel.local_bind_port,
            connect_timeout=10,
            keepalives=1,
            keepalives_idle=30,
            keepalives_interval=10,
            keepalives_count=3,
            **self._db,
        )

    @staticmethod
    def _alive(conn):
        """Дешёвая проверка: живо ли соединение. Если нет - вернём False,
        и вызывающий заменит его на новое."""
        if conn is None or conn.closed:
            return False
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            conn.rollback()
            return True
        except psycopg2.Error:
            with contextlib.suppress(Exception):
                conn.close()
            return False

    @contextlib.contextmanager
    def connection(self, timeout=10.0):
        """Взять соединение из пула. Битое тихо пересоздаётся - и перед
        выдачей, и при возврате, чтобы в пуле не оседали трупы."""
        conn = self._free.get(timeout=timeout)
        if not self._alive(conn):
            conn = self._replace(conn)
        try:
            yield conn
        finally:
            if not self._alive(conn):
                conn = self._replace(conn)
            self._free.put(conn)

    def _replace(self, old):
        fresh = self._connect()
        with self._lock:
            try:
                self._conns.remove(old)
            except ValueError:
                pass
            self._conns.append(fresh)
        return fresh

    def close(self):
        with self._lock:
            for conn in self._conns:
                with contextlib.suppress(Exception):
                    conn.close()
            self._conns.clear()
        if self._tunnel.is_active:
            self._tunnel.stop()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
