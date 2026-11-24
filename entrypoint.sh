#!/bin/bash
set -e

echo "Waiting for MySQL..."
while ! python -c "import MySQLdb; MySQLdb.connect(host='$DATABASE_HOST', user='$DATABASE_USER', passwd='$DATABASE_PASSWORD', port=int('$DATABASE_PORT'))" 2>/dev/null; do
  sleep 1
done
echo "MySQL is ready!"

python manage.py migrate --noinput
# Automatic legacy data seeding disabled for commercial edition.
# Run manually if explicitly required in evaluation mode:
# python manage.py seed_commercial_demo --confirm-commercial-demo

exec python manage.py runserver 0.0.0.0:8000
