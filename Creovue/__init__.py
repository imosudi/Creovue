#!/usr/bin/env python3

from flask import Flask
from flask_moment import Moment

from Creovue.app_secrets import flask_secret

app = Flask(__name__)
app.secret_key = flask_secret
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

moment = Moment(app)

import Creovue.routes  # noqa: E402, F401
