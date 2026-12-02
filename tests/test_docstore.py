"""Tests for docstore.py - the SQLite stand-in for the Firestore API subset used by database.py."""

import os
import sys
import threading
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import docstore  # noqa: E402


@pytest.fixture
def db(tmp_path):
    return docstore.Client(str(tmp_path / 't.db'))


def ids(query):
    return [d.id for d in query.stream()]


def test_set_get_delete(db):
    ref = db.collection('users').document('u1')
    assert not ref.get().exists
    assert ref.get().to_dict() is None
    ref.set({'username': 'Kuba', 'n': 1})
    snap = ref.get()
    assert snap.exists and snap.id == 'u1'
    assert snap.to_dict() == {'username': 'Kuba', 'n': 1}
    ref.delete()
    assert not ref.get().exists


def test_set_replaces_and_merge_deep_merges(db):
    ref = db.collection('c').document('d')
    ref.set({'a': 1, 'm': {'x': 1, 'y': 2}})
    ref.set({'b': 2})
    assert ref.get().to_dict() == {'b': 2}
    ref.set({'a': 1, 'm': {'x': 1, 'y': 2}})
    ref.set({'m': {'y': 3}, 'c': 4}, merge=True)
    assert ref.get().to_dict() == {'a': 1, 'm': {'x': 1, 'y': 3}, 'c': 4}


def test_update_missing_raises_and_existing_updates(db):
    ref = db.collection('users').document('u1')
    with pytest.raises(docstore.NotFound):
        ref.update({'password_hash': 'x'})
    ref.set({'password_hash': 'old', 'username': 'a'})
    ref.update({'password_hash': 'new'})
    assert ref.get().to_dict() == {'password_hash': 'new', 'username': 'a'}


def test_where_range_and_equality(db):
    w = db.collection('workouts')
    for uid, day in [('a', '2026-01-01'), ('a', '2026-01-15'), ('a', '2026-02-01'), ('b', '2026-01-10')]:
        w.document(f'{uid}_{day}').set({'user_id': uid, 'date': day})
    q = w.where('user_id', '==', 'a').where('date', '>=', '2026-01-01').where('date', '<', '2026-02-01')
    assert ids(q) == ['a_2026-01-01', 'a_2026-01-15']
    assert ids(w.where('date', '<=', '2026-01-10')) == ['a_2026-01-01', 'b_2026-01-10']
    assert ids(w.where('user_id', 'in', ['b'])) == ['b_2026-01-10']
    assert ids(w.where('user_id', '!=', 'a')) == ['b_2026-01-10']


def test_order_by_limit_and_missing_field(db):
    c = db.collection('workouts')
    c.document('x').set({'user_id': 'a', 'date': '2026-01-02'})
    c.document('y').set({'user_id': 'a', 'date': '2026-01-09'})
    c.document('z').set({'user_id': 'a'})  # no date -> excluded by order_by, like Firestore
    desc = c.where('user_id', '==', 'a').order_by('date', direction=docstore.Query.DESCENDING).limit(1)
    assert ids(desc) == ['y']
    assert ids(c.where('user_id', '==', 'a').order_by('date')) == ['x', 'y']
    assert ids(c.where('date', '>=', '2026-01-01')) == ['x', 'y']


def test_numbers_select_get_and_reference_delete(db):
    h = db.collection('hourly_occupancy')
    for i in range(5):
        h.document(f'd-{i}').set({'weekday': i % 2, 'occupancy': i * 1.5})
    assert ids(h.where('weekday', '==', 1)) == ['d-1', 'd-3']
    assert len(h.select([]).get()) == 5
    assert len(h.limit(1).get()) == 1
    for doc in h.stream():
        doc.reference.delete()
    assert h.get() == []


def test_datetime_roundtrip_and_snapshot_get(db):
    ts = datetime(2026, 3, 1, 12, 30, 15, 123456, tzinfo=timezone.utc)
    ref = db.collection('users').document('u')
    ref.set({'created_at': ts, 'm': {'k': 'v'}, 'name': 'Zażółć'})
    snap = ref.get()
    assert snap.to_dict()['created_at'] == ts
    assert snap.get('m.k') == 'v'
    assert snap.to_dict()['name'] == 'Zażółć'


def test_to_dict_returns_copy(db):
    ref = db.collection('c').document('d')
    ref.set({'l': [1]})
    snap = ref.get()
    snap.to_dict()['l'].append(2)
    assert snap.to_dict() == {'l': [1]}


def test_concurrent_writers(db):
    ref = db.collection('c').document('counter')
    ref.set({'n': 0})

    def bump():
        for _ in range(50):
            ref.set({f't{threading.get_ident()}': 1}, merge=True)

    threads = [threading.Thread(target=bump) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(ref.get().to_dict()) == 9


def test_collections_listing(db):
    db.collection('b').document('1').set({})
    db.collection('a').document('1').set({})
    assert [c.id for c in db.collections()] == ['a', 'b']


def test_user_data_cannot_forge_datetime_tag(db):
    ref = db.collection('workouts').document('w')
    evil = {'weight_data': {'__datetime__': 'not-a-date'}, 'm': {'__x': 1, 'a': {'__datetime__': '2026-01-01'}}}
    ref.set(evil)
    assert ref.get().to_dict() == evil
    assert ids(db.collection('workouts').where('weight_data', '!=', 'x')) == ['w']
