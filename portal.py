"""Community portal additions. Every write is authorized and serialized."""
import json,time,os,threading,urllib.request,urllib.parse,re
import features as F
M=None
SYNC_LOCK=threading.Lock()
EXTRA_PERMISSIONS=['tickets.escalate','users.sync','server.view','appeals.view','appeals.review','notifications.view','notifications.retry','applications.roles','portal.refresh']
DM_DEFAULTS={'ticketClosed':'Ticket #{id} — {title}\nYour ticket was closed by {staff}.\nReason: {reason}', 'applicationAccepted':'Your {type} application #{id} was accepted.\n{reason}', 'applicationRejected':'Your {type} application #{id} was rejected.\n{reason}', 'ticketReply':'Staff replied to ticket #{id} — {title}.', 'ticketAdded':'You were added to ticket #{id} — {title}.'}
def install_portal(m):
 global M
 M=m;original_init=m.init
 for p in EXTRA_PERMISSIONS:
  if p not in F.PERMISSIONS:F.PERMISSIONS.append(p)
 def initialize():
  original_init()
  with m.conn() as c:
   if not any(r[1]=='metadata_json' for r in c.execute('PRAGMA table_info(members)')):c.execute("ALTER TABLE members ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'")
   c.execute('CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,owner TEXT,expires INTEGER,csrf TEXT)')
   c.execute('CREATE TABLE IF NOT EXISTS integration_jobs(id INTEGER PRIMARY KEY,kind TEXT,data TEXT,status TEXT,attempts INTEGER,next_at INTEGER,error TEXT)')
   s=m.settings()
   if s.get('portalVersion',0)<3:
    s.update(portalVersion=3,eyebrow='COMMUNITY PORTAL',season='standard',maintenance={'enabled':False,'message':'The portal is undergoing maintenance. Tickets remain available.'},aiEnabled=True,webhooksEnabled=False,webhookEvents={},dmEnabled=True,dmEvents={'ticketClosed':True,'ticketReply':True,'ticketAdded':True,'applicationAccepted':True,'applicationRejected':True,'applicationFeedback':True},dmTemplates=DM_DEFAULTS)
    for key,form in s['forms'].items():form.setdefault('targetRoles',[]);form.setdefault('approvalRoleIds',[]);form.setdefault('removalRoleIds',[])
    for g in s['groups']:
     if g=='reviewer':s['groups'][g]=[x for x in s['groups'][g] if x!='applications.availability']
     additions=['portal.refresh']
     if g=='admin':additions+=['tickets.escalate','users.sync','server.view','appeals.view','appeals.review','notifications.view']
     if g=='support':additions+=['tickets.escalate']
     s['groups'][g]=list(dict.fromkeys(s['groups'][g]+additions))
    s['groups']['management']=list(F.PERMISSIONS)
    if not s['allowlistRole']:s['allowlistRole']=os.getenv('ROLE_ALLOWLISTED_ID','')
    for group,env in [('management','ROLE_MANAGEMENT_ID'),('admin','ROLE_ADMIN_ID'),('support','ROLE_SUPPORT_ID'),('reviewer','ROLE_APP_REVIEWER_ID')]:
     if not s['roleMappings'].get(group) and os.getenv(env):s['roleMappings'][group]=[os.environ[env]]
    c.execute('UPDATE settings SET data=?',(json.dumps(s),))
   for r in m.records():
    if r['kind']=='case':r.setdefault('status','Open');r.setdefault('priority','Normal');r.setdefault('summary','');r.setdefault('evidence',[]);r.setdefault('overseeing',r.get('author',[]))
    if r['kind']=='ticket':r.setdefault('escalation',None);r.setdefault('closure',None)
    F.save_record(r)
 m.init=initialize
 original_member=F.member
 def member(uid):
  out=original_member(uid)
  with m.conn() as c:row=c.execute('SELECT * FROM members WHERE id=? OR discord=?',(uid,uid)).fetchone()
  if row:
   meta=json.loads(row['metadata_json'])
   if out['name'] in [out['id'],out['discordId']] and meta.get('displayAlias'):out['name']=meta['displayAlias']
   out.update(tag=meta.get('tag',out['name']),avatar=meta.get('avatar'),roleIds=meta.get('roleIds',[]),license=meta.get('license',''),txAdmin=meta.get('txAdmin',{}),moderationHistory=meta.get('moderationHistory',[]),syncedAt=row['refreshed'])
  return out
 F.member=member
 original_sync=F.sync_member
 def sync_member(uid,discord,name,roles):
  # Original module used positional INSERT; schema gains metadata in v3.
  s=m.settings();groups=['allowlisted' if s['allowlistRole'] in roles else 'nonallowlisted']+[g for g,ids in s['roleMappings'].items() if set(ids)&set(roles) and g in s['groups']]
  if os.getenv('BOOTSTRAP_MANAGEMENT_ROLE') in roles:groups.append('management')
  with m.conn() as c:
   old=c.execute('SELECT metadata_json FROM members WHERE id=?',(uid,)).fetchone();metadata=json.loads(old[0]) if old else {};metadata['roleIds']=roles
   c.execute('INSERT INTO members(id,discord,name,groups_json,allowlisted,linked,refreshed,metadata_json) VALUES(?,?,?,?,?,1,?,?) ON CONFLICT(id) DO UPDATE SET discord=excluded.discord,name=excluded.name,groups_json=excluded.groups_json,allowlisted=excluded.allowlisted,linked=1,refreshed=excluded.refreshed,metadata_json=excluded.metadata_json',(uid,discord,name,json.dumps(groups),int('allowlisted'in groups),int(time.time()),json.dumps(metadata)))
  F.track_membership(uid,'allowlisted'in groups)
 F.sync_member=sync_member
 original_eligibility=F.eligibility
 def eligibility(u,key):
  reason=original_eligibility(u,key)
  if reason:return reason
  role_ids=set(member(u['id']).get('roleIds',[]));targets=set(m.settings()['forms'][key].get('targetRoles',[]))
  if role_ids&targets:return 'You already hold the target Discord role'
  return ''
 F.eligibility=eligibility
 original_view=F.view
 def view(u):
  result=original_view(u);p=m.permissions(u)
  with m.conn() as c:
   result['guildMembers']=[member(r[0]) for r in c.execute('SELECT id FROM members ORDER BY name')] if 'users.view'in p or 'tickets.participants'in p else []
   result['dmLogs']=[dict(r) for r in c.execute('SELECT id,target,text,attempts,next_at,status FROM outbox ORDER BY id DESC LIMIT 500')] if 'notifications.view'in p else []
   result['integrationJobs']=[{**dict(r),'data':json.loads(r['data'])} for r in c.execute('SELECT * FROM integration_jobs ORDER BY id DESC LIMIT 100')] if 'integrations.edit'in p else []
  # Existing collection queries never return private cases to ticket-only staff.
  result['records'] += [r for r in m.records('appeal') if r['owner']==u['id'] or 'appeals.view'in p]
  for t in result['records']:
   if t['kind']=='ticket' and t.get('escalation'):
    target=t['escalation']['group']
    if target not in u['groups'] and 'management'not in u['groups'] and t['owner']!=u['id'] and u['id']not in t['participants']:t['_hide']=True
  result['records']=[r for r in result['records'] if not r.pop('_hide',False)]
  result['sync']=dict(SYNC_STATUS);result['integrations']['txadmin']=bool(os.getenv('TXADMIN_STATUS_URL'));result['settings']['groups']={k:v for k,v in result['settings'].get('groups',{}).items()} if 'groups.edit'in p else {}
  return result
 F.view=view
 original_queue=F.queue_dm
 def queue_dm(uid,text,event=None):
  s=m.settings()
  if not s.get('dmEnabled',True) or event and not s['dmEvents'].get(event,True):return None
  # Discord content limit: split long application feedback without truncating it.
  first=None
  for start in range(0,len(text),1900):
   id=original_queue(uid,text[start:start+1900]);first=first or id
  return first
 F.queue_dm=queue_dm
 original_mutate=F.mutate
 def mutate(u,path,d):
  # Serialize read-modify-write transactions so simultaneous replies cannot overwrite.
  if path in ['/api/refresh','/api/discord/sync-members']:
   if path.endswith('sync-members'):F.need(u,'users.sync')
   else:F.need(u,'portal.refresh')
   if not m.DEMO:
    member_data=m.discord('guilds/'+os.environ['DISCORD_GUILD_ID']+'/members/'+u['discordId']);sync_member(u['id'],u['discordId'],u['name'],member_data['roles'])
   if 'users.sync'in m.permissions(u):sync_guild()
   return {'ok':True}
  if path=='/api/server/status':F.need(u,'server.view');return live_status()
  with m.conn():return action(u,path,d,original_mutate)
 F.mutate=mutate
 # Add OAuth compatibility URLs and an authenticated server status endpoint.
 original_login=m.Handler.login;original_session=m.Handler.session
 def login(self,u):
  sid=__import__('secrets').token_urlsafe(32);csrf=__import__('secrets').token_urlsafe(32)
  with m.conn() as c:
   c.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),));c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(sid,u['id'],int(time.time())+8*3600,csrf))
  return original_login(self,{**u,'sid':sid})
 def active_session(self):
  u=original_session(self)
  if not u:return None
  try:
   from http.cookies import SimpleCookie
   import base64
   token=SimpleCookie(self.headers.get('Cookie',''))['session'].value.split('.')[0];signed=json.loads(base64.urlsafe_b64decode(token));sid=signed['sid']
   with m.conn() as c:r=c.execute('SELECT * FROM sessions WHERE id=? AND owner=? AND expires>?',(sid,u['id'],time.time())).fetchone()
   if not r:return None
   u['csrfToken']=r['csrf'];u['sessionId']=sid;return u
  except (ValueError,KeyError):return None
 m.Handler.login=login;m.Handler.session=active_session
 original_post=m.Handler.post
 def protected_post(self):
  if self.path!='/api/demo':
   u=self.session()
   if not u:return self.output({'error':'Sign in required'},401)
   if not __import__('hmac').compare_digest(self.headers.get('X-CSRF-Token',''),u['csrfToken']):return self.output({'error':'Invalid CSRF token; refresh the portal'},403)
   if self.path=='/api/logout':
    with m.conn() as c:c.execute('DELETE FROM sessions WHERE id=?',(u['sessionId'],))
  return original_post(self)
 m.Handler.post=protected_post
 original_get=m.Handler.do_GET
 def get(self):
  path=urllib.parse.urlparse(self.path).path
  if path=='/auth/discord/callback':self.path=self.path.replace('/auth/discord/callback','/auth/callback',1)
  if path=='/api/server/status':
   u=self.session()
   if not u:return self.output({'error':'Sign in required'},401)
   try:return self.output(F.mutate(u,'/api/server/status',{}))
   except PermissionError:return self.output({'error':'Permission required'},403)
  if path=='/auth/logout':
   u=self.session()
   if u:
    with m.conn() as c:c.execute('DELETE FROM sessions WHERE id=?',(u['sessionId'],))
   self.send_response(302);self.send_header('Location','/');self.send_header('Set-Cookie','session=; Max-Age=0; HttpOnly; SameSite=Lax; Path=/');self.end_headers();return
  return original_get(self)
 m.Handler.do_GET=get
 # Keep session roles derived from current member records, not client input.
 m.permissions=lambda u:set(F.PERMISSIONS) if 'management'in u.get('groups',[]) else set(p for g in u.get('groups',[]) for p in m.settings()['groups'].get(g,[]))

