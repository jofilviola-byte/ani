import time, threading, smtplib, ssl, urllib.request, math
from email.message import EmailMessage
import os, json, secrets, hashlib, hmac, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from http.cookies import SimpleCookie
from datetime import datetime, timedelta, timezone
ROOT=Path(__file__).resolve().parent
import psycopg
from psycopg.rows import dict_row
from db_schema import initialize

def db():
 return psycopg.connect(os.environ['DATABASE_URL'], sslmode='require', connect_timeout=10, row_factory=dict_row, options='-c search_path=ani,pg_catalog')

initialize(db)
LIMITS={}; LOCK=threading.Lock()
def limited(key):
 with LOCK:
  t=time.time(); a=[x for x in LIMITS.get(key,[]) if t-x<300]; LIMITS[key]=a+[t]; return len(a)>=10
def mail(to,subject,body):
 host=os.environ.get('ANI_SMTP_HOST');
 if not host: return False
 msg=EmailMessage(); msg['From']=os.environ['ANI_SMTP_FROM']; msg['To']=to; msg['Subject']=subject; msg.set_content(body)
 with smtplib.SMTP(host,int(os.environ.get('ANI_SMTP_PORT','587')),timeout=15) as server:
  server.starttls(context=ssl.create_default_context())
  if os.environ.get('ANI_SMTP_USER'): server.login(os.environ['ANI_SMTP_USER'],os.environ['ANI_SMTP_PASSWORD'])
  server.send_message(msg)
 return True
def now(): return datetime.now(timezone.utc)
def password(p,s): return hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),600000).hex()
SCHEMA={'crops':{'name':'text','area':'number','yield':'number','price':'number','stage':['Planning','Planted','Growing','Harvesting','Harvested'],'date':'date'},'finances':{'name':'text','type':['Income','Expense'],'amount':'number','date':'date','category':['Seeds','Fertilizer','Labor','Equipment','Transport','Sales','Other']},'harvests':{'name':'text','quantity':'number','price':'number','date':'date'},'inventory':{'name':'text','quantity':'number','unit':'text','minimum':'number'},'tasks':{'name':'text','date':'date','status':['Pending','Done'],'priority':['Normal','High']},'journal':{'name':'text','date':'date','notes':'text'}}
SCHEMA.update({'farms': {'name': 'text', 'area': 'number', 'location': 'text', 'latitude': 'text', 'longitude': 'text'}, 'marketprices': {'name': 'text', 'price': 'number', 'unit': 'text', 'source': 'text', 'date': 'date'}, 'listings': {'name': 'text', 'quantity': 'number', 'price': 'number', 'contact': 'text', 'status': ['Available', 'Sold']}, 'sensors': {'name': 'text', 'moisture': 'number', 'temperature': 'number', 'date': 'date'}, 'diagnoses': {'name': 'text', 'notes': 'text', 'date': 'date'}})
SCHEMA["farms"]["boundary"]="text"
for kind in list(SCHEMA):
 if kind not in ("farms",): SCHEMA[kind]["farm"]="text"
def validate(kind,data):
 if kind not in SCHEMA or not isinstance(data,dict): raise ValueError('Invalid record')
 out={}
 for k,t in SCHEMA[kind].items():
  v=data.get(k, "Default farm" if k=="farm" else "[]" if k=="boundary" else None)
  if t=='number':
   v=float(v); assert 0<=v<=1e12
  elif t=='date': v=datetime.strptime(v,'%Y-%m-%d').date().isoformat()
  elif t=='text':
   assert isinstance(v,str) and 0<len(v.strip())<=4000; v=v.strip()
  else: assert v in t
  if k=='moisture': assert v<=100
  if k=='latitude': assert -90<=float(v)<=90
  if k=='longitude': assert -180<=float(v)<=180
  if k=='boundary':
   pts=json.loads(v); assert isinstance(pts,list) and len(pts)<=100 and all(isinstance(q,list) and len(q)==2 and -90<=float(q[0])<=90 and -180<=float(q[1])<=180 for q in pts)
  out[k]=v
 return out
