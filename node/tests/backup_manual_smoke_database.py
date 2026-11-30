"""Back up the production database before opening Store/migrating it."""
import datetime
import json
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from server import load_env

load_env()
source = Path(os.getenv('CEMS_DB', str(ROOT / 'backend/data/cems.sqlite3')))
assert source.is_file(), 'Existing production database required'
out = ROOT / 'node/evaluation/manual-smoke-20261122'
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
target = out / f'production-before-migration-{stamp}.sqlite3'
with sqlite3.connect(f'file:{source.as_posix()}?mode=ro', uri=True) as db:
    with sqlite3.connect(target) as backup:
        db.backup(backup)
    evidence = {'backup': target.name, 'utc': stamp,
                'schema_version': db.execute('PRAGMA user_version').fetchone()[0],
                'alerts': db.execute('SELECT COUNT(*) FROM alert').fetchone()[0],
                'settings': db.execute('SELECT * FROM site_settings').fetchall()}
(out / f'production-before-migration-{stamp}.json').write_text(json.dumps(evidence, indent=2))
print(json.dumps(evidence))
