"""Shared Flask extensions and config — avoids circular imports between app.py and blueprints."""

from flask import session, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# These get set by app.py during initialization
FIRESTORE_ENABLED = False
ADMIN_SECRET = None
limiter = Limiter(get_remote_address, default_limits=["1000 per day", "150 per hour"], storage_uri="memory://")


def get_current_user_id():
    """Get user_id from server-side session. Returns None if not logged in."""
    return session.get('user_id')


def read_credentials(username_key, password_key):
    """(username, password) from the JSON body, or (None, None) when they are not text."""
    data = request.get_json()
    if not isinstance(data, dict):
        return None, None
    username, password = data.get(username_key, ''), data.get(password_key, '')
    if not isinstance(username, str) or not isinstance(password, str):
        return None, None
    return username.strip(), password


def require_login():
    """Return (user_id, None) if logged in, or (None, error_response) if not."""
    uid = get_current_user_id()
    if uid:
        return uid, None
    return None, (jsonify({'error': 'Not authenticated'}), 401)
