import time
from datetime import date, timedelta, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
import json
import pandas as pd
import streamlit as st
from psycopg import Error as DBError
from db import Store
from core import *
from exports import excel,pdf

st.set_page_config(page_title="HBD Rental & HESCO",page_icon="🏢",layout="wide")
st.markdown("""<style>
[data-testid="stSidebar"] {background:#163247;} 
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],[data-testid="stSidebar"] label {color:#fff;}
[data-testid="stMetric"]{background:white;border:1px solid #dce5eb;border-radius:12px;padding:15px;}
[data-testid="stMetricValue"] {font-size:clamp(18px,2.5vw,29px);}
.block-container {padding-top:2rem;max-width:1420px;}
</style>""",unsafe_allow_html=True)
TODAY=datetime.now(ZoneInfo("Asia/Karachi")).date()
def pk(v): return f"Rs. {v:,.2f}"
def fail(e):
    if isinstance(e,DBError):
        if getattr(e,"sqlstate",None)=="23505": st.error("Duplicate record or monthly bill already exists.")
        else: st.error("Database operation failed. Check connection/schema in the hosting dashboard; contact admin.")
    elif isinstance(e,(ValueError,PermissionError)): st.error(str(e))
    else: st.error("Operation failed. Contact the administrator.")
def perform(fn,msg="Saved successfully."):
    try:
        v=fn()
        st.session_state.flash=msg if v is None else f"{msg} ({v})"
        st.rerun()
    except Exception as e: fail(e)
def dataframe(rows,cols=None):
    df=pd.DataFrame(rows)
    if df.empty: st.info("No records found."); return
    if cols: df=df[cols]
    for col in df:
        if any(isinstance(v,Decimal) for v in df[col]): df[col]=df[col].map(lambda v:float(v) if isinstance(v,Decimal) else v)
    st.dataframe(df,hide_index=True,use_container_width=True)
