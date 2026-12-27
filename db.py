from contextlib import contextmanager
from datetime import date, datetime, timezone
import psycopg
from psycopg_pool import ConnectionPool
from threading import Lock
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from core import *

class Store:
    def __init__(self, config):
        self.config=dict(config)
        self._pool=None
        self._pool_lock=Lock()
    @contextmanager
    def connect(self):
        with self._pool_lock:
            if self._pool is None:
                options={**self.config,"row_factory":dict_row,"connect_timeout":10,"prepare_threshold":None}
                self._pool=ConnectionPool(kwargs=options,min_size=0,max_size=4,timeout=15,max_idle=60,check=ConnectionPool.check_connection,open=True)
            pool=self._pool
        with pool.connection() as c:
            yield c
    def log(self,c,actor,action,details):
        c.execute("INSERT INTO hbd.audit(actor,action,details) VALUES(%s,%s,%s)",(actor,action,Jsonb(details,dumps=lambda o:__import__('json').dumps(o,default=str))))
    def bootstrap(self, name, secret):
        with self.connect() as c:
            c.execute("SELECT pg_advisory_xact_lock(9454201)")
            if c.execute("SELECT 1 FROM hbd.users LIMIT 1").fetchone(): return False
            if not secret or secret=="REPLACE_WITH_UNIQUE_LONG_PASSWORD": raise ValueError("Set bootstrap_admin_password in private secrets before first launch.")
            u=c.execute("INSERT INTO hbd.users(username,password_hash,role) VALUES(%s,%s,'admin') RETURNING id",(username(name),password_hash(secret))).fetchone()
            self.log(c,u["id"],"Initial admin created",{"username":name})
            return True
    def authenticate(self,name,p):
        try: name=username(name)
        except ValueError: return None
        with self.connect() as c:
            u=c.execute("SELECT * FROM hbd.users WHERE username=%s FOR UPDATE",(name,)).fetchone()
            if not u or not u["active"]: return None
            now=datetime.now(timezone.utc)
            if u["locked_until"] and u["locked_until"]>now: return None
            if not verify(p,u["password_hash"]):
                fails=(0 if u["locked_until"] else u["failures"])+1
                c.execute("UPDATE hbd.users SET failures=%s, locked_until=CASE WHEN %s>=5 THEN now()+interval '15 minutes' ELSE NULL END WHERE id=%s",(fails,fails,u["id"]))
                return None
            c.execute("UPDATE hbd.users SET failures=0,locked_until=NULL WHERE id=%s",(u["id"],))
            self.log(c,u["id"],"Login",{})
            return {k:u[k] for k in ("id","username","role","auth_version")}
    def actor(self,c,session,admin=False):
        u=c.execute("SELECT id,username,role,active,auth_version FROM hbd.users WHERE id=%s",(session["id"],)).fetchone()
        if not u or not u["active"] or u["auth_version"]!=session["auth_version"] or (admin and u["role"]!="admin"):
            raise PermissionError("Session expired or permission denied.")
        return u
    def current(self,session):
        with self.connect() as c: return self.actor(c,session)
    def projects(self,session):
        with self.connect() as c:
            self.actor(c,session); return c.execute("SELECT * FROM hbd.projects ORDER BY name").fetchall()
    def shops(self,session):
        with self.connect() as c:
            self.actor(c,session); return c.execute("SELECT s.*,p.name AS project FROM hbd.shops s JOIN hbd.projects p ON p.id=s.project_id ORDER BY p.name,s.shop_no").fetchall()
    def entries(self,session,shop_id=None,include_void=False):
        with self.connect() as c:
            self.actor(c,session)
            return c.execute("SELECT e.*,u.username AS operator FROM hbd.entries e JOIN hbd.users u ON u.id=e.created_by WHERE (%s::bigint IS NULL OR shop_id=%s) AND (%s OR voided_at IS NULL) ORDER BY entry_date,e.id",(shop_id,shop_id,include_void)).fetchall()
    def add_project(self,session,name):
        with self.connect() as c:
            u=self.actor(c,session)
            p=c.execute("INSERT INTO hbd.projects(name) VALUES(%s) RETURNING id",(clean(name,150,True),)).fetchone()
            self.log(c,u["id"],"Project registered",p)
    def add_shop(self,session,s,opening_rent,opening_hesco,opening_date):
        with self.connect() as c:
            u=self.actor(c,session)
            if s["end_date"] and s["end_date"]<s["start_date"]: raise ValueError("Expiry cannot precede start.")
            if opening_hesco and not s["has_hesco"]: raise ValueError("HESCO must be enabled.")
            keys=("project_id","shop_no","floor","tenant","phone","monthly_rent","start_date","end_date","security_deposit","has_hesco","consumer_no")
            for k in ("shop_no","floor","tenant","phone","consumer_no"): s[k]=clean(s[k],150,k in ("shop_no","tenant"))
            for k in ("monthly_rent","security_deposit"): s[k]=money(s[k])
            sid=c.execute("INSERT INTO hbd.shops("+",".join(keys)+") VALUES("+",".join(["%s"]*len(keys))+") RETURNING id",tuple(s[k] for k in keys)).fetchone()["id"]
            for account,a in [("Rent",opening_rent),("HESCO",opening_hesco)]:
                if money(a)>0: self._entry(c,u["id"],sid,opening_date,account,"Opening",a,None,None,None,"","Opening arrears")
            self.log(c,u["id"],"Shop registered",{"shop_id":sid})
    def _entry(self,c,uid,sid,day,account,kind,amount,bill_month,due,mode,ref,remarks):
        a=money(amount)
        if a<=0: raise ValueError("Amount must be positive.")
        if account not in ("Rent","HESCO") or kind not in ("Charge","Payment","Opening"): raise ValueError("Invalid account or entry type.")
        s=c.execute("SELECT * FROM hbd.shops WHERE id=%s FOR UPDATE",(sid,)).fetchone()
        if not s or (account=="HESCO" and not s["has_hesco"]): raise ValueError("HESCO not applicable to this shop.")
        if kind=="Charge":
            if bill_month is None or bill_month.day!=1: raise ValueError("Select billing month.")
            if account=="Rent" and (s["start_date"]>month_end(bill_month) or (s["end_date"] and s["end_date"]<bill_month)): raise ValueError("Outside agreement period.")
        else: bill_month=due=None
        if kind=="Payment" and mode not in ("Cash","Bank","Other"): raise ValueError("Select payment method.")
        if kind!="Payment": mode=None
        r=c.execute("INSERT INTO hbd.entries(shop_id,entry_date,account,kind,amount,bill_month,due_date,mode,reference,remarks,created_by) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",(sid,day,account,kind,a,bill_month,due,mode,clean(ref,120),clean(remarks,500),uid)).fetchone()
        self.log(c,uid,"Entry posted",{"entry_id":r["id"],"shop_id":sid,"account":account,"kind":kind,"amount":a})
        return r["id"]
    def post(self,session,**kw):
        with self.connect() as c:
            u=self.actor(c,session)
            if kw["kind"]=="Opening": raise ValueError("Use shop registration for openings.")
            return self._entry(c,u["id"],**kw)
    def generate(self,session,month,project=None):
        month=month_start(month); end=month_end(month)
        with self.connect() as c:
            u=self.actor(c,session)
            s=c.execute("SELECT * FROM hbd.shops WHERE start_date<=%s AND (end_date IS NULL OR end_date>=%s) AND monthly_rent>0 AND (%s::bigint IS NULL OR project_id=%s) ORDER BY id FOR UPDATE",(end,month,project,project)).fetchall()
            n=0
            for x in s:
                exists=c.execute("SELECT 1 FROM hbd.entries WHERE shop_id=%s AND account='Rent' AND kind='Charge' AND bill_month=%s AND voided_at IS NULL",(x["id"],month)).fetchone()
                if exists: continue
                self._entry(c,u["id"],x["id"],max(month,x["start_date"]),"Rent","Charge",x["monthly_rent"],month,None,None,"","Monthly rent")
                n+=1
            return n
    def void(self,session,entry_id,reason):
        with self.connect() as c:
            u=self.actor(c,session,True)
            old=c.execute("SELECT * FROM hbd.entries WHERE id=%s AND voided_at IS NULL FOR UPDATE",(entry_id,)).fetchone()
            if not old: raise ValueError("Entry already voided or not found.")
            reason=clean(reason,500,True)
            c.execute("UPDATE hbd.entries SET voided_at=now(),voided_by=%s,void_reason=%s WHERE id=%s",(u["id"],reason,entry_id))
            self.log(c,u["id"],"Entry voided",{"entry":old,"reason":reason})
    def users(self,session):
        with self.connect() as c:
            self.actor(c,session,True); return c.execute("SELECT id,username,role,active,created_at FROM hbd.users ORDER BY username").fetchall()
    def create_user(self,session,name,password,role):
        if role not in ("admin","staff"): raise ValueError("Invalid role.")
        with self.connect() as c:
            u=self.actor(c,session,True)
            other=c.execute("INSERT INTO hbd.users(username,password_hash,role) VALUES(%s,%s,%s) RETURNING id",(username(name),password_hash(password),role)).fetchone()
            self.log(c,u["id"],"Account created",{"user_id":other["id"],"role":role})
    def set_user(self,session,target,active,new_password=None):
        with self.connect() as c:
            u=self.actor(c,session,True)
            if target==u["id"] and not active: raise ValueError("Cannot disable yourself.")
            if new_password:
                c.execute("UPDATE hbd.users SET active=%s,password_hash=%s,auth_version=auth_version+1,failures=0,locked_until=NULL WHERE id=%s",(active,password_hash(new_password),target))
            else:
                c.execute("UPDATE hbd.users SET active=%s,auth_version=auth_version+1 WHERE id=%s",(active,target))
            self.log(c,u["id"],"Account updated",{"user_id":target,"active":active,"password_reset":bool(new_password)})
    def audit(self,session):
        with self.connect() as c:
            self.actor(c,session,True); return c.execute("SELECT a.id,a.created_at,u.username,a.action,a.details FROM hbd.audit a JOIN hbd.users u ON a.actor=u.id ORDER BY a.id DESC LIMIT 1000").fetchall()
