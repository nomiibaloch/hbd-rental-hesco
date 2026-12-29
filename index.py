import os,json,hashlib,hmac,secrets
from http.server import BaseHTTPRequestHandler
from http.cookies import SimpleCookie
import psycopg
from psycopg.rows import dict_row

def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def display_name(value):
    return ' '.join(w[:1].upper()+w[1:] for w in value.strip().split())
def password_hash(p):
    salt=secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex()
def verify(p,h):
    salt,expected=h.split(':')
    return hmac.compare_digest(expected,hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600000).hex())
class handler(BaseHTTPRequestHandler):
    def reply(self,status,data):
        self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');
        if getattr(self,'session_cookie',None): self.send_header('Set-Cookie',self.session_cookie)
        self.end_headers();self.wfile.write(json.dumps(data,default=str).encode())
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n>32768: return self.reply(413,{'error':'Too large'})
            d=json.loads(self.rfile.read(n)); action=d.get('action'); self.session_cookie=None
            origin=self.headers.get('Origin')
            if origin and origin != 'https://'+self.headers.get('Host',''): return self.reply(403,{'error':'Invalid origin'})
            with psycopg.connect(os.environ['DATABASE_URL'],row_factory=dict_row,connect_timeout=8) as c:
                c.execute('set local search_path to hayat_v4, pg_catalog')
                if action=='bootstrap':
                    key=os.environ.get('BOOTSTRAP_TOKEN','')
                    if len(key)<32 or not hmac.compare_digest(key,str(d.get('token',''))): return self.reply(403,{'error':'Forbidden'})
                    c.execute('lock table users in exclusive mode')
                    if c.execute('select id from users limit 1').fetchone(): return self.reply(409,{'error':'Already initialized'})
                    if len(d['password'])<12: return self.reply(400,{'error':'Password must be 12+ characters'})
                    c.execute('insert into users(username,password_hash,role) values (%s,%s,\'admin\')',(d['username'].lower(),password_hash(d['password'])))
                    result={'ok':True}
                elif action=='login':
                    u=c.execute('select * from users where username=%s and active',(d['username'].lower(),)).fetchone()
                    if not u or not verify(d['password'],u['password_hash']): return self.reply(401,{'error':'Invalid credentials'})
                    token=secrets.token_urlsafe(32);c.execute("insert into sessions values (%s,%s,now()+interval '30 days')",(digest(token),u['id']));result={'token':token,'role':u['role']}
                else:
                    token=self.headers.get('Authorization','').removeprefix('Bearer ').strip()
                    if not token:
                        cookies=SimpleCookie(self.headers.get('Cookie','')); token=cookies['__Host-hayat_session'].value if '__Host-hayat_session' in cookies else ''
                    u=c.execute('select u.id,u.role from users u join sessions s on s.user_id=u.id where s.token_hash=%s and s.expires>now() and u.active',(digest(token),)).fetchone()
                    if not u:
                        cookies=SimpleCookie(self.headers.get('Cookie',''))
                        fallback=cookies['__Host-hayat_session'].value if '__Host-hayat_session' in cookies else ''
                        if fallback and fallback!=token:
                            token=fallback
                            u=c.execute('select u.id,u.role from users u join sessions s on s.user_id=u.id where s.token_hash=%s and s.expires>now() and u.active',(digest(token),)).fetchone()
                    if not u:return self.reply(401,{'error':'Sign in required'})
                    admin=u['role']=='admin'
                    profile=c.execute('select job_role, permissions from erp_user_access where user_id=%s',(u['id'],)).fetchone()
                    rights=set(profile['permissions']) if profile else set()
                    def can(key): return admin or key in rights
                    required={'add_project':'add_project','add_floor':'add_floor','add_unit':'add_unit','add_customer':'add_customer','add_agreement':'add_agreement','bulk_rent':'bulk_rent','meter_bill':'meter_bill','quick_agreement':'add_agreement','simple_hesco':'hesco','quick_payment':'payment'}
                    if action=='add_entry':
                        required[action]={'Payment':'payment','Opening':'opening','Charge':'rent' if d.get('account')=='Rent' else 'hesco'}.get(d.get('kind'),'invalid')
                    if action=='add_entry' and d.get('kind')=='Opening' and not admin: return self.reply(403,{'error':'Administrator access only'})
                    if action in required and not can(required[action]): return self.reply(403,{'error':'Permission denied'})
                    def allowed(pid): return admin or bool(c.execute('select 1 from assignments where user_id=%s and project_id=%s',(u['id'],pid)).fetchone())
                    if action=='projects':result=c.execute('select * from projects where active and (%s or id in (select project_id from assignments where user_id=%s)) order by name',(admin,u['id'])).fetchall()
                    elif action=='workspace':
                        scope = (admin,u['id'])
                        permitted = '(%s or p.id in (select project_id from assignments where user_id=%s)) and p.active'
                        result = {
                            'user': c.execute('select username,role from users where id=%s',(u['id'],)).fetchone(), 'permissions': sorted(rights), 'job_role': profile['job_role'] if profile else u['role'],
                            'projects': c.execute('select p.* from projects p where '+permitted+' order by p.name',scope).fetchall(),
                            'floors': c.execute('select f.* from floors f join projects p on p.id=f.project_id where '+permitted,scope).fetchall(),
                            'units': c.execute('select t.*, f.project_id from units t join floors f on f.id=t.floor_id join projects p on p.id=f.project_id where '+permitted,scope).fetchall(),
                            'customers': c.execute('select t.* from customers t join projects p on p.id=t.project_id where '+permitted,scope).fetchall(),
                            'agreements': c.execute('select a.*, f.project_id from erp_agreements a join units t on t.id=a.unit_id join floors f on f.id=t.floor_id join projects p on p.id=f.project_id where '+permitted,scope).fetchall(),
                            'entries': c.execute('select e.*, f.project_id from erp_entries e join erp_agreements a on a.id=e.agreement_id join units t on t.id=a.unit_id join floors f on f.id=t.floor_id join projects p on p.id=f.project_id where not e.cancelled and '+permitted,scope).fetchall(),
                            'audit': c.execute('select * from correction_audit order by recorded_at desc limit 500').fetchall() if admin else [],
                            'users': c.execute('select u.id,u.username,u.role,u.active,a.job_role,a.permissions from users u left join erp_user_access a on a.user_id=u.id order by username').fetchall() if admin else []
                        }
                    elif action=='vacate_agreement' and admin:
                        from datetime import date
                        today=c.execute("select (now() at time zone 'Asia/Karachi')::date as d").fetchone()['d']
                        dt=date.fromisoformat(d['vacated_on']); reason=str(d.get('reason','')).strip()
                        c.execute('lock table erp_agreements in share row exclusive mode')
                        c.execute('lock table erp_entries in share row exclusive mode')
                        old=c.execute('select * from erp_agreements where id=%s for update',(d['id'],)).fetchone()
                        if not old or old['cancelled'] or old['vacated_on'] or not reason or not old['start_date']<=dt<=today: raise ValueError()
                        c.execute('update erp_agreements set vacated_on=%s, end_date=least(coalesce(end_date,%s),%s), auto_rent=false, maintenance_auto=false where id=%s',(dt,dt,dt,d['id']))
                        new=c.execute('select * from erp_agreements where id=%s',(d['id'],)).fetchone()
                        c.execute('insert into correction_audit(actor_id,entity,entity_id,reason,before_data,after_data) values (%s,%s,%s,%s,%s::jsonb,%s::jsonb)',(u['id'],'Vacate Agreement',d['id'],reason,json.dumps(old,default=str),json.dumps(new,default=str)))
                        result={'ok':True}
                    elif action in ('correct_entry','correct_agreement') and admin:
                        from decimal import Decimal
                        from datetime import date
                        reason=str(d.get('reason','')).strip()
                        if not reason: raise ValueError()
                        table='erp_entries' if action=='correct_entry' else 'erp_agreements'
                        c.execute('lock table erp_entries in share row exclusive mode')
                        old=c.execute(f'select * from {table} where id=%s for update',(d['id'],)).fetchone()
                        if not old or old['cancelled']: raise ValueError()
                        if table=='erp_agreements' and old['vacated_on']: raise ValueError('Closed agreement')
                        if d.get('cancel'):
                            if table=='erp_agreements':
                                c.execute('update erp_agreements set cancelled=true,auto_rent=false,maintenance_auto=false where id=%s',(d['id'],))
                            else: c.execute('update erp_entries set cancelled=true where id=%s',(d['id'],))
                        elif table=='erp_entries':
                            amount=Decimal(str(d['amount'])); dt=date.fromisoformat(d['entry_date'])
                            if not amount.is_finite() or amount<=0: raise ValueError()
                            if old['kind']=='Payment' and dt>c.execute("select (now() at time zone 'Asia/Karachi')::date as d").fetchone()['d']: raise ValueError('Future payment date')
                            if old['kind']=='Charge' and dt.strftime('%Y-%m')!=old['entry_date'].strftime('%Y-%m'): raise ValueError('Cancel and reissue instead of moving billing month')
                            ref=d.get('reference','')
                            if old['account']=='HESCO' and old['kind']=='Charge':
                                units,rate,extra=(Decimal(str(d[k])) for k in ('units','rate','extra'))
                                if any(not v.is_finite() or v<0 for v in (units,rate,extra)): raise ValueError()
                                amount=round(units*rate+extra,2)
                                if amount<=0: raise ValueError()
                                ref=f'Units {units}; rate {rate}; other {extra}'
                            c.execute('update erp_entries set amount=%s,entry_date=%s,reference=%s where id=%s',(amount,dt,ref,d['id']))
                        else:
                            rent=Decimal(str(d['monthly_rent'])); deposit=Decimal(str(d['security_deposit'])); end=date.fromisoformat(d['end_date']); day=int(d['due_day'])
                            if any(not v.is_finite() or v<0 for v in (rent,deposit)) or end<old['start_date'] or not 1<=day<=31: raise ValueError()
                            if c.execute('select 1 from erp_agreements where id<>%s and unit_id=%s and not cancelled and start_date<=%s and (end_date is null or end_date>=%s) and (vacated_on is null or vacated_on>%s)',(old['id'],old['unit_id'],end,old['start_date'],old['start_date'])).fetchone(): raise ValueError('Overlapping agreement')
                            c.execute('update erp_agreements set monthly_rent=%s,security_deposit=%s,end_date=%s,due_day=%s,auto_rent=%s,prorate_first=%s where id=%s',(rent,deposit,end,day,d.get('auto_rent')=='yes',d.get('prorate_first')=='yes',d['id']))
                        if table=='erp_agreements' and not d.get('cancel') and 'maintenance_amount' in d:
                            ma=Decimal(str(d['maintenance_amount'] or '0')); md=int(d.get('maintenance_day') or day)
                            ms=date.fromisoformat(d.get('maintenance_start') or str(old['start_date']))
                            enabled=d.get('maintenance_auto')=='yes'
                            if not ma.is_finite() or ma<0 or (enabled and ma<=0) or not 1<=md<=31 or not old['start_date']<=ms<=end: raise ValueError('Invalid maintenance settings')
                            c.execute('update erp_agreements set maintenance_amount=%s,maintenance_auto=%s,maintenance_day=%s,maintenance_start=%s where id=%s',(ma,enabled,md,ms,d['id']))
                        new=c.execute(f'select * from {table} where id=%s',(d['id'],)).fetchone()
                        c.execute('insert into correction_audit(actor_id,entity,entity_id,reason,before_data,after_data) values (%s,%s,%s,%s,%s::jsonb,%s::jsonb)',(u['id'],table,d['id'],reason,json.dumps(old,default=str),json.dumps(new,default=str)))
                        result={'ok':True}
                    elif action=='edit_customer' and admin:
                        reason=str(d.get('reason','')).strip(); name=display_name(d['name'])
                        if not reason or not name: raise ValueError()
                        old=c.execute('select * from customers where id=%s for update',(d['id'],)).fetchone()
                        if not old: raise ValueError()
                        result=c.execute('update customers set name=%s,phone=%s where id=%s returning id',(name,d.get('phone',''),d['id'])).fetchone()
                        c.execute('insert into correction_audit(actor_id,entity,entity_id,reason,before_data,after_data) values (%s,%s,%s,%s,%s::jsonb,%s::jsonb)',(u['id'],'Customer',d['id'],reason,json.dumps(old,default=str),json.dumps({'name':name,'phone':d.get('phone','')})))
                    elif action=='add_project' and admin:result=c.execute('insert into projects(name) values (%s) returning id',(display_name(d['name']),)).fetchone()
                    elif action=='add_floor' and allowed(d['project_id']):result=c.execute('insert into floors(project_id,name) values (%s,%s) returning id',(d['project_id'],display_name(d['name']))).fetchone()
                    elif action=='add_customer' and allowed(d['project_id']):result=c.execute('insert into customers(project_id,name,phone) values (%s,%s,%s) returning id',(d['project_id'],display_name(d['name']),d.get('phone',''))).fetchone()
                    elif action=='add_unit':
                        f=c.execute('select project_id from floors where id=%s',(d['floor_id'],)).fetchone()
                        if not f or not allowed(f['project_id']):return self.reply(403,{'error':'Forbidden'})
                        result=c.execute('insert into units(floor_id,number) values (%s,%s) returning id',(d['floor_id'],d['number'])).fetchone()
                    elif action=='add_user' and admin:
                        if len(d['password'])<8: return self.reply(400,{'error':'Password must be at least 8 characters'})
                        result=c.execute("insert into users(username,password_hash,role) values (%s,%s,'staff') returning id",(d['username'].strip().lower(),password_hash(d['password']))).fetchone()
                    elif action=='set_access' and admin:
                        target=c.execute("select id from users where id=%s and role='staff'",(d['user_id'],)).fetchone()
                        if not target: return self.reply(403,{'error':'Staff account required'})
                        valid={'add_floor','add_unit','add_customer','add_agreement','rent','hesco','payment','opening','bulk_rent','meter_bill'}
                        perms=[x for x in d.get('permissions',[]) if x in valid]
                        c.execute('insert into erp_user_access(user_id,job_role,permissions) values (%s,%s,%s) on conflict(user_id) do update set job_role=excluded.job_role,permissions=excluded.permissions',(target['id'],d['job_role'],perms))
                        c.execute('delete from assignments where user_id=%s',(target['id'],))
                        for pid in d.get('project_ids',[]): c.execute('insert into assignments(user_id,project_id) values (%s,%s)',(target['id'],pid))
                        result={'ok':True}
                    elif action=='reset_password' and admin:
                        if len(d['password'])<8: return self.reply(400,{'error':'Password must be at least 8 characters'})
                        c.execute("update users set password_hash=%s where id=%s and role='staff'",(password_hash(d['password']),d['user_id']))
                        c.execute("delete from sessions where user_id=%s and user_id in (select id from users where role='staff')",(d['user_id'],));result={'ok':True}
                    elif action=='assign_project' and admin:
                        c.execute('insert into assignments(user_id,project_id) values (%s,%s) on conflict do nothing',(d['user_id'],d['project_id']));result={'ok':True}
                    elif action=='quick_agreement':
                        from datetime import date
                        from decimal import Decimal
                        start=date.fromisoformat(d['start_date']); end=date.fromisoformat(d['end_date']); rent=Decimal(d['monthly_rent'])
                        mode=d.get('due_mode','first'); day=start.day if mode=='agreement' else 1 if mode=='first' else int(d['due_day'])
                        if end<start or not rent.is_finite() or rent<=0 or not 1<=day<=31 or mode not in ('first','agreement','custom'): raise ValueError()
                        c.execute('lock table projects, floors, units, customers, erp_agreements in share row exclusive mode')
                        def named(table, field, value, parent=None, pid=None, permission=None):
                            value=display_name(value) if field=='name' else value.strip()
                            if not value: raise ValueError()
                            q=f'select id from {table} where lower(trim({field}))=lower(%s)' + (f' and {parent}=%s' if parent else '')
                            args=(value,pid) if parent else (value,)
                            rows=c.execute(q,args).fetchall()
                            if len(rows)>1: raise ValueError('Ambiguous record')
                            if rows: return rows[0]['id']
                            if not can(permission): raise PermissionError('Creation permission required: '+permission)
                            if table=='customers': return c.execute('insert into customers(project_id,name,phone) values (%s,%s,%s) returning id',(pid,value,d.get('phone',''))).fetchone()['id']
                            return c.execute(f'insert into {table}({field}'+(f',{parent}' if parent else '')+') values ('+('%s,%s' if parent else '%s')+') returning id',args).fetchone()['id']
                        pid=int(d['project_id']) if d.get('project_id') else named('projects','name',d['project_name'],permission='add_project')
                        if not allowed(pid) or not c.execute('select 1 from projects where id=%s and active',(pid,)).fetchone(): raise PermissionError('Project access denied')
                        floor=named('floors','name',d['floor_name'],'project_id',pid,'add_floor')
                        unit=named('units','number',d['unit_number'],'floor_id',floor,'add_unit')
                        if d.get('customer_id'):
                            customer=int(d['customer_id'])
                            if not c.execute('select 1 from customers where id=%s and project_id=%s',(customer,pid)).fetchone(): raise ValueError()
                        else: customer=named('customers','name',d['customer_name'],'project_id',pid,'add_customer')
                        if c.execute('select 1 from erp_agreements where unit_id=%s and not cancelled and start_date<=%s and (end_date is null or end_date>=%s) and (vacated_on is null or vacated_on>%s)',(unit,end,start,start)).fetchone(): raise ValueError('Overlapping agreement')
                        result=c.execute("insert into erp_agreements(unit_id,customer_id,start_date,monthly_rent,end_date,due_day,auto_rent,prorate_first,billing_user,auto_from) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,greatest(%s::date,(now() at time zone 'Asia/Karachi')::date)) returning id",(unit,customer,start,rent,end,day,d.get('auto_rent')=='yes',d.get('first_rent')=='prorate',u['id'],start)).fetchone()
                        from decimal import Decimal
                        deposit=Decimal(str(d.get('security_deposit') or '0'))
                        if not deposit.is_finite() or deposit<0: raise ValueError()
                        c.execute('update erp_agreements set security_deposit=%s where id=%s',(deposit,result['id']))
                        maintenance=Decimal(str(d.get('maintenance_amount') or '0'))
                        if not maintenance.is_finite() or maintenance<0: raise ValueError('Invalid maintenance amount')
                        enabled=d.get('maintenance_auto')=='yes'
                        if enabled and maintenance<=0: raise ValueError('Maintenance amount required')
                        mday=int(d.get('maintenance_day') or day)
                        if not 1<=mday<=31: raise ValueError('Invalid maintenance due day')
                        mstart=date.fromisoformat(d.get('maintenance_start') or str(start))
                        if mstart<start or mstart>end: raise ValueError('Maintenance start outside agreement')
                        c.execute("update erp_agreements set maintenance_amount=%s,maintenance_auto=%s,maintenance_day=%s,maintenance_start=%s where id=%s",(maintenance,enabled,mday,mstart,result['id']))
                        c.execute('select hayat_v4.generate_due_rent(%s)',(pid,))
                    elif action in ('simple_hesco','quick_payment'):
                        from decimal import Decimal
                        from datetime import date
                        aid=d['agreement_id']; dt=date.fromisoformat(d['entry_date'])
                        if action=='quick_payment' and dt>c.execute("select (now() at time zone 'Asia/Karachi')::date as d").fetchone()['d']: raise ValueError('Future payment date')
                        f=c.execute('select f.project_id from erp_agreements a join units t on t.id=a.unit_id join floors f on f.id=t.floor_id where a.id=%s and not a.cancelled',(aid,)).fetchone()
                        if not f or not allowed(f['project_id']): raise PermissionError('Project access denied')
                        c.execute('lock table erp_entries in share row exclusive mode')
                        def money(k):
                            v=Decimal(str(d.get(k) or '0'))
                            if not v.is_finite() or v<0: raise ValueError()
                            return v
                        if action=='simple_hesco':
                            units,rate,extra=money('units'),money('rate'),money('extra'); amount=round(units*rate+extra,2); dt=dt.replace(day=1)
                            if amount<=0 or c.execute("select 1 from erp_entries where agreement_id=%s and account='HESCO' and kind='Charge' and date_trunc('month',entry_date)=%s::date",(aid,dt)).fetchone(): raise ValueError('Invalid or duplicate monthly bill')
                            lines=[('HESCO',amount)]; kind='Charge'; ref=f'Units {units}; rate {rate}; other {extra}'
                        else:
                            lines=[(k,money(k.lower().replace(' ','_'))) for k in ('Rent','HESCO','Maintenance','Security Deposit')]; kind='Payment'; method=d['method']
                            if method not in ('Cash','Bank','Cheque'): raise ValueError()
                            ref=method+' | '+d.get('reference',''); lines=[(k,v) for k,v in lines if v>0]
                            if not lines: raise ValueError()
                        result=[]
                        import uuid
                        receipt_group=str(uuid.uuid4()) if kind=='Payment' else None
                        for account,amount in lines: result.append(c.execute('insert into erp_entries(agreement_id,account,kind,amount,entry_date,reference,created_by,receipt_group) values (%s,%s,%s,%s,%s,%s,%s,%s) returning id',(aid,account,kind,amount,dt,ref,u['id'],receipt_group)).fetchone())
                    elif action=='add_agreement':
                        f=c.execute('select f.project_id from units t join floors f on f.id=t.floor_id join customers x on x.project_id=f.project_id where t.id=%s and x.id=%s',(d['unit_id'],d['customer_id'])).fetchone()
                        if not f or not allowed(f['project_id']): return self.reply(403,{'error':'Project mismatch or forbidden'})
                        from datetime import date
                        start=date.fromisoformat(d['start_date']); end=date.fromisoformat(d['end_date'])
                        mode=d.get('due_mode','agreement'); day=start.day if mode=='agreement' else 1 if mode=='first' else int(d['due_day'])
                        if end<start or not 1<=day<=31 or mode not in ('agreement','first','custom'): raise ValueError()
                        result=c.execute("insert into erp_agreements(unit_id,customer_id,start_date,monthly_rent,end_date,due_day,auto_rent,prorate_first,billing_user,auto_from) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,greatest(%s::date,(now() at time zone 'Asia/Karachi')::date)) returning id",(d['unit_id'],d['customer_id'],start,d['monthly_rent'],end,day,d.get('auto_rent')=='yes',d.get('first_rent')=='prorate',u['id'],start)).fetchone()
                        from decimal import Decimal
                        maintenance=Decimal(str(d.get('maintenance_amount') or '0'))
                        if not maintenance.is_finite() or maintenance<0: raise ValueError('Invalid maintenance amount')
                        enabled=d.get('maintenance_auto')=='yes'
                        if enabled and maintenance<=0: raise ValueError('Maintenance amount required')
                        mday=int(d.get('maintenance_day') or day)
                        if not 1<=mday<=31: raise ValueError('Invalid maintenance due day')
                        mstart=date.fromisoformat(d.get('maintenance_start') or str(start))
                        if mstart<start or mstart>end: raise ValueError('Maintenance start outside agreement')
                        c.execute("update erp_agreements set maintenance_amount=%s,maintenance_auto=%s,maintenance_day=%s,maintenance_start=%s where id=%s",(maintenance,enabled,mday,mstart,result['id']))
                        c.execute('select hayat_v4.generate_due_rent(%s)',(f['project_id'],))
                    elif action in ('bulk_rent','meter_bill'):
                        from decimal import Decimal
                        from datetime import date
                        if action=='bulk_rent':
                            pid=d['project_id']
                            if not allowed(pid): return self.reply(403,{'error':'Forbidden'})
                            month=date.fromisoformat(d['entry_date']).replace(day=1)
                            c.execute('lock table erp_entries in share row exclusive mode')
                            result=c.execute("""insert into erp_entries(agreement_id,account,kind,amount,entry_date,reference,created_by) select a.id,'Rent','Charge',a.monthly_rent,%s,'Monthly rent',%s from erp_agreements a join units t on t.id=a.unit_id join floors f on f.id=t.floor_id where f.project_id=%s and not a.cancelled and not a.auto_rent and (a.end_date is null or a.end_date >= %s::date) and a.start_date < (%s::date + interval '1 month') and a.monthly_rent>0 and not exists(select 1 from erp_agreements newer where newer.unit_id=a.unit_id and newer.start_date>a.start_date and newer.start_date < (%s::date + interval '1 month')) and not exists(select 1 from erp_entries e where e.agreement_id=a.id and e.account='Rent' and e.kind='Charge' and date_trunc('month',e.entry_date)= %s::date) returning id""",(month,u['id'],pid,month,month,month,month)).fetchall()
                        else:
                            f=c.execute('select f.project_id from erp_agreements a join units t on t.id=a.unit_id join floors f on f.id=t.floor_id where a.id=%s and not a.cancelled',(d['agreement_id'],)).fetchone()
                            if not f or not allowed(f['project_id']): return self.reply(403,{'error':'Forbidden'})
                            prev,cur,rate=(Decimal(str(d[k])) for k in ('previous','current','rate'))
                            if prev<0 or cur<=prev or rate<=0: raise ValueError()
                            amount=(cur-prev)*rate
                            result=c.execute("insert into erp_entries(agreement_id,account,kind,amount,entry_date,reference,created_by) values (%s,'HESCO','Charge',%s,%s,%s,%s) returning id",(d['agreement_id'],amount,d['entry_date'],f'Meter {prev} to {cur}; rate {rate}',u['id'])).fetchone()
                    elif action=='add_entry':
                        f=c.execute('select f.project_id from erp_agreements a join units t on t.id=a.unit_id join floors f on f.id=t.floor_id where a.id=%s and not a.cancelled',(d['agreement_id'],)).fetchone()
                        if not f or not allowed(f['project_id']) or False: return self.reply(403,{'error':'Forbidden'})
                        c.execute('lock table erp_entries in share row exclusive mode')
                        if d['account']=='Rent' and d['kind']=='Charge' and c.execute('select 1 from erp_agreements where id=%s and auto_rent',(d['agreement_id'],)).fetchone(): return self.reply(400,{'error':'Automatic rent enabled; manual rent charge disabled'})
                        result=c.execute('insert into erp_entries(agreement_id,account,kind,amount,entry_date,reference,created_by) values (%s,%s,%s,%s,%s,%s,%s) returning id',(d['agreement_id'],d['account'],d['kind'],d['amount'],d['entry_date'],d.get('reference',''),u['id'])).fetchone()
                    elif action=='logout':c.execute('delete from sessions where token_hash=%s',(digest(token),));result={'ok':True}
                    else:return self.reply(403,{'error':'Unsupported or forbidden action'})
            if action=='login': self.session_cookie='__Host-hayat_session='+token+'; Path=/; Max-Age=2592000; Secure; HttpOnly; SameSite=Strict'
            elif action=='logout': self.session_cookie='__Host-hayat_session=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict'
            self.reply(200,result)
        except PermissionError as e: self.reply(403,{'error':str(e)})
        except (KeyError,ValueError,TypeError):self.reply(400,{'error':'Invalid request or overlapping / duplicate record'})

      
        except psycopg.IntegrityError:
            self.reply(409,{'error':'Duplicate or invalid record'})
        except Exception as e:
            msg = str(e).lower()
            checks = {
                'password authentication failed': 'Invalid database password',
                'tenant or user not found': 'Incorrect pooler username',
                'timeout': 'Connection timeout',
                'ssl': 'SSL connection issue',
                'could not translate host': 'Invalid database hostname',
                'connection refused': 'Connection refused',
                'invalid percent': 'Password URL encoding issue'
            }
            reason = next(
                (v for k, v in checks.items() if k in msg),
                'Unclassified connection error'
            )
            self.reply(500, {
                'type': type(e).__name__,
                'reason': reason
            })

