from db import Store
from core import *
from datetime import date
from psycopg.types.json import Jsonb

class ERP(Store):
    def ready(self):
        with self.connect() as c:
            if not c.execute("SELECT 1 FROM hbd.erp_version WHERE version=3").fetchone():
                raise ValueError("Run migration_v3.sql first.")
            if c.execute("SELECT 1 FROM hbd.entries WHERE agreement_id IS NULL LIMIT 1").fetchone():
                raise ValueError("Unlinked V2 entries detected. Stop old app writers and contact administrator.")
    def _scope(self,c,session,pid=None,admin=False):
        u=self.actor(c,session,admin)
        if u["role"]=="admin": return u,None
        ids=[r["project_id"] for r in c.execute("SELECT project_id FROM hbd.project_access WHERE user_id=%s FOR SHARE",(u["id"],)).fetchall()]
        if pid is not None and pid not in ids: raise PermissionError("Project access denied.")
        return u,ids
    def _project(self,c,session,pid):
        u,_=self._scope(c,session,pid)
        if not c.execute("SELECT id FROM hbd.projects WHERE id=%s",(pid,)).fetchone(): raise ValueError("Unknown project.")
        return u
    def projects(self,session):
        with self.connect() as c:
            _,ids=self._scope(c,session)
            return c.execute("SELECT * FROM hbd.projects WHERE (%s::bigint[] IS NULL OR id=ANY(%s::bigint[])) ORDER BY name",(ids,ids)).fetchall()
    def add_project(self,session,name):
        with self.connect() as c:
            u,_=self._scope(c,session,admin=True)
            r=c.execute("INSERT INTO hbd.projects(name) VALUES(%s) RETURNING id",(clean(name,150,True),)).fetchone()
            self.log(c,u["id"],"Project created",r);return r["id"]
    def floors(self,session):
        with self.connect() as c:
            _,ids=self._scope(c,session)
            return c.execute("SELECT f.*,p.name AS project FROM hbd.floors f JOIN hbd.projects p ON p.id=f.project_id WHERE (%s::bigint[] IS NULL OR f.project_id=ANY(%s::bigint[])) ORDER BY p.name,f.name",(ids,ids)).fetchall()
    def add_floor(self,session,pid,name):
        with self.connect() as c:
            self._scope(c,session,admin=True)
            u=self._project(c,session,pid)
            r=c.execute("INSERT INTO hbd.floors(project_id,name) VALUES(%s,%s) RETURNING id",(pid,clean(name,100,True))).fetchone()
            self.log(c,u["id"],"Floor created",{"project_id":pid,**r});return r["id"]
    def units(self,session):
        with self.connect() as c:
            _,ids=self._scope(c,session)
            return c.execute("SELECT s.id,s.project_id,s.shop_no,s.floor_id,s.area_sqft,p.name AS project,coalesce(f.name,s.floor) AS floor FROM hbd.shops s JOIN hbd.projects p ON p.id=s.project_id LEFT JOIN hbd.floors f ON f.id=s.floor_id WHERE (%s::bigint[] IS NULL OR s.project_id=ANY(%s::bigint[])) ORDER BY p.name,s.shop_no",(ids,ids)).fetchall()
    def add_unit(self,session,pid,fid,no,area):
        with self.connect() as c:
            u=self._project(c,session,pid)
            f=c.execute("SELECT name FROM hbd.floors WHERE id=%s AND project_id=%s",(fid,pid)).fetchone()
            if not f: raise ValueError("Floor does not belong to this project.")
            # Legacy non-null columns retain neutral values for vacant inventory.
            r=c.execute("INSERT INTO hbd.shops(project_id,shop_no,floor,floor_id,area_sqft,tenant,monthly_rent,start_date) VALUES(%s,%s,%s,%s,%s,'',0,current_date) RETURNING id",(pid,clean(no,100,True),f["name"],fid,money(area))).fetchone()
            self.log(c,u["id"],"Unit created",{"project_id":pid,"shop_id":r["id"]});return r["id"]
    def customers(self,session):
        with self.connect() as c:
            _,ids=self._scope(c,session)
            return c.execute("SELECT c.*,p.name AS project FROM hbd.customers c JOIN hbd.projects p ON p.id=c.project_id WHERE (%s::bigint[] IS NULL OR c.project_id=ANY(%s::bigint[])) ORDER BY p.name,c.name,c.id",(ids,ids)).fetchall()
    def add_customer(self,session,pid,name,guardian,phone,cnic,address):
        with self.connect() as c:
            u=self._project(c,session,pid)
            r=c.execute("INSERT INTO hbd.customers(project_id,name,guardian,phone,cnic,address) VALUES(%s,%s,%s,%s,%s,%s) RETURNING id",(pid,clean(name,150,True),clean(guardian),clean(phone,40),clean(cnic,40),clean(address,400))).fetchone()
            self.log(c,u["id"],"Customer created",{"customer_id":r["id"],"project_id":pid});return r["id"]
    def agreements(self,session):
        with self.connect() as c:
            _,ids=self._scope(c,session)
            return c.execute("""SELECT a.*,s.project_id,s.shop_no,coalesce(f.name,s.floor) AS floor,p.name AS project,c.name AS tenant,c.phone
                FROM hbd.agreements a JOIN hbd.shops s ON s.id=a.shop_id JOIN hbd.customers c ON c.id=a.customer_id
                JOIN hbd.projects p ON p.id=s.project_id LEFT JOIN hbd.floors f ON f.id=s.floor_id
                WHERE (%s::bigint[] IS NULL OR s.project_id=ANY(%s::bigint[])) ORDER BY p.name,s.shop_no,a.start_date DESC""",(ids,ids)).fetchall()
    def add_agreement(self,session,sid,cid,start,end,rent,deposit,hesco,consumer):
        with self.connect() as c:
            u,_=self._scope(c,session)
            s=c.execute("SELECT * FROM hbd.shops WHERE id=%s FOR UPDATE",(sid,)).fetchone()
            if not s: raise ValueError("Unknown unit.")
            self._scope(c,session,s["project_id"])
            if not c.execute("SELECT id FROM hbd.customers WHERE id=%s AND project_id=%s",(cid,s["project_id"])).fetchone(): raise ValueError("Customer and unit must be in same project.")
            if end and end<start: raise ValueError("Expiry must follow start.")
            if c.execute("SELECT 1 FROM hbd.agreements WHERE shop_id=%s AND start_date<=coalesce(%s::date,'infinity'::date) AND coalesce(end_date,'infinity'::date)>=%s",(sid,end,start)).fetchone(): raise ValueError("Overlapping rental agreement for this unit.")
            r=c.execute("INSERT INTO hbd.agreements(shop_id,customer_id,start_date,end_date,monthly_rent,deposit,has_hesco,consumer_no) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",(sid,cid,start,end,money(rent),money(deposit),bool(hesco),clean(consumer,100))).fetchone()
            self.log(c,u["id"],"Agreement created",{"agreement_id":r["id"],"shop_id":sid});return r["id"]
    def close_agreement(self,session,aid,end):
        with self.connect() as c:
            u,_=self._scope(c,session,admin=True)
            a=c.execute("SELECT * FROM hbd.agreements WHERE id=%s FOR UPDATE",(aid,)).fetchone()
            if not a or end<a["start_date"] or (a["end_date"] and end>a["end_date"]): raise ValueError("Invalid closing date.")
            if c.execute("SELECT 1 FROM hbd.entries WHERE agreement_id=%s AND kind='Charge' AND bill_month>%s AND voided_at IS NULL",(aid,month_start(end))).fetchone(): raise ValueError("Future bills exist. Review corrections first.")
            c.execute("UPDATE hbd.agreements SET end_date=%s WHERE id=%s",(end,aid));self.log(c,u["id"],"Agreement closed",{"agreement_id":aid,"old_end":a["end_date"],"end":end})
    def entries(self,session,aid=None,include_void=False):
        with self.connect() as c:
            _,ids=self._scope(c,session,admin=include_void)
            return c.execute("""SELECT e.*,u.username AS operator,a.customer_id,s.project_id,p.name AS project,s.shop_no,c.name AS tenant
             FROM hbd.entries e JOIN hbd.agreements a ON a.id=e.agreement_id JOIN hbd.shops s ON s.id=e.shop_id
             JOIN hbd.projects p ON p.id=s.project_id JOIN hbd.customers c ON c.id=a.customer_id JOIN hbd.users u ON u.id=e.created_by
             WHERE (%s::bigint[] IS NULL OR s.project_id=ANY(%s::bigint[])) AND (%s::bigint IS NULL OR a.id=%s)
             AND (%s OR e.voided_at IS NULL) ORDER BY e.entry_date,e.id""",(ids,ids,aid,aid,include_void)).fetchall()
    def _post(self,c,session,aid,day,account,kind,amount,bill_month=None,due=None,mode=None,ref="",remarks=""):
        u,_=self._scope(c,session)
        a=c.execute("SELECT a.*,s.project_id FROM hbd.agreements a JOIN hbd.shops s ON s.id=a.shop_id WHERE a.id=%s FOR UPDATE OF a,s",(aid,)).fetchone()
        if not a: raise ValueError("Unknown agreement.")
        self._scope(c,session,a["project_id"])
        amount=money(amount)
        if amount<=0 or account not in ("Rent","HESCO") or kind not in ("Charge","Payment","Opening"): raise ValueError("Invalid transaction.")
        if account=="HESCO" and not a["has_hesco"]: raise ValueError("HESCO not applicable.")
        if kind=="Charge":
            if not bill_month: raise ValueError("Select billing month.")
            bill_month=month_start(bill_month)
            if a["start_date"]>month_end(bill_month) or (a["end_date"] and a["end_date"]<bill_month): raise ValueError("Billing month outside agreement.")
            mode=None
        elif kind=="Payment":
            if mode not in ("Cash","Bank","Other"): raise ValueError("Select payment mode.")
            bill_month=due=None
        else:
            if u["role"]!="admin": raise PermissionError("Opening balance requires admin.")
            bill_month=due=mode=None
        r=c.execute("""INSERT INTO hbd.entries(shop_id,agreement_id,entry_date,account,kind,amount,bill_month,due_date,mode,reference,remarks,created_by)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",(a["shop_id"],aid,day,account,kind,amount,bill_month,due,mode,clean(ref,120),clean(remarks,500),u["id"])).fetchone()
        self.log(c,u["id"],"ERP entry posted",{"entry_id":r["id"],"agreement_id":aid,"amount":amount,"account":account,"kind":kind});return r["id"]
    def post_agreement(self,session,**kwargs):
        with self.connect() as c: return self._post(c,session,**kwargs)
    def generate_rent(self,session,pid,month):
        month=month_start(month)
        with self.connect() as c:
            self._scope(c,session,admin=True)
            self._project(c,session,pid)
            agreements=c.execute("""SELECT a.* FROM hbd.agreements a JOIN hbd.shops s ON s.id=a.shop_id WHERE s.project_id=%s
             AND a.start_date<=%s AND (a.end_date IS NULL OR a.end_date>=%s) AND a.monthly_rent>0 ORDER BY a.shop_id,a.start_date,a.id FOR UPDATE OF a,s""",(pid,month_end(month),month)).fetchall()
            # Do not silently charge the wrong customer in a turnover month.
            counts={}
            for a in agreements: counts[a["shop_id"]]=counts.get(a["shop_id"],0)+1
            n=skipped=0
            for a in agreements:
                if counts[a["shop_id"]]>1: skipped+=1; continue
                if c.execute("SELECT 1 FROM hbd.entries WHERE shop_id=%s AND account='Rent' AND kind='Charge' AND bill_month=%s AND voided_at IS NULL",(a["shop_id"],month)).fetchone(): continue
                self._post(c,session,a["id"],max(month,a["start_date"]),"Rent","Charge",a["monthly_rent"],month,remarks="Monthly rent");n+=1
            return {"posted":n,"turnover_agreements_skipped":skipped}
    def assign(self,session,uid,pids):
        with self.connect() as c:
            u,_=self._scope(c,session,admin=True)
            target=c.execute("SELECT id,role FROM hbd.users WHERE id=%s FOR UPDATE",(uid,)).fetchone()
            if not target or target["role"]!="staff": raise ValueError("Select a staff user.")
            pids=list(set(pids))
            if pids and c.execute("SELECT count(*) AS n FROM hbd.projects WHERE id=ANY(%s::bigint[])",(pids,)).fetchone()["n"]!=len(pids): raise ValueError("Unknown project.")
            old=[r["project_id"] for r in c.execute("SELECT project_id FROM hbd.project_access WHERE user_id=%s",(uid,)).fetchall()]
            c.execute("DELETE FROM hbd.project_access WHERE user_id=%s",(uid,))
            for p in pids: c.execute("INSERT INTO hbd.project_access(user_id,project_id) VALUES(%s,%s)",(uid,p))
            c.execute("UPDATE hbd.users SET auth_version=auth_version+1 WHERE id=%s",(uid,))
            self.log(c,u["id"],"Project access changed",{"user_id":uid,"before":old,"after":pids})
    def assignments(self,session,uid):
        with self.connect() as c:
            self._scope(c,session,admin=True)
            return [r["project_id"] for r in c.execute("SELECT project_id FROM hbd.project_access WHERE user_id=%s",(uid,)).fetchall()]
    # Block legacy methods that would write entries without agreement_id or bypass project scope.
    def shops(self,*a,**k): return self.units(*a,**k)
    def add_shop(self,*a,**k): raise PermissionError("Use ERP unit and agreement modules.")
    def post(self,*a,**k): raise PermissionError("Use agreement posting.")
    def generate(self,*a,**k): raise PermissionError("Use ERP rent generation.")
