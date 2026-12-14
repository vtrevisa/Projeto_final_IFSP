#!/usr/bin/env bash
set -e

# Garante que as dependências sejam instaladas no ambiente do build
python -m pip install --no-cache-dir -r requirements.txt

python manage.py collectstatic --noinput
python manage.py migrate --noinput