SYNC_STATUS={'lastSync':None,'state':'Not synced','count':0}
def sync_guild():
 if not os.getenv('DISCORD_BOT_TOKEN') or not os.getenv('DISCORD_GUILD_ID'):raise ValueError('Discord bot and guild must be configured')
 if not SYNC_LOCK.acquire(blocking=False):return {'state':'Already syncing'}
 try:
  after='0';count=0
  while True:
   members=M.discord('guilds/'+os.environ['DISCORD_GUILD_ID']+'/members?limit=1000&after='+after)
   if not isinstance(members,list):raise ValueError('Invalid guild response')
   with M.conn():
    for item in members:
     discord=item['user']['id'];uid=F.resolve(discord);name=item.get('nick') or item['user'].get('global_name') or item['user']['username'];F.sync_member(uid,discord,name,item.get('roles',[]))
     with M.conn() as c:
      row=c.execute('SELECT metadata_json FROM members WHERE id=?',(uid,)).fetchone();meta=json.loads(row[0]);meta.update(tag=item['user']['username'],avatar=item['user'].get('avatar'));c.execute('UPDATE members SET metadata_json=? WHERE id=?',(json.dumps(meta),uid))
     count+=1
   if len(members)<1000:break
   after=members[-1]['user']['id']
  SYNC_STATUS.update(lastSync=int(time.time()),state='Synced',count=count);return dict(SYNC_STATUS)
 except Exception:
  SYNC_STATUS['state']='Sync failed';raise
 finally:SYNC_LOCK.release()