def downloads(title,subtitle,headers,rows):
    c1,c2=st.columns(2)
    c1.download_button("Download Excel",excel(title,headers,rows),"HBD_report.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c2.download_button("Download PDF",pdf(title,subtitle,headers,rows),"HBD_report.pdf","application/pdf")
def amount_input(label, value=0.0, **kw):
    return st.number_input(label,min_value=0.0,max_value=999999999999.99,step=100.0,value=float(value),format="%.2f",**kw)
def display_shop(s): return f"{s['project']} / {s['shop_no']} — {s['tenant']}"
def shop_select(shops,label="Shop",key=None):
    if not shops: st.info("Register a project and shop first."); return None
    ids={x["id"]:x for x in shops}
    sid=st.selectbox(label,list(ids),format_func=lambda n:display_shop(ids[n]),key=key)
    return ids[sid]
def get_dates():
    c1,c2=st.columns(2)
    start=c1.date_input("From",month_start(TODAY))
    end=c2.date_input("To",month_end(TODAY))
    if end<start: st.error("End date cannot precede start.");st.stop()
    return start,end
def metric_row(values):
    c=st.columns(len(values))
    for col,(label,val) in zip(c,values): col.metric(label,val)

st.caption("HAYAT BUILDERS & DEVELOPERS")
st.title("Rental & HESCO")
try:
    demo=bool(st.secrets.get("demo_mode",True))
    store=Store(st.secrets["postgres"])
    store.bootstrap(st.secrets.get("bootstrap_admin_username","admin"),st.secrets.get("bootstrap_admin_password",""))
except Exception as e:
    st.error("Setup incomplete. Import schema.sql into PostgreSQL and add the database connection plus initial admin password to Streamlit Secrets.")
    if isinstance(e,ValueError): st.caption(str(e))
    st.stop()
if demo: st.warning("DEMO / EVALUATION — use fictional records and test credentials only. Do not enter real customer or financial data on Community Cloud.")
if "user" not in st.session_state:
    st.subheader("Staff sign in")
    with st.form("login"):
        un=st.text_input("Username",max_chars=40)
        pw=st.text_input("Password",type="password",max_chars=128)
        submit=st.form_submit_button("Sign in",type="primary")
    if submit:
        try:
            if time.time()-st.session_state.get("last_attempt",0)<2: st.error("Please wait before trying again.")
            else:
                st.session_state.last_attempt=time.time()
                user=store.authenticate(un,pw)
                if user:
                    st.session_state.user=user;st.session_state.activity=time.time();st.session_state.login_time=time.time();st.rerun()
                st.error("Sign in failed. Check credentials or try later.")
        except Exception as e: fail(e)
    st.stop()
session=st.session_state.user
if time.time()-st.session_state.get("activity",0)>1800 or time.time()-st.session_state.get("login_time",0)>28800:
    st.session_state.clear();st.rerun()
try: actor=store.current(session)
except Exception: st.session_state.clear();st.rerun()
st.session_state.activity=time.time()
admin=actor["role"]=="admin"
with st.sidebar:
    st.markdown("### HBD Accounts")
    st.caption(f"{actor['username']} · {actor['role'].title()}")
    pages=["Dashboard","Projects & shops","Billing & payments","Individual ledger","Reports"]
    if admin: pages+=["Staff accounts","Audit & corrections"]
    page=st.radio("Navigation",pages,label_visibility="collapsed",key="navigation")
    if st.button("Sign out",use_container_width=True): st.session_state.clear();st.rerun()
if "flash" in st.session_state: st.success(st.session_state.pop("flash"))
try:
    projects=store.projects(session); shops=store.shops(session)
    if page in ("Dashboard","Reports"):
        st.subheader("Financial overview" if page=="Dashboard" else "Summary & reports")
        start,end=get_dates()
        choices={p["id"]:p["name"] for p in projects}
        project=st.selectbox("Project",[None,*choices],format_func=lambda x:"All projects" if x is None else choices[x])
        eligible=[s for s in shops if project is None or s["project_id"]==project]
        records=store.entries(session)
        rows=summary(eligible,records,start,end)
        def total(k): return sum((r[k] for r in rows),ZERO)
        metric_row([("Registered shops",len(eligible)),("Rent billed",pk(total("rent_billed"))),("Rent received",pk(total("rent_received"))),("Rent closing (net)",pk(total("rent_closing")))])
        metric_row([("HESCO billed",pk(total("hesco_billed"))),("HESCO received",pk(total("hesco_received"))),("HESCO closing (net)",pk(total("hesco_closing"))),("Combined closing (net)",pk(total("total")))])
        overdue=sum((max(r["rent_closing"],ZERO)+max(r["hesco_closing"],ZERO) for r in rows),ZERO)
        advances=sum((max(-r["rent_closing"],ZERO)+max(-r["hesco_closing"],ZERO) for r in rows),ZERO)
        metric_row([("Gross outstanding",pk(overdue)),("Gross advances",pk(advances))])
        st.caption("Closing = opening + charges − payments as of end date. Negative means advance. Opening arrears posted inside this period count as charges. Summary uses posting date, not the bill month.")
        if page=="Dashboard":
            chart=pd.DataFrame({"Account":["Rent","HESCO"],"Billed":[float(total("rent_billed")),float(total("hesco_billed"))],"Received":[float(total("rent_received")),float(total("hesco_received"))]}).set_index("Account")
            st.bar_chart(chart,color=["#4A7597","#087F78"])
        st.markdown("#### Shop-wise balances")
        keys=["project","shop","tenant","rent_opening","rent_billed","rent_received","rent_closing","hesco_opening","hesco_billed","hesco_received","hesco_closing","total"]
        headers=["Project","Shop","Tenant","Rent opening","Rent charges","Rent paid","Rent closing","HESCO opening","HESCO charges","HESCO paid","HESCO closing","Net total"]
        outstanding_only=st.checkbox("Outstanding accounts only")
        displayed=[r for r in rows if not outstanding_only or r["rent_closing"]>0 or r["hesco_closing"]>0]
        dataframe([{h:r[k] for h,k in zip(headers,keys)} for r in displayed])
        downloads("Shop-wise financial summary",f"{start} to {end} | PKR",headers,[[r[k] for k in keys] for r in displayed])
        if page=="Reports":
            st.markdown("#### Cash / bank collection")
            ids={s["id"] for s in eligible}
            pay=[r for r in records if r["shop_id"] in ids and r["kind"]=="Payment" and start<=r["entry_date"]<=end]
            modes=[{"Mode":m,"Rent":sum((x["amount"] for x in pay if x["mode"]==m and x["account"]=="Rent"),ZERO),"HESCO":sum((x["amount"] for x in pay if x["mode"]==m and x["account"]=="HESCO"),ZERO)} for m in ("Cash","Bank","Other")]
            dataframe(modes)
            st.markdown("#### Agreements expiring within 30 days")
            dataframe([{"Project":s["project"],"Shop":s["shop_no"],"Tenant":s["tenant"],"Expiry":s["end_date"]} for s in eligible if s["end_date"] and TODAY<=s["end_date"]<=TODAY+timedelta(days=30)])
    elif page=="Projects & shops":
        st.subheader("Projects & rental shops")
        with st.expander("Register project",expanded=not projects):
            with st.form("project",clear_on_submit=True):
                name=st.text_input("Project name")
                if st.form_submit_button("Save project",type="primary"): perform(lambda:store.add_project(session,name))
        if projects:
            with st.expander("Register shop",expanded=not shops):
                with st.form("shop"):
                    a,b=st.columns(2)
                    pid=a.selectbox("Project",projects,format_func=lambda x:x["name"])["id"]
                    no=a.text_input("Shop number"); floor=b.text_input("Floor")
                    tenant=a.text_input("Tenant name"); phone=b.text_input("Contact number (optional)")
                    rent=a.number_input("Monthly rent (PKR)",min_value=0.0,step=500.0)
                    deposit=b.number_input("Security deposit (PKR)",min_value=0.0,step=500.0)
                    start=a.date_input("Agreement start",TODAY); expiry=b.date_input("Agreement expiry (optional)",value=None)
                    hesco=a.checkbox("HESCO applicable"); consumer=b.text_input("HESCO consumer number")
                    opening_rent=a.number_input("Opening rent arrears",min_value=0.0,step=100.0)
                    opening_hesco=b.number_input("Opening HESCO arrears",min_value=0.0,step=100.0)
                    opening_date=st.date_input("Opening balance date",TODAY)
                    if st.form_submit_button("Save shop",type="primary"):
                        s=dict(project_id=pid,shop_no=no,floor=floor,tenant=tenant,phone=phone,monthly_rent=rent,start_date=start,end_date=expiry,security_deposit=deposit,has_hesco=hesco,consumer_no=consumer)
                        perform(lambda:store.add_shop(session,s,opening_rent,opening_hesco,opening_date))
        dataframe(shops,["project","shop_no","floor","tenant","monthly_rent","has_hesco","consumer_no","start_date","end_date"])
    elif page=="Billing & payments":
        st.subheader("Billing & payments")
        tab1,tab2=st.tabs(["Generate monthly rent","Post individual transaction"])
        with tab1:
            st.write("Generate one rent charge for each eligible shop; existing monthly charges are skipped.")
            st.caption("Full month charged for any overlap with agreement. No prorating. Select the month before generating.")
            with st.form("generate"):
                month=st.date_input("Billing month (any day)",month_start(TODAY))
                choices={p["id"]:p["name"] for p in projects}
                pid=st.selectbox("Project scope",[None,*choices],format_func=lambda x:"All projects" if x is None else choices[x])
                confirm=st.checkbox("Confirm monthly rent generation")
                if st.form_submit_button("Generate rent",type="primary"):
                    if not confirm: st.error("Please confirm generation.")
                    else: perform(lambda:store.generate(session,month,pid),"New monthly rent charges")
        with tab2:
            s=shop_select(shops,key="entry_shop")
            if s:
                with st.form("entry"):
                    a,b=st.columns(2)
                    day=a.date_input("Posting date",TODAY)
                    account=b.selectbox("Account",["Rent","HESCO"] if s["has_hesco"] else ["Rent"])
                    kind=a.selectbox("Entry type",["Payment","Charge"])
                    amount=b.number_input("Amount (PKR)",min_value=0.0,step=100.0)
                    month=a.date_input("Billing month (charges only)",month_start(TODAY))
                    due=b.date_input("Bill due date (optional)",value=None)
                    mode=a.selectbox("Payment mode (payments only)",["Cash","Bank","Other"])
                    reference=b.text_input("Receipt / bank reference")
                    remarks=st.text_area("Remarks",max_chars=500)
                    if st.form_submit_button("Post transaction",type="primary"):
                        perform(lambda:store.post(session,sid=s["id"],day=day,account=account,kind=kind,amount=amount,bill_month=month_start(month),due=due,mode=mode,ref=reference,remarks=remarks),"Posted entry ID")
    elif page=="Individual ledger":
        st.subheader("Individual account ledger")
        s=shop_select(shops,key="ledger_shop")
        if s:
            kind=st.radio("Account",["Combined","Rent","HESCO"],horizontal=True)
            start,end=get_dates()
            all_entries=[e for e in store.entries(session,s["id"]) if kind=="Combined" or e["account"]==kind]
            prev=ledger([e for e in all_entries if e["entry_date"]<start])
            opening=prev[-1]["balance"] if prev else ZERO
            rows=ledger([e for e in all_entries if start<=e["entry_date"]<=end],opening)
            closing=rows[-1]["balance"] if rows else opening
            metric_row([("Opening balance",pk(opening)),("Debits",pk(sum((r["debit"] for r in rows),ZERO))),("Credits",pk(sum((r["credit"] for r in rows),ZERO))),("Closing balance",pk(closing))])
            keys=["entry_date","account","kind","remarks","debit","credit","balance","mode","reference"]
            headers=["Date","Account","Type","Details","Debit","Credit","Balance","Mode","Reference"]
            dataframe([{h:r[k] for h,k in zip(headers,keys)} for r in rows])
            export_rows=[[start,kind,"Opening","Brought forward",ZERO,ZERO,opening,"",""]]+[[r[k] for k in keys] for r in rows]+[[end,kind,"Closing","Balance carried forward",ZERO,ZERO,closing,"",""]]
            downloads(f"{kind} ledger",f"{display_shop(s)} | {start} to {end} | PKR",headers,export_rows)
    elif page=="Staff accounts":
        st.subheader("Admin · staff access")
        with st.form("staff"):
            un=st.text_input("New username"); pw=st.text_input("Initial password (12+ characters)",type="password")
            role=st.selectbox("Role",["staff","admin"])
            if st.form_submit_button("Create user"): perform(lambda:store.create_user(session,un,pw,role))
        users=store.users(session);dataframe(users)
        target=st.selectbox("Manage account",users,format_func=lambda u:u["username"])
        with st.form("manage"):
            active=st.checkbox("Active",value=target["active"]); newpw=st.text_input("Reset password (optional)",type="password")
            if st.form_submit_button("Save account changes"): perform(lambda:store.set_user(session,target["id"],active,newpw or None))
        st.caption("Password resets and status changes invalidate existing sessions. Staff can post records and view reports; only admins can manage accounts and void entries.")
    elif page=="Audit & corrections":
        st.subheader("Audit history & corrections")
        s=shop_select(shops,key="void_shop")
        if s:
            entries=store.entries(session,s["id"],True)
            dataframe(entries,["id","entry_date","account","kind","amount","remarks","operator","voided_at","void_reason"])
            active=[e for e in entries if not e["voided_at"]]
            if active:
                with st.form("void"):
                    e=st.selectbox("Entry to void",active,format_func=lambda x:f"#{x['id']} | {x['entry_date']} | {x['account']} {x['kind']} | {pk(x['amount'])}")
                    reason=st.text_input("Correction reason")
                    confirm=st.checkbox("Confirm void; original entry remains in audit history")
                    if st.form_submit_button("Void entry"):
                        if confirm: perform(lambda:store.void(session,e["id"],reason))
                        else: st.error("Confirm the correction.")
        st.caption("To correct a transaction, void the incorrect entry, then post the corrected entry. No hard deletion.")
        st.markdown("#### Latest 1,000 audit events")
        audit=store.audit(session)
        dataframe([{**a,"details":json.dumps(a["details"],default=str)} for a in audit])
except Exception as e: fail(e)
