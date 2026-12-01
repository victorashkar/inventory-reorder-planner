"""The Flask application: configuration, database connection and error pages."""

from urllib.parse import urlsplit

from flask import Flask, abort, render_template, request
from werkzeug.exceptions import HTTPException

from . import pages
from .store import close_database

MAX_UPLOAD = 20 * 1024 * 1024


def create_app(db_path: str = "stock.db") -> Flask:
    app = Flask(__name__)
    app.config.update(DB_PATH=str(db_path), MAX_CONTENT_LENGTH=MAX_UPLOAD)
    app.register_blueprint(pages.blueprint)
    app.before_request(refuse_other_sites)
    app.teardown_appcontext(close_database)
    app.register_error_handler(ValueError, bad_input)
    app.register_error_handler(HTTPException, http_error)
    app.jinja_env.filters.update(money="{:,.2f}".format, number="{:,.1f}".format,
                                 percent="{:.1%}".format)
    return app


def refuse_other_sites():
    """A page on another site must not be able to change the data here."""
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.host:
        abort(403)


def bad_input(error):
    """Planning raises ValueError with a sentence a user can act on."""
    return render_template("error.html", message=str(error)), 400


HTTP_WORDS = {
    403: "This request came from another site.",
    404: "There is no such page.",
    413: f"The files are larger than {MAX_UPLOAD // 1024 ** 2} MB.",
}


def http_error(error):
    message = HTTP_WORDS.get(error.code, error.description)
    return render_template("error.html", message=message), error.code
