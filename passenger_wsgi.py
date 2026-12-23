"""Entry point for cPanel/Passenger (Brixly and other shared hosts).

Passenger speaks WSGI, but DevCrew is an ASGI (FastAPI) app. This file wraps
the ASGI app with a2wsgi so it runs under cPanel's "Setup Python App".

Usage on cPanel:
  - Application root: the folder that contains this file, backend/, frontend/
  - Application startup file: passenger_wsgi.py
  - Application entry point: application
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
backend = os.path.join(BASE, "backend")
if backend not in sys.path:
    sys.path.insert(0, backend)

# Keep data (SQLite, runs, worktrees) inside the app folder on shared hosting.
os.environ.setdefault("DEVCREW_HOME", os.path.join(BASE, "data"))
# Shared hosting is reached through a public domain, so require login.
os.environ.setdefault("DEVCREW_AUTH", "1")

from a2wsgi import ASGIMiddleware

from app.main import app as asgi_app

application = ASGIMiddleware(asgi_app)
