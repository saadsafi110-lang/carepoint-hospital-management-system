from functools import wraps
import secrets

from flask import abort, g, redirect, session, url_for


def current_user():
    if "user" not in g:
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
        else:
            from database.db import get_db

            g.user = get_db().execute(
                "SELECT id, email, full_name, role, active FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if not g.user or not g.user["active"]:
                session.clear()
                g.user = None
    return g.user


def csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def roles_required(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return redirect(url_for("auth.login", next_url=None))
            if user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorate
