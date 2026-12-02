"""
Copy every Firestore collection of the project into a SQLite file used by docstore.py.

Usage (read-only on the Firestore side; uses the gcloud login, no service-account key needed):
    python scripts/firestore_to_sqlite.py gym.db [--project gym-tracker-480502]

The target file is created fresh (an existing file is refused). Afterwards the script compares
document counts and every document's content between Firestore and SQLite and fails on any mismatch.
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from google.cloud import firestore  # noqa: E402
from google.oauth2.credentials import Credentials  # noqa: E402

import docstore  # noqa: E402


def plain(value):
    """Firestore types -> values docstore can store (DatetimeWithNanoseconds -> datetime)."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, datetime):  # Firestore timestamp subclass -> plain datetime (microseconds)
        return datetime(*value.timetuple()[:6], value.microsecond, tzinfo=value.tzinfo)
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('target')
    ap.add_argument('--project', default='gym-tracker-480502')
    args = ap.parse_args()
    if os.path.exists(args.target):
        sys.exit(f'{args.target} already exists - refusing to overwrite')

    token = subprocess.check_output('gcloud auth print-access-token', shell=True, text=True).strip()
    src = firestore.Client(project=args.project, credentials=Credentials(token))
    dst = docstore.Client(args.target)

    source = {}
    for coll in src.collections():
        docs = {d.id: plain(d.to_dict()) for d in coll.stream()}
        source[coll.id] = docs
        for doc_id, data in docs.items():
            dst.collection(coll.id).document(doc_id).set(data)
            for sub in src.collection(coll.id).document(doc_id).collections():
                sys.exit(f'subcollection {coll.id}/{doc_id}/{sub.id} not supported')
        print(f'{coll.id}: {len(docs)}')

    # verification: same ids and identical content
    for coll_id, docs in source.items():
        copied = {d.id: d.to_dict() for d in dst.collection(coll_id).stream()}
        if copied.keys() != docs.keys():
            sys.exit(f'{coll_id}: id mismatch')
        bad = [i for i in docs if copied[i] != docs[i]]
        if bad:
            sys.exit(f'{coll_id}: {len(bad)} documents differ, e.g. {bad[0]}')
    print('OK: all collections copied and verified')


if __name__ == '__main__':
    main()
