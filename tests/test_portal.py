import unittest,tempfile,os,json,time,threading,urllib.request,urllib.error,http.cookiejar,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server,features as F,portal,encrypted_store
class PortalTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();server.DB=self.tmp.name+'/secure.db';server.init()
  self.manager={'id':'manager','name':'Manager','groups':['management'],'allowlisted':False,'linked':True}
  self.player={'id':'player','name':'Player','groups':['nonallowlisted'],'allowlisted':False,'linked':True}
  self.reviewer={'id':'reviewer','name':'Reviewer','groups':['reviewer'],'allowlisted':False,'linked':True}
  self.support={'id':'support','name':'Support','groups':['support'],'allowlisted':False,'linked':True}
  with server.conn() as c:c.execute('INSERT INTO members(id,discord,name,groups_json,linked) VALUES(?,?,?,?,1)',('player','123456789012345678','Player','["nonallowlisted"]'))
 def tearDown(self):encrypted_store.close_all();self.tmp.cleanup()
 def create(self,kind,a,u=None):return F.mutate(u or self.manager,'/api/create',{'kind':kind,'data':a})['id']
 def update(self,id,action,u=None,**kw):return F.mutate(u or self.manager,'/api/update',{'id':id,'action':action,**kw})
 def ticket(self):return self.create('ticket',{'title':'Private issue','text':'Secret subject 76842','category':'General support'},self.player)
 def test_encrypted_storage_persists_and_wrong_key_fails(self):
  id=self.ticket();encrypted_store.close_all()
  self.assertNotIn(b'Secret subject 76842',Path(server.DB).read_bytes());server.init();self.assertEqual(F.find(id)['messages'][0]['text'],'Secret subject 76842')
  import sqlite3
  with sqlite3.connect(server.DB) as c:self.assertEqual([r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")],['encrypted_kv'])
  encrypted_store.close_all()
  from cryptography.fernet import Fernet
  with patch.dict(os.environ,{'RPANEL_MASTER_KEY':Fernet.generate_key().decode()}):
   with self.assertRaises(RuntimeError):server.init()
 def test_atomic_rollback(self):
  id=self.ticket()
  with self.assertRaises(RuntimeError):
   with server.conn():self.update(id,'priority',priority='Urgent');raise RuntimeError('abort')
  self.assertEqual(F.find(id)['priority'],'Normal')
 def test_simultaneous_replies_are_not_lost(self):
  id=self.ticket();threads=[threading.Thread(target=lambda i=i:self.update(id,'reply',self.player,text='Reply '+str(i))) for i in range(8)]
  for t in threads:t.start()
  for t in threads:t.join()
  self.assertEqual(len(F.find(id)['messages']),9)
 def test_closure_reason_and_notification(self):
  id=self.ticket()
  with self.assertRaises(ValueError):self.update(id,'status',status='Resolved')
  self.update(id,'status',status='Resolved',reason='Resolved by staff')
  self.assertEqual(F.find(id)['closure']['reason'],'Resolved by staff')
  with server.conn() as c:self.assertIn('Resolved by staff',c.execute('SELECT text FROM outbox').fetchone()[0])
 def test_escalation_security(self):
  id=self.ticket();self.update(id,'escalate',self.support,group='management',reason='Sensitive concern')
  self.assertFalse(any(r['id']==id for r in F.view(self.support)['records']))
  self.assertTrue(any(r['id']==id for r in F.view(self.player)['records']))
  with self.assertRaises(PermissionError):self.update(id,'reply',self.support,text='Must not reply')
 def test_appeal_decision_lifts_matching_ban(self):
  id=self.create('ban',{'discordId':'123456789012345678','reason':'Rule break','appealAt':int(time.time())-1})
  appeal=self.create('appeal',{'banId':id,'statement':'Please review the evidence'},self.player)
  with self.assertRaises(PermissionError):self.update(appeal,'decision',self.player,status='Approved',reason='No')
  with self.assertRaises(ValueError):self.update(appeal,'decision',status='Approved',reason='')
  self.update(appeal,'decision',status='Approved',reason='Ban overturned');self.assertFalse(F.find(id)['active'])
 def test_appeal_date_and_duplicate(self):
  id=self.create('ban',{'discordId':'123456789012345678','reason':'Rule break','appealAt':int(time.time())+3600})
  with self.assertRaises(ValueError):self.create('appeal',{'banId':id,'statement':'Early'},self.player)
 def test_member_sync_preserves_moderation(self):
  with server.conn() as c:c.execute('UPDATE members SET metadata_json=? WHERE id=?',(json.dumps({'txAdmin':{'warns':3},'moderationHistory':[{'reason':'Old note'}],'license':'abc'}),'player'))
  fake=[{'user':{'id':'123456789012345678','username':'Updated'},'roles':[]}]
  with patch.dict(os.environ,{'DISCORD_BOT_TOKEN':'test','DISCORD_GUILD_ID':'guild'}),patch.object(server,'discord',return_value=fake):portal.sync_guild()
  member=F.member('player');self.assertEqual(member['name'],'Updated');self.assertEqual(member['txAdmin']['warns'],3);self.assertEqual(member['license'],'abc')
 def test_approval_roles_are_management_configured(self):
  forms=server.settings()['forms'];forms['Allowlist']['approvalRoleIds']=['123456789012345679'];forms['Allowlist']['targetRoles']=['123456789012345679']
  with self.assertRaises(PermissionError):F.mutate(self.reviewer,'/api/settings',{'changes':{'forms':forms}})
  F.mutate(self.manager,'/api/settings',{'changes':{'forms':forms}})
  answers=['Yes' if q['type']=='ack' else 'Original answer' for q in forms['Allowlist']['questions']]
  id=self.create('application',{'type':'Allowlist','answers':answers},self.player);self.update(id,'decision',self.reviewer,status='Accepted',reason='Welcome',notify=True)
  with server.conn() as c:
   job=json.loads(c.execute("SELECT data FROM integration_jobs WHERE kind='roles'").fetchone()[0]);self.assertEqual(job['add'],['123456789012345679'])
 def test_notification_toggle_and_long_feedback_split(self):
  F.queue_dm('player','a'*4000,'applicationFeedback')
  with server.conn() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM outbox').fetchone()[0],3)
  F.mutate(self.manager,'/api/settings',{'changes':{'dmEnabled':False}});self.assertIsNone(F.queue_dm('player','No notification'))
 def test_ai_toggle(self):
  F.mutate(self.manager,'/api/settings',{'changes':{'aiEnabled':False}})
  with self.assertRaises(ValueError):F.mutate(self.reviewer,'/api/ai-check',{'id':1,'index':0})
 def test_reviewer_availability_scope(self):
  with self.assertRaises(PermissionError):F.mutate(self.reviewer,'/api/availability',{'type':'Developer','open':False})
  F.mutate(self.reviewer,'/api/availability',{'type':'Allowlist','open':False});self.assertFalse(server.settings()['forms']['Allowlist']['open'])
 def test_case_summary_and_media(self):
  id=self.create('case',{'title':'Investigation','summary':'Incident summary','priority':'High'})
  self.assertEqual(F.find(id)['summary'],'Incident summary');self.update(id,'evidence',url='https://example.com/clip',label='Clip',evidenceType='Video Clip')
  self.assertEqual(F.find(id)['evidence'][0]['type'],'Video Clip')
 def test_csrf_logout_replay_and_forbidden_state(self):
  srv=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);threading.Thread(target=srv.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(srv.server_port);jar=http.cookiejar.CookieJar();opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
  def post(path,data,csrf=''):
   return opener.open(urllib.request.Request(base+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','X-CSRF-Token':csrf}))
  try:
   post('/api/demo',{'group':'management'}).close()
   with opener.open(base+'/api/session') as response:user=json.load(response)['user']
   cookie='; '.join(c.name+'='+c.value for c in jar)
   with self.assertRaises(urllib.error.HTTPError):post('/api/settings',{'changes':{'name':'Forged'}})
   with self.assertRaises(urllib.error.HTTPError):post('/api/state',{'settings':{'groups':{}}},user['csrfToken'])
   post('/api/logout',{},user['csrfToken']).close()
   req=urllib.request.Request(base+'/api/session',headers={'Cookie':cookie})
   with urllib.request.urlopen(req) as response:self.assertIsNone(json.load(response)['user'])
  finally:srv.shutdown();srv.server_close()
if __name__=='__main__':unittest.main()
