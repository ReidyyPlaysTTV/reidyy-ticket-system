"""Copy the original repository's plaintext SQLite DB into encrypted persistence.
Usage: python migrate_legacy.py data.sqlite3 rpanel_secure.db
Never modifies/deletes the source. Stops if target exists. Back up both first.
"""
import sys,sqlite3
from pathlib import Path
from env_config import load_env
load_env()
from encrypted_store import connect,close_all
if __name__=='__main__':
 if len(sys.argv)!=3:raise SystemExit(__doc__)
 source,target=map(Path,sys.argv[1:])
 if not source.is_file():raise SystemExit('Source does not exist')
 if target.exists():raise SystemExit('Target already exists; refusing to overwrite')
 old=sqlite3.connect('file:'+str(source.resolve())+'?mode=ro',uri=True)
 tables=old.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
 if any(name=='encrypted_kv' for name,_ in tables):raise SystemExit('This is the other AI project’s encrypted collection format. A schema-mapping import is required; it cannot be copied as a plaintext legacy database.')
 with connect(str(target)) as new:
  for name,sql in tables:
   new.execute(sql);cursor=old.execute('SELECT * FROM "'+name.replace('"','""')+'"');rows=cursor.fetchall()
   if rows:new.executemany('INSERT INTO "'+name.replace('"','""')+'" VALUES('+','.join('?' for _ in cursor.description)+')',rows)
 close_all();old.close();print('Encrypted migration complete. Original database retained. Back up the encryption key separately.')
