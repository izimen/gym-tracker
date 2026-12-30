"""
SQLite document store with the subset of the google-cloud-firestore API used by this app.

Lets the app run on a home server without Firestore: `database.py` imports this module as
`firestore` when DB_BACKEND=sqlite. Documents are stored as JSON in one table, keyed by
(collection, id). Supported: collection().document(id).get/set(merge)/update/delete,
where(field, op, value) with == != < <= > >= in, order_by(field, direction), limit, select,
stream/get, doc.id/exists/to_dict()/reference.

Semantics follow Firestore where the app relies on them: a document without the filtered or
ordered field is not returned, results without order_by come back in document-id order,
update() on a missing document raises NotFound, set(merge=True) deep-merges maps.
"""

import json
import os
import sqlite3
import threading
from datetime import date, datetime

_DT_TAG = '__datetime__'


class NotFound(Exception):
    """Raised by update() when the document does not exist (like google.api_core NotFound)."""


class Query:
    ASCENDING = 'ASCENDING'
    DESCENDING = 'DESCENDING'

    _OPS = {'==': '=', '!=': '!=', '<': '<', '<=': '<=', '>': '>', '>=': '>='}

    def __init__(self, client, collection, filters=(), orders=(), limit_n=None):
        self._client = client
        self._collection = collection
        self._filters = tuple(filters)
        self._orders = tuple(orders)
        self._limit = limit_n

    def _copy(self, **kw):
        args = dict(filters=self._filters, orders=self._orders, limit_n=self._limit)
        args.update(kw)
        return Query(self._client, self._collection, **args)

    def where(self, field_path=None, op_string=None, value=None, *, filter=None):
        if filter is not None:  # FieldFilter(field_path, op_string, value)
            field_path, op_string, value = filter.field_path, filter.op_string, filter.value
        if op_string not in self._OPS and op_string != 'in':
            raise ValueError(f'Unsupported operator: {op_string}')
        return self._copy(filters=self._filters + ((field_path, op_string, value),))

    def order_by(self, field_path, direction=ASCENDING):
        return self._copy(orders=self._orders + ((field_path, direction),))

    def limit(self, count):
        return self._copy(limit_n=int(count))

    def select(self, field_paths):
        return self  # projection is an optimisation only; full documents are returned

    def stream(self):
        sql = ['SELECT id, data FROM docs WHERE coll = ?']
        params = [self._collection]
        for field, op, value in self._filters:
            col = _json_col(field)
            if op == 'in':
                values = [_sql_value(v) for v in value]
                if not values:
                    return iter(())
                sql.append(f'AND {col} IN ({",".join("?" * len(values))})')
                params += values
            else:
                sql.append(f'AND {col} {self._OPS[op]} ?')
                params.append(_sql_value(value))
        order_sql = []
        for field, direction in self._orders:
            sql.append(f"AND json_type(data, {_lit(_json_path(field))}) IS NOT NULL")
            order_sql.append(f'{_json_col(field)} {"DESC" if direction == self.DESCENDING else "ASC"}')
        sql.append('ORDER BY ' + ', '.join(order_sql + ['id']))
        if self._limit is not None:
            sql.append('LIMIT ?')
            params.append(self._limit)
        rows = self._client._conn().execute(' '.join(sql), params).fetchall()
        return iter([DocumentSnapshot(DocumentReference(self._client, self._collection, i), d)
                     for i, d in rows])

    def get(self):
        return list(self.stream())


class CollectionReference(Query):
    def __init__(self, client, name):
        super().__init__(client, name)
        self.id = name

    def document(self, document_id):
        return DocumentReference(self._client, self._collection, str(document_id))


class DocumentReference:
    def __init__(self, client, collection, doc_id):
        self._client = client
        self._collection = collection
        self.id = doc_id

    def get(self):
        row = self._client._conn().execute(
            'SELECT data FROM docs WHERE coll = ? AND id = ?', (self._collection, self.id)).fetchone()
        return DocumentSnapshot(self, row[0] if row else None)

    def set(self, document_data, merge=False):
        if merge:
            return self.modify(lambda current: _deep_merge(current or {}, document_data))
        conn = self._client._conn()
        with self._client._write(conn):
            self._replace(conn, document_data)

    def _replace(self, conn, data):
        conn.execute('INSERT OR REPLACE INTO docs (coll, id, data) VALUES (?, ?, ?)',
                     (self._collection, self.id, _dumps(data)))

    def modify(self, transform):
        """Replace one document atomically using its current value (None if absent)."""
        conn = self._client._conn()
        with self._client._write(conn):
            self._replace(conn, transform(self.get().to_dict()))

    def update(self, field_updates):
        conn = self._client._conn()
        with self._client._write(conn):
            row = conn.execute('SELECT data FROM docs WHERE coll = ? AND id = ?',
                               (self._collection, self.id)).fetchone()
            if not row:
                raise NotFound(f'{self._collection}/{self.id}')
            data = _loads(row[0])
            for path, value in field_updates.items():
                target = data
                keys = path.split('.')
                for k in keys[:-1]:
                    target = target.setdefault(k, {})
                target[keys[-1]] = value
            conn.execute('UPDATE docs SET data = ? WHERE coll = ? AND id = ?',
                         (_dumps(data), self._collection, self.id))

    def delete(self):
        conn = self._client._conn()
        with self._client._write(conn):
            conn.execute('DELETE FROM docs WHERE coll = ? AND id = ?', (self._collection, self.id))


