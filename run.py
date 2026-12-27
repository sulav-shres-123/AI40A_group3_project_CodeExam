"""Entry point. Start the website with:  python run.py

In local development this also syncs missing database patches and seeds the demo dataset
once, so every teammate sees the same classes, users, exams and questions after starting."""
import os

from app import create_app

app = create_app()


def _prepare_local_data():
    if app.config["DEBUG"] and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return           # the debug reloader's child process does the real startup
    from database.local_setup import prepare_local_database
    prepare_local_database(app)


if __name__ == "__main__":
    _prepare_local_data()
    app.run(debug=app.config["DEBUG"])
