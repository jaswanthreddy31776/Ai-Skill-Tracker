"""Production entry point:  gunicorn -w 1 --threads 4 -b 0.0.0.0:$PORT wsgi:application
Keep ONE worker: the reminder scheduler runs inside it and SQLite is a single-file database."""
from app import create_app

application = create_app()