class DocumentSnapshot:
    def __init__(self, reference, text):
        self.reference = reference
        self.id = reference.id
        self._text = text  # stored JSON, or None when the document does not exist

    @property
    def exists(self):
        return self._text is not None

    def to_dict(self):
        # parsed on demand: every caller gets its own copy, and each document is parsed once
        return None if self._text is None else _loads(self._text)

    def get(self, field_path):
        value = self.to_dict()
        for k in field_path.split('.'):
            value = value[k]
        return value


class Client:
    def __init__(self, path=None, **_ignored):
        self.path = path or os.environ.get('DB_PATH', '/data/gym.db')
        self._local = threading.local()
        self._lock = threading.Lock()
        conn = self._conn()
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS docs (
                coll TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY (coll, id));
            CREATE INDEX IF NOT EXISTS docs_date ON docs (coll, json_extract(data, '$."date"'));
            CREATE INDEX IF NOT EXISTS docs_user ON docs (coll, json_extract(data, '$."user_id"'),
                                                          json_extract(data, '$."date"'));
            CREATE INDEX IF NOT EXISTS docs_username ON docs (coll, json_extract(data, '$."username_lower"'));
        ''')

    def _conn(self):
        conn = getattr(self._local, 'conn', None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('PRAGMA synchronous=NORMAL')
            conn.execute('PRAGMA busy_timeout=30000')
            self._local.conn = conn
        return conn

    def _write(self, conn):
        return _Tx(conn, self._lock)

    def collection(self, name):
        return CollectionReference(self, name)

    def collections(self):
        rows = self._conn().execute('SELECT DISTINCT coll FROM docs ORDER BY coll').fetchall()
        return [CollectionReference(self, r[0]) for r in rows]


class _Tx:
    """Serialises writers inside the process and wraps read-modify-write in one transaction."""

    def __init__(self, conn, lock):
        self._conn, self._lock = conn, lock

    def __enter__(self):
        self._lock.acquire()
        try:
            self._conn.execute('BEGIN IMMEDIATE')
        except BaseException:
            self._lock.release()
            raise

    def __exit__(self, exc_type, *_):
        try:
            self._conn.execute('ROLLBACK' if exc_type else 'COMMIT')
        finally:
            self._lock.release()


def _json_path(field_path):
    return '$.' + '.'.join('"' + p.replace('"', '\\"') + '"' for p in field_path.split('.'))


def _lit(text):
    return "'" + text.replace("'", "''") + "'"


def _json_col(field_path):
    return f'json_extract(data, {_lit(_json_path(field_path))})'


def _sql_value(value):
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, datetime):
        raise TypeError('Filtering on datetime values is not supported; store ISO strings')
    return value


def _deep_merge(base, new):
    out = dict(base)
    for k, v in new.items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _to_json(o):
    """Python value -> JSON-safe value. Datetimes become {"__datetime__": iso}; keys of stored
    maps that start with "__" get one more "__" so user data can never forge the datetime tag."""
    if isinstance(o, dict):
        return {('__' + k if k.startswith('__') else k): _to_json(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_to_json(v) for v in o]
    if isinstance(o, datetime):
        return {_DT_TAG: o.isoformat()}
    if isinstance(o, date):
        return o.isoformat()
    if o is None or isinstance(o, (str, int, float, bool)):
        return o
    raise TypeError(f'Cannot store {type(o).__name__}')


def _from_json(o):
    """json object_hook, the reverse of _to_json (called for every map, innermost first)."""
    if len(o) == 1 and _DT_TAG in o:
        return datetime.fromisoformat(o[_DT_TAG])
    if any(k.startswith('__') for k in o):
        return {(k[2:] if k.startswith('__') else k): v for k, v in o.items()}
    return o


def _dumps(data):
    return json.dumps(_to_json(data), ensure_ascii=False)


def _loads(text):
    return json.loads(text, object_hook=_from_json)