def live_status():
 url=os.getenv('TXADMIN_STATUS_URL')
 if not url:
  bridge=os.getenv('FIVEM_BRIDGE_URL')
  if not bridge:return {'online':False,'configured':False,'name':os.getenv('TXADMIN_SERVER_NAME','FiveM server'),'message':'No bridge or status adapter configured'}
  try:
   req=urllib.request.Request(bridge,data=json.dumps({'action':'status'}).encode(),headers={'Authorization':'Bearer '+os.environ['FIVEM_BRIDGE_TOKEN'],'Content-Type':'application/json'})
   with urllib.request.urlopen(req,timeout=10) as response:payload=json.load(response)
   ingest_telemetry(payload)
   return {'configured':True,'source':'FiveM bridge',**payload}
  except Exception:return {'online':False,'configured':True,'message':'FiveM bridge unreachable'}
 try:
  req=urllib.request.Request(url,headers={'Authorization':'Bearer '+os.getenv('TXADMIN_TOKEN','')})
  with urllib.request.urlopen(req,timeout=10) as r:payload=json.load(r)
  allowed=['online','name','players','maxPlayers','uptime','cpu','memory','updatedAt','members']
  ingest_telemetry(payload)
  return {'configured':True,**{k:payload[k] for k in allowed if k in payload}}
 except Exception:return {'online':False,'configured':True,'message':'Status adapter unreachable'}
