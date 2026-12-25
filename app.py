import os, sqlite3, secrets, hashlib, hmac, re, time
from contextlib import contextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DB=os.environ.get('MEDKEY_DB',str(ROOT/'medkey.db'))
app=FastAPI(title='MEDKEY prototype')
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
@contextmanager
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
 try:
  yield c; c.commit()
 except: c.rollback(); raise
 finally: c.close()
def pw(s):
 salt=secrets.token_hex(16); return salt+':'+hashlib.scrypt(s.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def check(s,h):
 try:
  salt,digest=h.split(':'); return hmac.compare_digest(hashlib.scrypt(s.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex(),digest)
 except: return False
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS hospitals(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, location TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, password TEXT NOT NULL); CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, uhid TEXT UNIQUE NOT NULL, name TEXT NOT NULL, phone TEXT NOT NULL, password TEXT NOT NULL, hospital_id INTEGER NOT NULL REFERENCES hospitals(id), created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, patient_id INTEGER REFERENCES patients(id), hospital_id INTEGER REFERENCES hospitals(id), diagnosis TEXT NOT NULL, medication TEXT NOT NULL, notes TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS grants(patient_id INTEGER REFERENCES patients(id),hospital_id INTEGER REFERENCES hospitals(id),created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(patient_id,hospital_id)); CREATE TABLE IF NOT EXISTS requests(patient_id INTEGER REFERENCES patients(id),hospital_id INTEGER REFERENCES hospitals(id),status TEXT DEFAULT 'pending',created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(patient_id,hospital_id)); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, role TEXT NOT NULL, actor INTEGER, expires INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, actor TEXT, action TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);''')
  if not c.execute("SELECT 1 FROM settings WHERE key='admin_hash'").fetchone():
   password=os.environ.get('MEDKEY_ADMIN_PASSWORD')
   if password and len(password)>=10: c.execute("INSERT INTO settings VALUES('admin_hash',?)",(pw(password),))
  c.execute("INSERT OR IGNORE INTO settings VALUES('uhid_prefix','MK')")
init()
def audit(c,actor,action): c.execute('INSERT INTO audit(actor,action) VALUES(?,?)',(actor,action))
def auth(req,roles):
 token=req.cookies.get('medkey','') or req.headers.get('Authorization','').removeprefix('Bearer ')
 with db() as c:
  s=c.execute('SELECT * FROM sessions WHERE token=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),int(time.time()))).fetchone()
  if not s or s['role'] not in roles: raise HTTPException(401,'Please sign in with an authorized account')
  if s['role']=='hospital' and not c.execute('SELECT 1 FROM hospitals WHERE id=? AND active=1',(s['actor'],)).fetchone(): raise HTTPException(403,'Hospital access suspended')
  return dict(s)
def issue(role,actor,response):
 token=secrets.token_urlsafe(32)
 with db() as c: c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),role,actor,int(time.time())+28800)); audit(c,role,'Signed in')
 response.set_cookie('medkey',token,httponly=True,samesite='strict',max_age=28800,secure=os.environ.get('MEDKEY_HTTPS')=='1')
 return {'role':role,'token':token}
class Login(BaseModel):
 role:str; identifier:str=''; password:str
class Hospital(BaseModel):
 code:str; name:str; location:str; password:str
class Patient(BaseModel):
 name:str; phone:str; password:str
class Record(BaseModel):
 diagnosis:str; medication:str; notes:str=''
class Setting(BaseModel):
 prefix:str
class Decision(BaseModel):
 approve:bool
@app.get('/')
def home(): return FileResponse(ROOT/'static/index.html')
@app.get('/api/status')
def status():
 with db() as c: return {'setup_required':not bool(c.execute("SELECT 1 FROM settings WHERE key='admin_hash'").fetchone())}
@app.post('/api/login')
def login(data:Login, response: __import__('fastapi').Response):
 with db() as c:
  if data.role=='admin': row=c.execute("SELECT value password FROM settings WHERE key='admin_hash'").fetchone(); actor=0
  elif data.role=='hospital':
   row=c.execute('SELECT id,password FROM hospitals WHERE code=? AND active=1',(data.identifier.strip(),)).fetchone(); actor=row['id'] if row else None
  elif data.role=='patient':
   row=c.execute('SELECT id,password FROM patients WHERE uhid=?',(data.identifier.strip(),)).fetchone(); actor=row['id'] if row else None
  else: raise HTTPException(400,'Unknown role')
  if not row or not check(data.password,row['password']): raise HTTPException(401,'Invalid credentials')
 return issue(data.role,actor,response)
@app.post('/api/logout')
def logout(request:Request,response:__import__('fastapi').Response):
 token=request.cookies.get('medkey','') or request.headers.get('Authorization','').removeprefix('Bearer ')
 with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),))
 response.delete_cookie('medkey'); return {'ok':True}
@app.get('/api/me')
def me(request:Request):
 s=auth(request,['admin','hospital','patient']); return {'role':s['role']}
@app.get('/api/admin')
def admin(request:Request):
 auth(request,['admin'])
 with db() as c: return {'hospitals':[dict(x) for x in c.execute('SELECT id,code,name,location,active FROM hospitals ORDER BY id DESC')], 'patients':c.execute('SELECT count(*) FROM patients').fetchone()[0], 'records':c.execute('SELECT count(*) FROM records').fetchone()[0], 'prefix':c.execute("SELECT value FROM settings WHERE key='uhid_prefix'").fetchone()[0], 'logs':[dict(x) for x in c.execute('SELECT actor,action,created FROM audit ORDER BY id DESC LIMIT 20')]}
@app.post('/api/admin/hospitals')
def add_hospital(data:Hospital,request:Request):
 auth(request,['admin']); code=data.code.strip().upper()
 if not re.fullmatch(r'[A-Z0-9-]{3,24}',code) or len(data.password)<10 or not data.name.strip() or not data.location.strip(): raise HTTPException(400,'Use a 3–24 character hospital code, name, location and a password of at least 10 characters')
 try:
  with db() as c: c.execute('INSERT INTO hospitals(code,name,location,password) VALUES(?,?,?,?)',(code,data.name.strip(),data.location.strip(),pw(data.password))); audit(c,'admin','Added hospital '+code)
 except sqlite3.IntegrityError: raise HTTPException(409,'Hospital code already exists')
 return {'ok':True}
@app.post('/api/admin/hospitals/{hid}/toggle')
def toggle(hid:int,request:Request):
 auth(request,['admin'])
 with db() as c:
  if not c.execute('SELECT id FROM hospitals WHERE id=?',(hid,)).fetchone(): raise HTTPException(404,'Hospital not found')
  c.execute('UPDATE hospitals SET active=1-active WHERE id=?',(hid,)); audit(c,'admin','Changed hospital access')
 return {'ok':True}
@app.post('/api/admin/settings')
def settings(data:Setting,request:Request):
 auth(request,['admin']); prefix=data.prefix.upper().strip()
 if not re.fullmatch('[A-Z]{2,6}',prefix): raise HTTPException(400,'Prefix must be 2–6 letters')
 with db() as c: c.execute("UPDATE settings SET value=? WHERE key='uhid_prefix'",(prefix,)); audit(c,'admin','Changed future UHID prefix')
 return {'ok':True}
@app.get('/api/hospital')
def hospital(request:Request):
 s=auth(request,['hospital']); hid=s['actor']
 with db() as c:
  return {'hospital':dict(c.execute('SELECT code,name,location FROM hospitals WHERE id=?',(hid,)).fetchone()),'patients':[dict(x) for x in c.execute('SELECT uhid,name,created FROM patients WHERE hospital_id=? ORDER BY id DESC',(hid,))], 'directory':[dict(x) for x in c.execute('SELECT code,name,location FROM hospitals WHERE active=1')], 'records':c.execute('SELECT count(*) FROM records WHERE hospital_id=?',(hid,)).fetchone()[0]}
@app.get('/api/hospital/phone-check')
def phone_check(phone:str,request:Request):
 s=auth(request,['hospital']); p=re.sub(r'\D','',phone)
 if len(p)<8: raise HTTPException(400,'Enter at least 8 digits')
 with db() as c:
  found=c.execute('SELECT count(*) FROM patients WHERE phone=?',(p,)).fetchone()[0]; audit(c,'hospital:'+str(s['actor']),'Checked existing registration')
 return {'possible_match':found>0,'message':'Possible existing registration. Verify identity with the patient.' if found else 'No exact phone match found. This does not guarantee a unique patient.'}
@app.post('/api/hospital/patients')
def add_patient(data:Patient,request:Request):
 s=auth(request,['hospital']); phone=re.sub(r'\D','',data.phone)
 if len(data.name.strip())<2 or not 8<=len(phone)<=15 or len(data.password)<10: raise HTTPException(400,'Enter a name, 8–15 digit phone and password of at least 10 characters')
 with db() as c:
  prefix=c.execute("SELECT value FROM settings WHERE key='uhid_prefix'").fetchone()[0]
  uhid=prefix+'-'+secrets.token_hex(10).upper()
  c.execute('INSERT INTO patients(uhid,name,phone,password,hospital_id) VALUES(?,?,?,?,?)',(uhid,data.name.strip(),phone,pw(data.password),s['actor'])); audit(c,'hospital:'+str(s['actor']),'Registered patient')
 return {'uhid':uhid}
@app.get('/api/hospital/patient/{uhid}')
def get_patient(uhid:str,request:Request):
 s=auth(request,['hospital'])
 with db() as c:
  p=c.execute('SELECT id,uhid,name,hospital_id FROM patients WHERE uhid=?',(uhid,)).fetchone()
  if not p: raise HTTPException(404,'Patient not found')
  allowed=p['hospital_id']==s['actor'] or c.execute('SELECT 1 FROM grants WHERE patient_id=? AND hospital_id=?',(p['id'],s['actor'])).fetchone()
  if not allowed: return {'access':'approval_required','uhid':uhid}
  audit(c,'hospital:'+str(s['actor']),'Viewed patient record')
  return {'access':'granted','patient':{'uhid':p['uhid'],'name':p['name']},'records':[dict(x) for x in c.execute('SELECT r.diagnosis,r.medication,r.notes,r.created,h.name hospital FROM records r JOIN hospitals h ON h.id=r.hospital_id WHERE r.patient_id=? ORDER BY r.id DESC',(p['id'],))]}
@app.post('/api/hospital/patient/{uhid}/request')
def request_access(uhid:str,request:Request):
 s=auth(request,['hospital'])
 with db() as c:
  p=c.execute('SELECT id FROM patients WHERE uhid=?',(uhid,)).fetchone()
  if not p: raise HTTPException(404,'Patient not found')
  c.execute("INSERT INTO requests(patient_id,hospital_id,status) VALUES(?,?,'pending') ON CONFLICT(patient_id,hospital_id) DO UPDATE SET status='pending',created=CURRENT_TIMESTAMP",(p['id'],s['actor'])); audit(c,'hospital:'+str(s['actor']),'Requested patient access')
 return {'ok':True}
@app.post('/api/hospital/patient/{uhid}/records')
def add_record(uhid:str,data:Record,request:Request):
 s=auth(request,['hospital'])
 if not data.diagnosis.strip() or not data.medication.strip(): raise HTTPException(400,'Diagnosis and medication are required')
 with db() as c:
  p=c.execute('SELECT id,hospital_id FROM patients WHERE uhid=?',(uhid,)).fetchone()
  if not p: raise HTTPException(404,'Patient not found')
  if p['hospital_id']!=s['actor'] and not c.execute('SELECT 1 FROM grants WHERE patient_id=? AND hospital_id=?',(p['id'],s['actor'])).fetchone(): raise HTTPException(403,'Patient approval required')
  c.execute('INSERT INTO records(patient_id,hospital_id,diagnosis,medication,notes) VALUES(?,?,?,?,?)',(p['id'],s['actor'],data.diagnosis,data.medication,data.notes)); audit(c,'hospital:'+str(s['actor']),'Added clinical record')
 return {'ok':True}
@app.get('/api/patient')
def patient(request:Request):
 s=auth(request,['patient'])
 with db() as c:
  p=c.execute('SELECT p.uhid,p.name,p.created,h.name hospital FROM patients p JOIN hospitals h ON h.id=p.hospital_id WHERE p.id=?',(s['actor'],)).fetchone()
  return {'patient':dict(p),'record_count':c.execute('SELECT count(*) FROM records WHERE patient_id=?',(s['actor'],)).fetchone()[0], 'last_updated':c.execute('SELECT max(created) FROM records WHERE patient_id=?',(s['actor'],)).fetchone()[0], 'requests':[dict(x) for x in c.execute("SELECT h.id,h.name,h.location,r.created FROM requests r JOIN hospitals h ON h.id=r.hospital_id WHERE r.patient_id=? AND r.status='pending' AND h.active=1",(s['actor'],))], 'grants':[dict(x) for x in c.execute('SELECT h.id,h.name FROM grants g JOIN hospitals h ON h.id=g.hospital_id WHERE g.patient_id=?',(s['actor'],))]}
@app.post('/api/patient/requests/{hid}')
def decide(hid:int,data:Decision,request:Request):
 s=auth(request,['patient'])
 with db() as c:
  if not c.execute("SELECT 1 FROM requests WHERE patient_id=? AND hospital_id=? AND status='pending'",(s['actor'],hid)).fetchone(): raise HTTPException(404,'Request not found')
  c.execute('UPDATE requests SET status=? WHERE patient_id=? AND hospital_id=?',('approved' if data.approve else 'denied',s['actor'],hid))
  if data.approve: c.execute('INSERT OR IGNORE INTO grants(patient_id,hospital_id) VALUES(?,?)',(s['actor'],hid))
  audit(c,'patient','Responded to hospital access request')
 return {'ok':True}
@app.post('/api/patient/grants/{hid}/revoke')
def revoke(hid:int,request:Request):
 s=auth(request,['patient'])
 with db() as c: c.execute('DELETE FROM grants WHERE patient_id=? AND hospital_id=?',(s['actor'],hid)); audit(c,'patient','Revoked hospital access')
 return {'ok':True}
