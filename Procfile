release: python manage.py migrate --noinput && python manage.py seed_data
web: gunicorn career_counseling.wsgi:application --bind 0.0.0.0:$PORT --workers 3 --timeout 60
