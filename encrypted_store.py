"""Single-process SQLite-compatible repository with Fernet-encrypted persistence.
Only encrypted table snapshots are stored on disk; logical SQL operates in memory.
Transactions are serialized across request/background threads. Run one process.
"""
import os,json,sqlite3,threading,secrets
from pathlib import Path
from cryptography.fernet import Fernet,InvalidToken
_STORES={};_LOCK=threading.RLock()
def master_key():
 key=os.getenv('RPANEL_MASTER_KEY','').strip()
 if key:return key.encode()
 path=Path(os.getenv('RPANEL_KEY_PATH') or str(Path(__file__).parent/'.rpanel_master.key'))
 if not path.exists():
  path.parent.mkdir(parents=True,exist_ok=True)
  try:
   fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
   with os.fdopen(fd,'wb') as f:f.write(Fernet.generate_key())
  except FileExistsError:pass
 return path.read_bytes().strip()
class Store:
 def __init__(self,path):
  Path(path).parent.mkdir(parents=True,exist_ok=True)
  self.lockfile=open(str(path)+'.lock','a+b')
  try:
   import fcntl
   fcntl.flock(self.lockfile.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
  except ImportError:pass
  except BlockingIOError as e:raise RuntimeError('Database is already open in another process; run one portal worker.') from e
  self.path=path;self.lock=threading.RLock();self.depth=0;self.cipher=Fernet(master_key());self.memory=sqlite3.connect(':memory:',check_same_thread=False,isolation_level=None);self.memory.row_factory=sqlite3.Row
  Path(path).parent.mkdir(parents=True,exist_ok=True)
  self.disk=sqlite3.connect(path,check_same_thread=False);self.disk.execute('PRAGMA journal_mode=WAL')
  foreign=self.disk.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
  if any(r[0]!='encrypted_kv' for r in foreign):raise RuntimeError('Plaintext legacy database detected. Use migrate_legacy.py first.')
  self.disk.execute('CREATE TABLE IF NOT EXISTS encrypted_kv(k TEXT PRIMARY KEY,v_enc BLOB NOT NULL,updated_at INTEGER NOT NULL)');self.disk.commit()
  self.snapshots={}
  encrypted_rows=self.disk.execute('SELECT k,v_enc FROM encrypted_kv').fetchall()
  if any(not key.startswith('sql:') for key,_ in encrypted_rows):raise RuntimeError('External encrypted collection layout detected; an explicit schema-mapping import is required.')
  for key,value in encrypted_rows:
   if not key.startswith('sql:'):continue
   try:data=json.loads(self.cipher.decrypt(value))
   except (InvalidToken,ValueError) as e:raise RuntimeError('Database key is incorrect or encrypted data is damaged; refusing to reset it.') from e
   self.memory.execute(data['schema'])
   if data['rows']:
    columns=','.join('"'+x.replace('"','""')+'"' for x in data['columns']);marks=','.join('?' for _ in data['columns'])
    self.memory.executemany('INSERT INTO "'+key[4:].replace('"','""')+'" ('+columns+') VALUES('+marks+')',data['rows'])
   self.snapshots[key]=data
  try:os.chmod(path,0o600)
  except OSError:pass
 def persist(self):
  names=self.memory.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall();pending={}
  for name,schema in names:
   cur=self.memory.execute('SELECT * FROM "'+name.replace('"','""')+'"');data={'schema':schema,'columns':[x[0] for x in cur.description],'rows':[list(r) for r in cur.fetchall()]}
   if self.snapshots.get('sql:'+name)!=data:pending['sql:'+name]=data
  with self.disk:
   for key,data in pending.items():self.disk.execute("INSERT INTO encrypted_kv VALUES(?,?,strftime('%s','now')) ON CONFLICT(k) DO UPDATE SET v_enc=excluded.v_enc,updated_at=excluded.updated_at",(key,self.cipher.encrypt(json.dumps(data,ensure_ascii=False).encode())))
  self.snapshots.update(pending)
class Transaction:
 def __init__(self,store):self.store=store
 def __enter__(self):
  s=self.store;s.lock.acquire();self.name='tx_'+secrets.token_hex(8);self.before=s.memory.total_changes;s.memory.execute('SAVEPOINT '+self.name);s.depth+=1;return self
 def execute(self,*a):return self.store.memory.execute(*a)
 def executemany(self,*a):return self.store.memory.executemany(*a)
 def executescript(self,script):
  # sqlite executescript commits implicitly; execute individual statements instead.
  for statement in script.split(';'):
   if statement.strip():self.execute(statement)
 def __exit__(self,typ,value,tb):
  s=self.store
  try:
   if typ:s.memory.execute('ROLLBACK TO '+self.name)
   if not typ and s.depth==1:s.persist()
   s.memory.execute('RELEASE '+self.name)
  except Exception:
   try:s.memory.execute('ROLLBACK TO '+self.name);s.memory.execute('RELEASE '+self.name)
   except sqlite3.Error:pass
   raise
  finally:s.depth-=1;s.lock.release()
  return False
def connect(path):
 with _LOCK:
  path=str(Path(path).resolve())
  if path not in _STORES:
   item=Store.__new__(Store)
   try:item.__init__(path)
   except Exception:
    for attr in ['disk','memory','lockfile']:
     obj=getattr(item,attr,None)
     if obj is not None:obj.close()
    raise
   _STORES[path]=item
  return Transaction(_STORES[path])
def close_all():
 with _LOCK:
  for s in _STORES.values():s.disk.close();s.memory.close();s.lockfile.close()
  _STORES.clear()
