import os
from dotenv import load_dotenv

load_dotenv()

from app import app

# Gunicorn picks up 'app' automatically when you run:
#   gunicorn wsgi:app -b 0.0.0.0:5000 --workers 2