def template(event,values):
 text=M.settings()['dmTemplates'].get(event,DM_DEFAULTS.get(event,''))
 for key,value in values.items():text=text.replace('{'+key+'}',str(value))
 return text

def webhook(event,record):
 s=M.settings()
 if s.get('webhooksEnabled') and s.get('webhookEvents',{}).get(event):
  with M.conn() as c:c.execute('INSERT INTO integration_jobs(kind,data,status,attempts,next_at,error) VALUES(?,?,?,0,0,?)',('webhook',json.dumps({'event':event,'id':record.get('id'),'title':record.get('title',record.get('type',''))}),'pending',''))
def role_job(r):
 form=M.settings()['forms'][r['type']];add=form.get('approvalRoleIds',[]);remove=form.get('removalRoleIds',[])
 if add or remove:
  with M.conn() as c:c.execute('INSERT INTO integration_jobs(kind,data,status,attempts,next_at,error) VALUES(?,?,?,0,0,?)',('roles',json.dumps({'owner':r['owner'],'application':r['id'],'add':add,'remove':remove}),'pending',''))
def role_ids(values):
 if not isinstance(values,list) or any(not isinstance(v,str) or not re.fullmatch(r'\d{15,22}',v) for v in values):raise ValueError('Use Discord role IDs as a list')

