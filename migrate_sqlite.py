"""Run offline against a copy of the old database and an empty ANI target."""
import os, sqlite3, sys
from pathlib import Path
import psycopg
from psycopg import sql
from db_schema import TABLES, initialize

def db():
 return psycopg.connect(os.environ['DATABASE_URL'], sslmode='require', options='-c search_path=ani,pg_catalog')

if len(sys.argv)!=2 or not Path(sys.argv[1]).is_file():
 raise SystemExit('Usage: python migrate_sqlite.py path/to/ani.db')
initialize(db)
with sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+'?mode=ro', uri=True) as src, db() as dst:
 for table in TABLES:
  dst.execute(sql.SQL('LOCK TABLE {} IN ACCESS EXCLUSIVE MODE').format(sql.Identifier(table)))
 for table in TABLES:
  ident=sql.Identifier(table)
  if dst.execute(sql.SQL('SELECT EXISTS(SELECT 1 FROM {})').format(ident)).fetchone()[0]:
   raise RuntimeError('Target must be empty; migration rolled back')
 for table in TABLES:
  ident=sql.Identifier(table)
  cur=src.execute(f'SELECT * FROM {table}')
  cols=[d[0] for d in cur.description]; rows=cur.fetchall()
  if rows:
   dst.cursor().executemany(sql.SQL('INSERT INTO {} ({}) VALUES ({})').format(ident,sql.SQL(',').join(map(sql.Identifier,cols)),sql.SQL(',').join(sql.Placeholder() for _ in cols)),rows)
  if table in ('users','records','devices'):
   dst.execute('SELECT setval(pg_get_serial_sequence(%s, %s), COALESCE(MAX(id),1), MAX(id) IS NOT NULL) FROM '+table,('ani.'+table,'id'))
  print(table, len(rows))
print('Migration committed.')