class Handler(BaseHTTPRequestHandler):
 def send(self,data,status=200,cookie=None):
  b=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Length',str(len(b)))
  if cookie:self.send_header('Set-Cookie',cookie)
  self.end_headers(); self.wfile.write(b)
 def token(self):
  try:return SimpleCookie(self.headers.get('Cookie',''))['ani'].value
  except:return ''
 def user(self,c):return c.execute('SELECT users.id,name,email FROM users JOIN sessions ON users.id=sessions.uid WHERE token=%s AND expires>%s',(self.token(),now().isoformat())).fetchone()
 def do_GET(self):
  if self.path=="/healthz":
   try:
    with db() as c: c.execute("SELECT 1").fetchone()
    return self.send({"ok":True})
   except psycopg.Error: return self.send({"ok":False},503)
  if self.path in ("/sw.js","/manifest.json","/upgrade.js","/map.js","/weather.js","/icon.svg"):
   b=(ROOT/self.path[1:]).read_bytes(); self.send_response(200); self.send_header("Content-Type","application/javascript" if self.path.endswith("js") else "image/svg+xml" if self.path.endswith("svg") else "application/manifest+json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
  if self.path=='/':
   b=(ROOT/'index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
  with db() as c:
   u=self.user(c)
   if self.path=='/api/me':return self.send(dict(u) if u else None)
   if not u:return self.send({'error':'Sign in first'},401)
   if self.path=='/api/status':return self.send({'email':bool(os.environ.get('ANI_SMTP_HOST')),'verified':bool(c.execute('SELECT 1 FROM verified WHERE uid=%s',(u['id'],)).fetchone()),'prices':bool(os.environ.get('ANI_PRICE_FEED')),'ai':bool(os.environ.get('OPENAI_API_KEY'))})
   if self.path=='/api/devices':return self.send([dict(r) for r in c.execute('SELECT id,name,farm FROM devices WHERE uid=%s',(u['id'],))])
   if self.path=='/api/liveprices':
    url=os.environ.get('ANI_PRICE_FEED')
    if not url:return self.send({'error':'No verified price feed configured'},503)
    try:
     with urllib.request.urlopen(url,timeout=12) as f: rows=json.loads(f.read(1000000))
     return self.send([validate('marketprices',r) for r in rows][:500])
    except Exception:return self.send({'error':'Price feed unavailable or invalid'},502)
   if self.path=='/api/marketplace':return self.send([dict(id=r['id'],**json.loads(r['data'])) for r in c.execute("SELECT * FROM records WHERE kind='listings'") if json.loads(r['data']).get('status')=='Available'])
   if self.path=='/api/records':return self.send([dict(id=r['id'],kind=r['kind'],**json.loads(r['data'])) for r in c.execute('SELECT * FROM records WHERE uid=%s ORDER BY id DESC',(u['id'],))])
  self.send({'error':'Not found'},404)
 def do_POST(self):
  try:
   if self.headers.get('Origin') and self.headers['Origin'] not in ('http://'+self.headers['Host'],'https://'+self.headers['Host']):return self.send({'error':'Invalid origin'},403)
   n=int(self.headers.get('Content-Length',0)); assert 0<n<=6000000
   v=json.loads(self.rfile.read(n)); p=self.path
   with db() as c:
    if p in ('/api/register','/api/login','/api/recover','/api/resetpassword') and limited(self.headers.get("X-Real-IP",self.client_address[0]) if os.environ.get("ANI_TRUST_PROXY")=="1" else self.client_address[0]):return self.send({'error':'Too many attempts; try again in five minutes'},429)
    if p=='/api/recover':
     account=c.execute('SELECT id,email FROM users WHERE email=%s',(v['email'].strip().lower(),)).fetchone()
     if account and os.environ.get('ANI_SMTP_HOST'):
      token=secrets.token_urlsafe(32); c.execute('INSERT INTO account_tokens VALUES(%s,%s,%s,%s)',(hashlib.sha256(token.encode()).hexdigest(),account['id'],'reset',(now()+timedelta(minutes=30)).isoformat())); mail(account['email'],'ANI password recovery','Enter this code in ANI: '+token)
     return self.send({'ok':True})
    if p=='/api/resetpassword':
     token=hashlib.sha256(v['token'].encode()).hexdigest(); a=c.execute("SELECT uid FROM account_tokens WHERE token=%s AND purpose='reset' AND expires>%s",(token,now().isoformat())).fetchone(); assert a and 8<=len(v['password'])<=256
     salt=secrets.token_hex(16); c.execute('UPDATE users SET password=%s WHERE id=%s',(salt+':'+password(v['password'],salt),a['uid'])); c.execute('DELETE FROM sessions WHERE uid=%s',(a['uid'],)); c.execute('DELETE FROM account_tokens WHERE uid=%s',(a['uid'],)); return self.send({'ok':True})
    if p=='/api/sensor':
     secret=self.headers.get('Authorization','').removeprefix('Bearer '); a=c.execute('SELECT * FROM devices WHERE secret=%s',(hashlib.sha256(secret.encode()).hexdigest(),)).fetchone()
     if not a:return self.send({'error':'Invalid device token'},401)
     data=validate('sensors',dict(name=a['name'],farm=a['farm'],moisture=v['moisture'],temperature=v['temperature'],date=now().date().isoformat())); c.execute('INSERT INTO records(uid,kind,data) VALUES(%s,%s,%s)',(a['uid'],'sensors',json.dumps(data))); return self.send({'ok':True})
    if p in ('/api/register','/api/login'):
     email=v['email'].strip().lower(); pw=v['password']; assert re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) and len(email)<=254 and 8<=len(pw)<=256
     if p.endswith('register'):
      name=v['name'].strip(); assert 0<len(name)<=100; salt=secrets.token_hex(16); uid=c.execute('INSERT INTO users(email,name,password) VALUES(%s,%s,%s) RETURNING id',(email,name,salt+':'+password(pw,salt))).fetchone()['id']
     else:
      u=c.execute('SELECT * FROM users WHERE email=%s',(email,)).fetchone()
      if not u:return self.send({'error':'Invalid credentials'},401)
      salt,ph=u['password'].split(':');
      if not hmac.compare_digest(ph,password(pw,salt)):return self.send({'error':'Invalid credentials'},401)
      uid=u['id']
     token=secrets.token_urlsafe(32); c.execute('DELETE FROM sessions WHERE expires<=%s',(now().isoformat(),)); c.execute('INSERT INTO sessions VALUES(%s,%s,%s)',(token,uid,(now()+timedelta(days=7)).isoformat())); c.commit(); return self.send({'ok':True},cookie='ani='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=604800'+('; Secure' if os.environ.get('ANI_HTTPS')=='1' else ''))
    u=self.user(c)
    if not u:return self.send({'error':'Sign in first'},401)
    if p=='/api/logout':c.execute('DELETE FROM sessions WHERE token=%s',(self.token(),)); c.commit(); return self.send({'ok':True},cookie='ani=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict'+('; Secure' if os.environ.get('ANI_HTTPS')=='1' else ''))
    if p=='/api/device':
     token=secrets.token_urlsafe(32); name=v['name'].strip(); farm=v['farm'].strip(); assert name and farm and len(name)<=100 and len(farm)<=100
     c.execute('INSERT INTO devices(uid,name,farm,secret) VALUES(%s,%s,%s,%s)',(u['id'],name,farm,hashlib.sha256(token.encode()).hexdigest())); return self.send({'token':token})
    if p=='/api/revoke':
     c.execute('DELETE FROM devices WHERE uid=%s AND id=%s',(u['id'],v['id'])); return self.send({'ok':True})
    if p=='/api/verifyrequest':
     if not os.environ.get('ANI_SMTP_HOST'):return self.send({'error':'Email delivery not configured'},503)
     token=secrets.token_urlsafe(24); c.execute('INSERT INTO account_tokens VALUES(%s,%s,%s,%s)',(hashlib.sha256(token.encode()).hexdigest(),u['id'],'verify',(now()+timedelta(minutes=30)).isoformat())); mail(u['email'],'ANI email verification','Enter this code in ANI: '+token); return self.send({'ok':True})
    if p=='/api/verify':
     token=hashlib.sha256(v['token'].encode()).hexdigest(); a=c.execute("SELECT uid FROM account_tokens WHERE token=%s AND uid=%s AND purpose='verify' AND expires>%s",(token,u['id'],now().isoformat())).fetchone(); assert a; c.execute('INSERT INTO verified VALUES(%s) ON CONFLICT DO NOTHING',(u['id'],)); c.execute('DELETE FROM account_tokens WHERE token=%s',(token,)); return self.send({'ok':True})
    if p=='/api/restore':
     rows=v['records']; assert isinstance(rows,list) and len(rows)<=5000
     clean=[(u['id'],r['kind'],json.dumps(validate(r['kind'],r))) for r in rows]; c.cursor().executemany('INSERT INTO records(uid,kind,data) VALUES(%s,%s,%s)',clean); return self.send({'ok':True})
    if p=='/api/profile':
     name=v['name'].strip(); assert 0<len(name)<=100; c.execute('UPDATE users SET name=%s WHERE id=%s',(name,u['id']))
    elif p=='/api/diagnose':
     import urllib.request, urllib.error, http.client
     key=os.environ.get('OPENAI_API_KEY', '').strip()
     if not key:return self.send({'error':'Configure OPENAI_API_KEY on the server first'},503)
     photo=v['photo']; assert re.fullmatch(r'data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+',photo)
     payload={'model':(os.environ.get('ANI_AI_MODEL','').strip() or 'gpt-4.1-mini'),'messages':[{'role':'user','content':[{'type':'text','text':'Describe visible crop symptoms, possible causes, uncertainty, and safe next steps. Do not give pesticide dosages. Recommend local agricultural expert confirmation.'},{'type':'image_url','image_url':{'url':photo}}]}],'max_completion_tokens':600}
     req=urllib.request.Request('https://api.openai.com/v1/chat/completions',json.dumps(payload).encode(),{'Authorization':'Bearer '+key,'Content-Type':'application/json'})
     try:
      with urllib.request.urlopen(req,timeout=45) as response:
       result=json.load(response)
      assessment=result['choices'][0]['message']['content']
      if not isinstance(assessment,str) or not assessment.strip():
       raise ValueError('empty assessment')
     except urllib.error.HTTPError as exc:
      try:
       error=json.loads(exc.read(16384)).get('error',{})
       code=error.get('code') or error.get('type')
      except (ValueError, AttributeError, OSError, http.client.HTTPException):
       code=None
      finally:
       exc.close()
      known={'insufficient_quota','rate_limit_exceeded','invalid_api_key','model_not_found','invalid_image','invalid_image_format','invalid_image_url','unsupported_parameter','invalid_request_error'}
      code=code if isinstance(code,str) and code in known else 'unclassified'
      self.log_error('Crop Doctor: provider HTTP %s code=%s',exc.code,code)
      if code=='insufficient_quota':
       message='Crop Doctor has no API quota available. The farm administrator should check OpenAI API billing and limits.'
      elif exc.code==401:
       message='OpenAI rejected the server API key. Check OPENAI_API_KEY in Railway.'
      elif exc.code in (403,404) or code=='model_not_found':
       message='OpenAI denied access to the requested resource. Check the API project permissions and ANI_AI_MODEL.'
      elif exc.code==429:
       message='OpenAI is limiting requests. Try again later or check the API project limits.'
      elif code in ('invalid_image','invalid_image_format','invalid_image_url'):
       message='OpenAI could not read this photo. Try a different JPEG, PNG, or WebP image.'
      elif exc.code==400:
       message='OpenAI rejected the assessment request. Check the photo format and configured vision model.'
      else:
       message='OpenAI could not complete the assessment. Try again later.'
      return self.send({'error':message},502)
     except (TimeoutError,urllib.error.URLError,OSError,http.client.HTTPException) as exc:
      timeout=isinstance(getattr(exc,'reason',exc),TimeoutError)
      self.log_error('Crop Doctor: %s','provider timeout' if timeout else 'provider connection failed')
      return self.send({'error':'Crop Doctor timed out. Try again.' if timeout else 'Crop Doctor could not reach OpenAI. Try again later.'},504 if timeout else 502)
     except (ValueError,KeyError,IndexError,TypeError):
      self.log_error('Crop Doctor: invalid provider response')
      return self.send({'error':'OpenAI returned no usable assessment. Try again.'},502)
     return self.send({'text':assessment})
    elif p=='/api/save':
     kind=v['kind']; data=json.dumps(validate(kind,v['data'])); rid=v.get('id'); key=v.get('mutation'); old=c.execute('SELECT result FROM mutations WHERE uid=%s AND key=%s',(u['id'],key)).fetchone() if key else None
     if old:return self.send(json.loads(old['result']))
     if rid:
      if not c.execute('UPDATE records SET data=%s WHERE id=%s AND uid=%s AND kind=%s',(data,rid,u['id'],kind)).rowcount:return self.send({'error':'Record not found'},404)
     else:rid=c.execute('INSERT INTO records(uid,kind,data) VALUES(%s,%s,%s) RETURNING id',(u['id'],kind,data)).fetchone()['id']
     result={'ok':True,'id':rid}
     if key:c.execute('INSERT INTO mutations VALUES(%s,%s,%s)',(u['id'],key,json.dumps(result)))
     c.commit(); return self.send(result)
    elif p=='/api/delete':
     if not c.execute('DELETE FROM records WHERE id=%s AND uid=%s',(v['id'],u['id'])).rowcount:return self.send({'error':'Record not found'},404)
    else:return self.send({'error':'Not found'},404)
    c.commit(); return self.send({'ok':True})
  except psycopg.OperationalError:self.send({'error':'Database temporarily unavailable'},503)
  except psycopg.IntegrityError:self.send({'error':'Email already registered'},409)
  except (ValueError,KeyError,TypeError,AssertionError,AttributeError,OverflowError):self.send({'error':'Check your input. Passwords need at least 8 characters.'},400)
if __name__=='__main__':
 host=os.environ.get('ANI_HOST','127.0.0.1'); port=int(os.environ.get('PORT','8000')); server=ThreadingHTTPServer((host,port),Handler); print(f'ANI is running at http://{host}:{port}',flush=True); server.serve_forever()