def action(u,path,d,original):
 p=M.permissions(u);s=M.settings();now=int(time.time())
 if path=='/api/settings':
  changes=d['changes']
  if 'rulesSections'in changes:
   rules=changes['rulesSections']
   if not isinstance(rules,list) or not rules or any(not isinstance(r,dict) or not str(r.get('title','')).strip() or not str(r.get('body','')).strip() for r in rules):raise ValueError('Every rule needs a title and text')
  if 'maintenance'in changes and (not isinstance(changes['maintenance'],dict) or not isinstance(changes['maintenance'].get('enabled'),bool) or not isinstance(changes['maintenance'].get('message'),str)):raise ValueError('Invalid maintenance settings')
  extra={'eyebrow':'branding.edit','season':'branding.edit','maintenance':'branding.edit','aiEnabled':'integrations.edit','webhooksEnabled':'integrations.edit','webhookEvents':'integrations.edit','dmEnabled':'integrations.edit','dmEvents':'integrations.edit','dmTemplates':'integrations.edit'}
  for key,value in changes.items():
   if key in extra:F.need(u,extra[key])
  if 'season'in changes and changes['season']not in ['standard','easter','halloween','christmas','newyear']:raise ValueError('Unknown seasonal theme')
  if 'forms'in changes:
   old=s['forms']
   for key,form in changes['forms'].items():
    for field in ['targetRoles','approvalRoleIds','removalRoleIds']:
     role_ids(form.get(field,[]))
     if form.get(field,[])!=old.get(key,{}).get(field,[]):F.need(u,'applications.roles')
  if 'roleMappings'in changes:
   for ids in changes['roleMappings'].values():role_ids(ids)
  if 'dmExcludedRoles'in changes:role_ids(changes['dmExcludedRoles'])
  native={k:v for k,v in changes.items() if k not in extra}
  if native:original(u,path,{'changes':native})
  if any(k in extra for k in changes):
   updated=M.settings();updated.update({k:v for k,v in changes.items() if k in extra})
   with M.conn() as c:c.execute('UPDATE settings SET data=?',(json.dumps(updated),))
   M.audit(u,'settings.extended',','.join(k for k in changes if k in extra))
  return {'ok':True}
 if path=='/api/ai-check':
  if not s.get('aiEnabled',True):raise ValueError('AI checking is disabled by Management')
  result=original(u,path,d);r=F.find(d['id'],'application');r.setdefault('aiChecks',{})[str(d['index'])]={**result,'at':now};F.save_record(r);return result
 if path=='/api/dm/retry':
  F.need(u,'notifications.retry')
  with M.conn() as c:c.execute("UPDATE outbox SET status='pending',next_at=0,attempts=0 WHERE id=? AND status IN ('failed','excluded')",(int(d['id']),))
  M.audit(u,'notification.retry',d['id']);return {'ok':True}
 if path=='/api/profile/moderation':
  F.need(u,'users.notes');uid=F.resolve(d['discordId'])
  with M.conn() as c:
   row=c.execute('SELECT metadata_json FROM members WHERE id=?',(uid,)).fetchone();meta=json.loads(row[0]);meta.setdefault('moderationHistory',[]).append({'at':now,'staff':u['name'],'reason':d['reason']});c.execute('UPDATE members SET metadata_json=? WHERE id=?',(json.dumps(meta),uid))
  M.audit(u,'profile.moderation',uid);return {'ok':True}
 if path=='/api/create' and d['kind']=='appeal':
  a=d['data'];ban=F.find(a['banId'],'ban')
  if ban['owner']!=u['id'] or not ban.get('active'):raise PermissionError('You may only appeal your own active ban')
  if now<ban['appealAt']:raise ValueError('Appeals open '+time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(ban['appealAt'])))
  if not a.get('statement','').strip():raise ValueError('Appeal statement required')
  if any(r['banId']==ban['id'] and r['status']=='Pending' for r in M.records('appeal')):raise ValueError('An appeal for this ban is already pending')
  id=M.put('appeal',u['id'],{'banId':ban['id'],'banReason':ban['reason'],'statement':a['statement'],'created':now,'status':'Pending'});M.audit(u,'appeal.created',id);webhook('appeal.created',{'id':id});return {'id':id}
 if path=='/api/update':
  r=F.find(d['id']);kind=r['kind'];a=d['action']
  if kind=='ticket':
   if a=='escalate':
    F.need(u,'tickets.escalate');group=d['group']
    if group not in ['admin','management']:raise ValueError('Escalate to Admin or Management')
    if not d.get('reason','').strip():raise ValueError('Escalation reason required')
    r['escalation']={'group':group,'reason':d['reason'],'staff':u['name'],'at':now};F.save_record(r);M.audit(u,'ticket.escalated',r['id']);webhook('ticket.escalated',r);return {'ok':True}
   if r.get('escalation') and r['escalation']['group'] not in u['groups'] and 'management'not in u['groups'] and u['id']!=r['owner'] and u['id']not in r['participants']:raise PermissionError('This ticket is restricted to its escalation group')
   if a=='status' and d['status']=='Resolved':
    if not d.get('reason','').strip():raise ValueError('Closure reason is required')
    result=original(u,path,d);r=F.find(r['id']);r['closure']={'reason':d['reason'],'staff':u['name'],'at':now};F.save_record(r);F.queue_dm(r['owner'],template('ticketClosed',{**r,'staff':u['name'],'reason':d['reason']}),'ticketClosed');webhook('ticket.closed',r);return result
   if a=='evidence' and d.get('evidenceType','External Link') not in ['Video Clip','Photo / Screenshot','External Link']:raise ValueError('Invalid evidence type')
  if kind=='case':
   if a=='details':
    F.need(u,'cases.edit')
    if not d.get('title','').strip() or d['status']not in ['Open','Under review','Awaiting response','Resolved'] or d['priority']not in ['Normal','High','Urgent']:raise ValueError('Invalid case settings')
    r.update(title=d['title'],summary=d['summary'],status=d['status'],priority=d['priority']);F.save_record(r);M.audit(u,'case.updated',r['id']);return {'ok':True}
   if a=='evidence':
    F.need(u,'cases.edit')
    if not d['url'].startswith(('https://','http://')):raise ValueError('Invalid evidence URL')
    r['evidence'].append({'url':d['url'],'label':d['label'],'type':d.get('evidenceType','External Link'),'at':now,'author':u['name']});F.save_record(r);M.audit(u,'case.evidence',r['id']);return {'ok':True}
  if kind=='appeal':
   F.need(u,'appeals.review')
   if d['status']not in ['Approved','Denied'] or not d.get('reason','').strip():raise ValueError('Decision and reason required')
   if r['status']!='Pending':raise ValueError('Appeal already decided')
   if d['status']=='Approved':
    F.need(u,'bans.revoke');original(u,'/api/update',{'id':r['banId'],'action':'revoke'})
   r.update(status=d['status'],decisionReason=d['reason'],reviewedBy=u['name'],reviewedAt=now);F.save_record(r);F.queue_dm(r['owner'],'Ban appeal #'+str(r['id'])+' '+d['status']+'\n'+d['reason']);M.audit(u,'appeal.'+d['status'],r['id']);return {'ok':True}
  if kind=='application' and a!='feedback':
   oldstatus=r['status'];result=original(u,path,{**d,'notify':False});r=F.find(r['id'])
   if d['status']=='Accepted' and oldstatus!='Accepted':role_job(r)
   event='applicationAccepted' if d['status']=='Accepted' else 'applicationRejected' if d['status']=='Rejected' else None
   if event and d.get('notify'):F.queue_dm(r['owner'],template(event,{**r,'reason':d.get('reason','')}),event)
   webhook('application.'+d['status'].lower(),r);return result
 result=original(u,path,d)
 if path=='/api/create':
  r=F.find(result['id'])
  if r['kind']=='case':
   if not d['data'].get('title','').strip() or d['data'].get('priority','Normal') not in ['Normal','High','Urgent']:raise ValueError('Valid case title and priority required')
   r.update(priority=d['data'].get('priority','Normal'),summary=d['data'].get('summary',''),status='Open',evidence=[],overseeing=[u['id']]);F.save_record(r)
  if r['kind']=='ticket' and d['data'].get('playerName') and d['data'].get('target'):
   with M.conn() as c:
    row=c.execute('SELECT metadata_json FROM members WHERE id=?',(r['owner'],)).fetchone();meta=json.loads(row[0]);meta['displayAlias']=str(d['data']['playerName']);c.execute('UPDATE members SET metadata_json=? WHERE id=?',(json.dumps(meta),r['owner']))
  webhook(r['kind']+'.created',r)
 if path=='/api/update' and d['action']=='evidence':
  r=F.find(d['id']);r['evidence'][-1]['type']=d.get('evidenceType','External Link');F.save_record(r)
 return result

