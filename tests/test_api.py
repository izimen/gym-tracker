"""API tests against a temporary SQLite database."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module
import database
import docstore
import extensions

HEADERS = {'X-Requested-With': 'XMLHttpRequest'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'firestore', docstore)
    monkeypatch.setattr(database, 'db', docstore.Client(str(tmp_path / 't.db')))
    monkeypatch.setattr(extensions, 'FIRESTORE_ENABLED', True)
    monkeypatch.setitem(app_module.app.config, 'SESSION_COOKIE_SECURE', False)
    extensions.limiter.reset()
    yield app_module.app.test_client()
    extensions.limiter.reset()


@pytest.fixture
def user(client):
    r = client.post('/api/auth/register', json={'username': 'tester', 'password': 'Passw0rd!'}, headers=HEADERS)
    assert r.status_code == 200
    return client


def save(client, **payload):
    body = {'date': '2026-01-15', 'body_parts': ['klata'], **payload}
    return client.post('/api/workout', json=body, headers=HEADERS)


def test_empty_weight_field_does_not_break_strength_tab(user):
    # what the form sends when only "sets" is filled in
    assert save(user, weight_data={'klata': {'kg': '', 'sets': 3, 'reps': ''}}).status_code == 200
    assert save(user, date='2026-01-16', weight_data={'klata': {'kg': 50, 'sets': 3, 'reps': 10}}).status_code == 200
    r = user.get('/api/strength')
    assert r.status_code == 200
    assert r.get_json()['records']['klata']['kg'] == 50
    assert [p['kg'] for p in user.get('/api/progression/klata').get_json()['data']] == [50]
    assert user.get('/api/workout/2026-01-15').get_json()['weight_data'] == {'klata': {'kg': '', 'sets': 3, 'reps': ''}}


def test_old_documents_with_odd_weights_are_tolerated(user):
    uid = user.get('/api/auth/me').get_json()['user_id']
    database.save_workout('2026-01-10', ['klata'], {'klata': {'kg': 'abc', 'sets': None}, 'uda': None}, None, uid)
    assert user.get('/api/strength').status_code == 200


@pytest.mark.parametrize('payload', [
    {'date': '2026-02-30'}, {'date': '2026-01-15\n'}, {'date': '2026-99-99'},
    {'weight_data': {'klata': {'kg': 'abc'}}}, {'weight_data': {'klata': {'kg': -5}}},
    {'weight_data': {'nope': {'kg': 5}}}, {'weight_data': {'klata': None}}, {'notes': 'x' * 5001},
])
def test_invalid_workout_rejected(user, payload):
    assert save(user, **payload).status_code == 400


@pytest.mark.parametrize('body', [{'username': 5, 'password': 'x'}, {'username': 'abc', 'password': 5}, [1], 'x'])
def test_non_text_credentials_are_400(client, body):
    for path in ('/api/auth/login', '/api/auth/register'):
        assert client.post(path, json=body, headers=HEADERS).status_code == 400


def test_password_over_72_bytes_works(client):
    long = 'Zażółć1!' * 12  # allowed by the policy (<= 128 characters), 144 bytes
    creds = {'username': 'longpw', 'password': long}
    assert client.post('/api/auth/register', json=creds, headers=HEADERS).status_code == 200
    assert client.post('/api/auth/login', json=creds, headers=HEADERS).status_code == 200


def test_rate_limit_is_per_client_behind_the_proxy(client):
    def login(ip):
        return client.post('/api/auth/login', json={'username': 'nobody', 'password': ''},
                           headers={**HEADERS, 'X-Forwarded-For': ip}).status_code
    assert [login('100.64.0.1') for _ in range(11)][-1] == 429
    assert login('100.64.0.2') == 401


def test_week_label_uses_iso_year(client, monkeypatch):
    real = database.datetime

    class Fixed(real):
        @classmethod
        def now(cls, tz=None):
            return tz.localize(real(2025, 1, 1, 12)) if tz else real(2025, 1, 1, 12)
    monkeypatch.setattr(database, 'datetime', Fixed)
    last = database.get_weekly_workout_history(weeks=1, user_id='u')[-1]
    assert (last['start_date'], last['week']) == ('2024-12-30', '2025-W01')
