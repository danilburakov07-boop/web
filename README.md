# Foodie local development server

The site uses SQLite for account data and serves the pages and API from the same local server.

## Start

On Windows, double-click `start-site.bat`. It starts the local server and opens the site in your browser. Keep the server window open while using the site; close it to stop the server.

You can also start it manually:

1. Install Python 3.10 or newer.
2. Open a terminal in this project folder.
3. Run `py server.py` on Windows, or `python3 server.py` on macOS/Linux.
4. Open `http://127.0.0.1:8000` in your browser.

The server creates `data/foodie.db` and its tables the first time it starts. It uses only Python's standard library. Stop it with `Ctrl+C`.

Accounts, saved sessions, and the recipe related tables are stored in the local database file. The database file is ignored by Git.

This server is for local development. GitHub Pages can serve the static files but cannot run this Python API; deploying the API requires a Python hosting service and a persistent database.
