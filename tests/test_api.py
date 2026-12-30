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


def test_health_follows_database_availability(client, monkeypatch):
    monkeypatch.setattr(app_module, 'FIRESTORE_ENABLED', True)
    assert client.get('/health').status_code == 200

    def unavailable():
        raise RuntimeError('storage unavailable')

    with monkeypatch.context() as patch:
        patch.setattr(database, 'get_db', unavailable)
        failed = client.get('/health')
        assert failed.status_code == 503
        assert failed.get_json()['status'] == 'degraded'
    assert client.get('/health').status_code == 200

    monkeypatch.setattr(app_module, 'FIRESTORE_ENABLED', False)
    assert client.get('/health').status_code == 503


def test_calendar_and_dashboard_edits_keep_omitted_fields(user):
    def workout():
        return user.get('/api/workout/2026-01-15').get_json()

    weights = {'klata': {'kg': 42}, 'uda': {'kg': 60}}
    assert save(user, body_parts=list(weights), weight_data=weights, notes='rest').status_code == 200
    before = workout()
    # Calendar submits only date and selected parts.
    assert save(user, body_parts=['klata', 'biceps']).status_code == 200
    edited = workout()
    assert edited['weight_data'] == {'klata': before['weight_data']['klata']}
    assert edited['notes'] == 'rest'
    assert edited['created_at'] == before['created_at']
    # Dashboard submits a replacement weight map but omits notes.
    assert save(user, weight_data={'klata': {'kg': 45}}).status_code == 200
    assert workout()['weight_data']['klata']['kg'] == 45
    assert workout()['notes'] == 'rest'


@pytest.mark.parametrize('clear', [{'weight_data': {}, 'notes': ''}, {'weight_data': None, 'notes': None}])
def test_can_clear_workout_fields_explicitly(user, clear):
    assert save(user, weight_data={'klata': {'kg': 40}}, notes='rest').status_code == 200
    assert save(user, **clear).status_code == 200
    workout = user.get('/api/workout/2026-01-15').get_json()
    assert 'weight_data' not in workout
    assert 'notes' not in workout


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


def test_extended_stats_match_the_single_functions(client, monkeypatch):
    monkeypatch.setattr(database, '_cache', {})
    for day in range(1, 29):
        d = database.datetime(2026, 6, day)
        for hour in range(6, 24):
            database.get_db().collection('hourly_occupancy').document(f'2026-06-{day:02d}-{hour:02d}').set(
                {'date': f'2026-06-{day:02d}', 'hour': hour, 'weekday': d.weekday(), 'occupancy': (hour - 5) * (day % 5 + 1)})
    data = database.fetch_recent_hourly_data()
    stats = database.get_extended_occupancy_stats()
    assert stats['current_hour_avg'] == database.get_current_hour_average(cached_data=data)
    assert stats['today_avg'] == database.get_today_average(cached_data=data)
    assert stats['archive'] == database.get_archive_range(data)
    assert stats['archive']['complete_days'] == 28
    assert database.get_hourly_stats()['best_hours'] == database.get_best_hours(3, cached_data=data)
