#!/usr/bin/env bash
# Поднимает стенд (PostgreSQL + бастион) и гоняет example.py через пул.
# Проверяется за минуту, без интернета у базы и без ручной настройки.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd .. && pwd)"

# 1. Ключ для входа на бастион (создаётся один раз, в git не попадает)
mkdir -p .ssh
if [ ! -f .ssh/id_demo ]; then
  ssh-keygen -t ed25519 -N '' -f .ssh/id_demo -C demo >/dev/null
  echo "создан ключ demo/.ssh/id_demo"
fi

# 2. Стенд
docker compose up -d --build
echo "ждём базу и бастион..."
until docker compose exec -T db pg_isready -U demo -d demo >/dev/null 2>&1; do sleep 1; done
sleep 3  # бастиону нужно время завести пользователя

# 3. Зависимости примера в отдельном venv
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r "$ROOT/requirements.txt"
fi

# 4. Запуск
SSH_HOST=127.0.0.1 SSH_PORT=2222 SSH_USER=demo SSH_PKEY="$PWD/.ssh/id_demo" \
DB_HOST=db DB_PORT=5432 DB_NAME=demo DB_USER=demo DB_PASSWORD=demo \
  .venv/bin/python "$ROOT/example.py"

echo
echo "остановить стенд: docker compose -f $PWD/docker-compose.yml down"