def process_jobs():
 with M.conn() as c:rows=[dict(r) for r in c.execute("SELECT * FROM integration_jobs WHERE status='pending' AND next_at<=? ORDER BY id LIMIT 5",(time.time(),))]
 for job in rows:
  data=json.loads(job['data'])
  try:
   if job['kind']=='roles':
    guild=os.environ['DISCORD_GUILD_ID'];discord=F.member(data['owner'])['discordId']
    for verb,key in [('PUT','add'),('DELETE','remove')]:
     for role in data[key]:
      req=urllib.request.Request('https://discord.com/api/v10/guilds/'+guild+'/members/'+discord+'/roles/'+role,method=verb,headers={'Authorization':'Bot '+os.environ['DISCORD_BOT_TOKEN']})
      with urllib.request.urlopen(req,timeout=15):pass
    member=M.discord('guilds/'+guild+'/members/'+discord);F.sync_member(data['owner'],discord,F.member(data['owner'])['name'],member['roles'])
   elif job['kind']=='webhook':
    url=os.getenv('WEBHOOK_'+data['event'].replace('.','_').upper())
    if not url:raise ValueError('Webhook URL is not configured')
    req=urllib.request.Request(url,data=json.dumps({'content':data['event']+' #'+str(data['id'])+' '+data['title'],'allowed_mentions':{'parse':[]}}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=15):pass
   with M.conn() as c:c.execute("UPDATE integration_jobs SET status='sent',error='' WHERE id=?",(job['id'],))
  except Exception as exc:
   with M.conn() as c:c.execute('UPDATE integration_jobs SET attempts=attempts+1,status=?,next_at=?,error=? WHERE id=?',('failed' if job['attempts']>=7 else 'pending',int(time.time())+min(3600,30*2**job['attempts']),type(exc).__name__,job['id']))
def periodic_sync():
 last=0
 while True:
  try:
   if os.getenv('DISCORD_BOT_TOKEN') and time.time()-last>max(60,int(os.getenv('GUILD_SYNC_SECONDS','300'))):sync_guild();last=time.time()
   process_jobs()
  except Exception:pass
  time.sleep(5)

def ingest_telemetry(payload):
 clean=[]
 for item in payload.get('members',[]):
  if not isinstance(item,dict):continue
  discord=item.get('discordId')
  if not discord or not re.fullmatch(r'\d{15,22}',str(discord)):continue
  uid=F.resolve(str(discord));allowed=['playtime','warns','bans','banHistory','lastSeen']
  with M.conn() as c:
   row=c.execute('SELECT metadata_json FROM members WHERE id=?',(uid,)).fetchone();meta=json.loads(row[0]);stats=item.get('txAdmin',item);meta.setdefault('txAdmin',{}).update({k:stats[k] for k in allowed if k in stats})
   if item.get('license'):meta['license']=str(item['license'])
   c.execute('UPDATE members SET metadata_json=? WHERE id=?',(json.dumps(meta),uid))
  clean.append({k:item[k] for k in ['name','discordId','serverId'] if k in item})
 payload['members']=clean
