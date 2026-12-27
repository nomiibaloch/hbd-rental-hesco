import time
from html import escape
from datetime import date, timedelta, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
import json
import pandas as pd
import streamlit as st
from psycopg import Error as DBError
from erp import ERP
from core import *
from exports import excel,pdf

st.set_page_config(page_title="Hayat Rental & HESCO",page_icon="🏢",layout="wide",initial_sidebar_state="auto")
st.html("""<style>
#MainMenu, [data-testid="stToolbarActions"], [data-testid="stDecoration"], [data-testid="stAppDeployButton"], footer {display:none!important;}
.stApp,[data-testid="stMain"] {background:#f3f5f8;color:#172b40;}
[data-testid="stHeader"] {background:transparent;}
.block-container {max-width:1440px;padding:2.5rem 1.5rem 1rem;}
[data-testid="stMain"] [data-testid="stVerticalBlock"] {gap:.65rem;}
[data-testid="stHorizontalBlock"] {gap:.65rem;}
[data-testid="stSidebar"], [data-testid="stSidebarContent"] {background:#142b45!important;}
@media(min-width:768px){[data-testid="stSidebar"][aria-expanded="true"]{width:205px!important;min-width:205px!important;max-width:205px!important;}}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding:1rem .75rem;}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap:.35rem;}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label {color:#edf3fa!important;font-size:13px!important;}
[data-testid="stSidebar"] [role="radiogroup"] {gap:1px;}
[data-testid="stSidebar"] [role="radiogroup"] label {padding:6px 9px;min-height:30px;border-radius:5px;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background:#315474;box-shadow:inset 3px 0 #d4b16a;}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {opacity:0;width:0;min-width:0;margin:0;}
[data-testid="stSidebar"] button {background:transparent!important;color:white!important;border:0!important;min-height:30px!important;justify-content:flex-start!important;padding:4px 10px!important;}
[data-testid="stSidebar"] button[kind="primary"] {background:#315474!important;box-shadow:inset 3px 0 #d4b16a;}
[data-testid="stSidebar"] button:hover {background:#243e5a!important;}
[data-testid="stSidebar"] button p {font-size:13px!important;}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap:2px!important;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {color:#cbd5e1!important;}
[data-testid="stMain"] [data-testid="stExpander"] {background:white;border-radius:6px;}
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p {line-height:1.45;}

.hayat-brand {display:flex;align-items:center;gap:9px;color:white;font-size:21px;letter-spacing:.08em;line-height:1.2;}.hayat-brand svg{width:34px;height:34px;color:#d4b16a;flex-shrink:0;}
.hayat-page {font-size:24px;font-weight:700;color:#142b45;line-height:1.25;margin:0;}.hayat-kicker {font-size:11px;color:#536579;letter-spacing:.08em;text-transform:uppercase;margin-bottom:3px;}
h1,h2,h3,h4 {color:#142b45;line-height:1.35!important;letter-spacing:0;} h1{font-size:1.6rem;}h2{font-size:1.25rem;}h3,h4{font-size:1.05rem;}
[data-testid="stWidgetLabel"] p {font-size:13px!important;color:#24384d;font-weight:550;}
[data-baseweb="input"],[data-baseweb="select"] > div,[data-baseweb="textarea"] {background:#fff!important;border-color:#c5d0dd!important;border-radius:6px!important;}
[data-testid="stMain"] button[kind="primary"],[data-testid="stMain"] button[kind="primaryFormSubmit"],[data-testid="stFormSubmitButton"] button {background:#142b45!important;color:white!important;border-color:#142b45!important;}
[data-testid="stMain"] button[kind="secondary"] {background:white;border:1px solid #b9c7d6;color:#142b45;min-height:34px;border-radius:6px;}
[data-testid="stMain"] button p {font-size:13px;font-weight:550;}
[data-testid="stForm"] {background:white;border:1px solid #d7e0ea;border-radius:8px;padding:14px;}
[data-testid="stDataFrame"] {border:1px solid #d7e0ea;border-radius:6px;}
[data-testid="stMetric"] {background:white;border:1px solid #d7e0ea;border-radius:7px;padding:9px 11px;}
[data-testid="stMetricValue"] {font-size:20px;font-weight:700;color:#142b45;}
.hayat-metrics {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;}
.hayat-metric {background:#fff;border:1px solid #d7e0ea;border-radius:7px;padding:9px 11px;min-width:0;}
.hayat-metric span {display:block;color:#526579;font-size:12px;line-height:1.3;}.hayat-metric strong {display:block;color:#142b45;font-size:clamp(15px,1.45vw,21px);line-height:1.35;margin-top:4px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums;}
@media(max-width:700px){.block-container{padding:3rem .8rem 1rem;}.hayat-metrics{grid-template-columns:repeat(2,minmax(0,1fr));}.hayat-page{font-size:21px;}}
</style>""")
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
    c1.download_button("Download Excel",excel(title,headers,rows),"Hayat_report.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c2.download_button("Download PDF",pdf(title,subtitle,headers,rows),"Hayat_report.pdf","application/pdf")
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
    cards="".join(f'<div class="hayat-metric"><span>{escape(str(label))}</span><strong>{escape(str(val))}</strong></div>' for label,val in values)
    st.html('<div class="hayat-metrics">'+cards+'</div>')

from erp_core import agreement_summary, occupancy

@st.cache_resource
def initialize_store():
    store=ERP(st.secrets["postgres"])
    store.ready()
    store.bootstrap(st.secrets.get("bootstrap_admin_username","admin"),st.secrets.get("bootstrap_admin_password",""))
    return store

try:
    demo=bool(st.secrets.get("demo_mode",True))
    store=initialize_store()
except Exception as e:
    st.error("Setup incomplete. Import migration_v3.sql after taking a backup; verify your existing Streamlit Secrets.")
    if isinstance(e,ValueError): st.caption(str(e))
    st.stop()
if "user" not in st.session_state:
    st.html("""<style>
    [data-testid="stAppViewContainer"], [data-testid="stMain"], .stApp{background:#102944!important;color:#172b40!important;}
    [data-testid="stHeader"], [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"]{display:none!important;}
    .block-container{max-width:410px!important;min-height:100svh;min-height:100dvh;display:flex;flex-direction:column;justify-content:center;padding:12px 16px!important;box-sizing:border-box;}
    .block-container > [data-testid="stVerticalBlock"]{gap:10px;}
    .login-brand{text-align:center;color:#102944;line-height:1.2;border-bottom:1px solid #e2e8f0;padding-bottom:14px;margin-bottom:3px;}
    .login-brand svg{display:block;margin:0 auto 7px;color:#a47b32;}
    .login-brand strong{font-size:25px;letter-spacing:.15em;}
    .login-brand h1{font-size:14px!important;color:#475569;margin:4px 0!important;font-weight:600;}
    .login-welcome{text-align:left;font-size:20px;font-weight:700;color:#102944;margin-top:5px;}
    .login-sub{text-align:left;color:#475569;font-size:13px;margin:3px 0 5px;}
    [data-testid="stForm"]{padding:20px!important;border-radius:12px!important;background:#fff!important;border:1px solid #dce2ea!important;box-shadow:0 12px 36px #0003;}
    [data-testid="stForm"] [data-testid="stVerticalBlock"]{gap:10px;}
    [data-testid="stForm"] label,[data-testid="stForm"] label p{color:#102944!important;font-weight:600!important;font-size:13px!important;}
    [data-testid="stForm"] [data-baseweb="input"]{background:#f8fafc!important;border:1px solid #aebccc!important;border-radius:6px!important;min-height:40px;}
    [data-testid="stForm"] input{color:#102944!important;background:transparent!important;font-size:16px!important;}
    [data-testid="stForm"] input::placeholder{color:#64748b!important;opacity:1;}
    [data-testid="stForm"] [data-baseweb="input"]:focus-within{outline:2px solid #52769c;outline-offset:1px;}
    [data-testid="stForm"] [data-baseweb="input"] button{color:#102944!important;background:transparent!important;}
    [data-testid="stFormSubmitButton"] button, [data-testid="stForm"] button[kind="primaryFormSubmit"]{background:#102944!important;color:#fff!important;border:1px solid #102944!important;min-height:42px;border-radius:6px!important;font-weight:600!important;}
    [data-testid="stFormSubmitButton"] button p{color:#fff!important;}
    [data-testid="stForm"] button[type="submit"]{background:#142b45!important;color:white!important;border-color:#142b45!important;}
    [data-testid="stFormSubmitButton"] button:hover{background:#23486b!important;}
    .login-foot{text-align:center;color:#dbe5ef;font-size:11px;line-height:1.4;}
    [data-testid="stForm"] .login-foot{color:#475569;}
    @media(max-height:650px){.block-container{padding:8px 14px!important}.login-brand{padding-bottom:7px}.login-brand svg{width:34px;height:34px;margin-bottom:3px}.login-brand strong{font-size:20px}.login-brand h1{font-size:12px!important}[data-testid="stForm"]{padding:14px!important}[data-testid="stForm"] [data-testid="stVerticalBlock"]{gap:5px}.login-welcome{font-size:17px}.login-sub{margin:2px 0}.login-foot{font-size:10px}}
    </style>""")
    with st.form("login"):
        st.html('<div class="login-brand"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="48" height="48" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.8" stroke-linejoin="round"><path d="M8 54H56M12 54V29L24 22V54M26 54V9L39 16V54M42 54V25L52 31V54M31 22H35M31 30H35M31 38H35M16 35H20M16 43H20M46 37H49M46 45H49"/></g></svg><strong>HAYAT</strong><h1>Rental &amp; HESCO</h1></div><div class="login-welcome">Sign in</div><div class="login-sub">Enter your staff account credentials.</div>')
        un=st.text_input("Username",max_chars=40,placeholder="Enter username")
        pw=st.text_input("Password",type="password",max_chars=128,placeholder="Enter password")
        submit=st.form_submit_button("Sign in",type="primary",use_container_width=True)
        st.markdown('<div class="login-foot">Authorized staff access</div>',unsafe_allow_html=True)
    st.markdown('<div class="login-foot">© 2026 Hayat Builders &amp; Developers'+(' · Demo environment' if demo else '')+'</div>',unsafe_allow_html=True)
    if submit:
        try:
            if time.time()-st.session_state.get("last_attempt",0)<2: st.error("Please wait before trying again.")
            else:
                st.session_state.last_attempt=time.time(); u=store.authenticate(un,pw)
                if u:
                    st.session_state.user=u; st.session_state.activity=time.time();st.session_state.login_time=time.time();st.rerun()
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
    st.markdown('<div class="hayat-brand"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="52" height="52" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.8" stroke-linejoin="round"><path d="M8 54H56M12 54V29L24 22V54M26 54V9L39 16V54M42 54V25L52 31V54M31 22H35M31 30H35M31 38H35M16 35H20M16 43H20M46 37H49M46 45H49"/></g></svg><b>HAYAT</b></div>',unsafe_allow_html=True)
    st.caption("RENTAL & HESCO · V3.6")
    st.caption(f"{actor['username']} · {actor['role'].title()}")
    pages=["Dashboard","Projects","Floors","Shops / units","Customers","Agreements","Customer profile","Monthly rent","Reports"]
    if admin: pages+=["User management","Audit & corrections","Electricity archive"]
    else: pages=["Dashboard","Shops / units","Customers","Agreements","Customer profile"]
    icons={"Dashboard":"▦", "Projects":"▣", "Floors":"▤", "Shops / units":"▥", "Customers":"♙", "Agreements":"▧", "Customer profile":"◉", "Monthly rent":"▩", "Reports":"▥", "User management":"⚙", "Audit & corrections":"✓"}
    icons["Electricity archive"]="▤"
    if st.session_state.get("navigation") not in pages: st.session_state.navigation="Dashboard"
    for name in pages:
        st.button(name, key="nav_"+name, type="primary" if st.session_state.navigation==name else "secondary", use_container_width=True, on_click=lambda n=name: st.session_state.update(navigation=n))
    page=st.session_state.navigation
    if st.button("Sign out",use_container_width=True): st.session_state.clear();st.rerun()
def go(page_name, profile_tab=None):
    st.session_state.navigation=page_name
    if profile_tab is not None: st.session_state.profile_tab=profile_tab

if "flash" in st.session_state: st.success(st.session_state.pop("flash"))

def pick(label,rows,fmt,key):
    if not rows: st.info("No eligible records. Complete registration first.");return None
    by={r["id"]:r for r in rows}
    k=st.selectbox(label,list(by),format_func=lambda x:fmt(by[x]),key=key)
    return by[k]
def pchoose(rows,key): return pick("Project",rows,lambda x:x["name"],key)
def agreement_label(a):return f"{a['project']} / {a['floor']} / {a['shop_no']} — {a['tenant']} (#{a['id']})"
def date_status(a):
    return "Upcoming" if TODAY<a["start_date"] else "Expired" if a["end_date"] and TODAY>a["end_date"] else "Active"
def bill_form(a,kind,account,key):
    with st.form(key,clear_on_submit=True):
        c,d=st.columns(2)
        day=c.date_input("Posting date",TODAY)
        amount=d.number_input("Amount (PKR)",min_value=0.0,step=100.0,value=float(a["monthly_rent"]) if account=="Rent" and kind=="Charge" else 0.0)
        month=c.date_input("Billing month",month_start(TODAY)) if kind=="Charge" else None
        due=d.date_input("Due date (optional)",None) if kind=="Charge" else None
        mode=c.selectbox("Payment method",["Cash","Bank","Other"]) if kind=="Payment" else None
        ref=d.text_input("Receipt / bank reference" if kind=="Payment" else "Bill reference")
        remarks=st.text_area("Remarks",max_chars=500)
        if st.form_submit_button("Post "+kind.lower(),type="primary"):
            perform(lambda:store.post_agreement(session,aid=a["id"],day=day,account=account,kind=kind,amount=amount,bill_month=month,due=due,mode=mode,ref=ref,remarks=remarks),"Posted entry ID")
def ledger_view(a,records):
    kind=st.radio("Ledger account",["Combined","Rent","HESCO"],horizontal=True,key="ledger_account")
    start,end=get_dates()
    es=[r for r in records if kind=="Combined" or r["account"]==kind]
    prior=ledger([x for x in es if x["entry_date"]<start]); opening=prior[-1]["balance"] if prior else ZERO
    rows=ledger([x for x in es if start<=x["entry_date"]<=end],opening);closing=rows[-1]["balance"] if rows else opening
    metric_row([("Opening",pk(opening)),("Debits",pk(sum((x["debit"] for x in rows),ZERO))),("Credits",pk(sum((x["credit"] for x in rows),ZERO))),("Closing",pk(closing))])
    keys=["entry_date","account","kind","remarks","debit","credit","balance","mode","reference"]
    headers=["Date","Account","Type","Details","Debit","Credit","Balance","Mode","Reference"]
    dataframe([{h:r[k] for h,k in zip(headers,keys)} for r in rows])
    out=[[start,kind,"Opening","Brought forward",ZERO,ZERO,opening,"",""]]+[[r[k] for k in keys] for r in rows]
    out.append([end,kind,"Closing","Carried forward",ZERO,ZERO,closing,"",""])
    downloads(f"{kind} agreement ledger",f"{agreement_label(a)} | {start} to {end} | PKR",headers,out)
try:
    all_projects=store.projects(session)
    scope={p["id"]:p["name"] for p in all_projects}
    if st.session_state.get("global_project") not in [None,*scope]: st.session_state.global_project=None
    left,right=st.columns([3,2])
    left.markdown('<div class="hayat-kicker">Hayat Rental &amp; HESCO'+(" · Demo" if demo else "")+'</div><div class="hayat-page">'+escape(page)+'</div>',unsafe_allow_html=True)
    pid=right.selectbox("Select project",[None,*scope],format_func=lambda x:"All Projects" if x is None else scope[x],key="global_project",label_visibility="visible")

    projects=[p for p in all_projects if pid is None or p["id"]==pid]
    def scoped(rows): return [r for r in rows if pid is None or r["project_id"]==pid]
    floors=scoped(store.floors(session)) if page in ("Floors","Shops / units") else []
    units=scoped(store.units(session)) if page in ("Dashboard","Reports","Shops / units","Agreements") else []
    customers=scoped(store.customers(session)) if page in ("Customers","Agreements","Customer profile") else []
    agreements=scoped(store.agreements(session)) if page in ("Dashboard","Reports","Shops / units","Agreements","Customer profile","Audit & corrections") else []
    if not projects and not admin:
        st.info("No projects assigned. Ask your administrator to assign your projects.");st.stop()
    if page in ("Dashboard","Reports"):
        if page=="Dashboard":
            with st.expander("Reporting period",expanded=False):
                start,end=get_dates()
            st.caption(f"Reporting period: {start:%d %b %Y} – {end:%d %b %Y}")
        else:
            start,end=get_dates()
        aa=[a for a in agreements if pid is None or a["project_id"]==pid]
        uu=[u for u in units if pid is None or u["project_id"]==pid]
        es=store.entries(session)
        rows=agreement_summary(aa,es,start,end)
        n,rented,vacant=occupancy(uu,aa,end)
        def total(k):return sum((r[k] for r in rows),ZERO)
        metric_row([("Units",n),("Rented",rented),("Vacant",vacant),("Occupancy",f"{rented/n:.1%}" if n else "0%")])
        metric_row([("Rent billed",pk(total("rent_billed"))),("Rent received",pk(total("rent_received"))),("HESCO billed",pk(total("hesco_billed"))),("HESCO received",pk(total("hesco_received")))])
        outstanding=sum((max(ZERO,r["rent_closing"])+max(ZERO,r["hesco_closing"]) for r in rows),ZERO)
        advances=sum((max(ZERO,-r["rent_closing"])+max(ZERO,-r["hesco_closing"]) for r in rows),ZERO)
        metric_row([("Rent net balance",pk(total("rent_closing"))),("HESCO net balance",pk(total("hesco_closing"))),("Gross outstanding",pk(outstanding)),("Advances",pk(advances))])
        if page=="Dashboard":
            actions=[("Add customer","Customers",None),("Add unit","Shops / units",None),("Post rent","Customer profile","Rent charge"),("HESCO bill","Customer profile","HESCO bill"),("Receive payment","Customer profile","Receive payment")]
            actions=[a for a in actions if a[1] in pages]
            for col,(label,dest,tab) in zip(st.columns(len(actions)),actions):
                col.button(label,key="quick_"+label,on_click=go,args=(dest,tab),use_container_width=True)
        with st.expander("Calculation notes",expanded=False):
            st.caption("As of selected closing date. Net balance includes advances; charges and collections use posting date. Recovery ratio is collections / charges for period (not allocation to individual bills).")
        if page=="Dashboard":
            recovery=st.expander("Project recovery & collection ratios",expanded=False)
            l,r=recovery.columns([3,2])
            with l:
                st.markdown("#### Project recovery")
                chart={}
                for x in rows:
                    z=chart.setdefault(x["project"],[ZERO,ZERO]);z[0]+=x["rent_billed"]+x["hesco_billed"];z[1]+=x["rent_received"]+x["hesco_received"]
                if chart: st.bar_chart(pd.DataFrame.from_dict(chart,orient="index",columns=["Billed","Received"]).astype(float),color=["#B8934E","#244C72"],height=220)
                else: st.info("No charges posted yet.")
            with r:
                st.markdown("#### Collection ratios")
                for label,billed,paid in [("Rent",total("rent_billed"),total("rent_received")),("HESCO",total("hesco_billed"),total("hesco_received"))]:
                    ratio=float(paid/billed) if billed else 0
                    st.write(f"{label}: {ratio:.1%}" if billed else f"{label}: no billed amount")
                    st.progress(min(1.0,max(0.0,ratio)))
        if page=="Dashboard":
            details=st.expander("Detailed balances & recent payments",expanded=False)
        else:
            details=st.container()
        with details:
            st.markdown("#### Agreement-wise balances")
            keys=["project","shop","tenant","shop_id","rent_opening","rent_billed","rent_received","rent_closing","hesco_opening","hesco_billed","hesco_received","hesco_closing","total"]
            headers=["Project","Unit","Customer","Agreement ID","Rent opening","Rent billed","Rent received","Rent closing","HESCO opening","HESCO billed","HESCO received","HESCO closing","Net total"]
            only=st.checkbox("Outstanding accounts only")
            visible=[x for x in rows if not only or x["rent_closing"]>0 or x["hesco_closing"]>0]
            dataframe([{h:x[k] for h,k in zip(headers,keys)} for x in visible])
            downloads("Agreement-wise recovery summary",f"{start} to {end} | PKR",headers,[[x[k] for k in keys] for x in visible])
            ids={a["id"] for a in aa}
            payments=[x for x in es if x["agreement_id"] in ids and x["kind"]=="Payment" and start<=x["entry_date"]<=end]
            st.markdown("#### Recent payments" if page=="Dashboard" else "#### Cash / bank collection")
            if page=="Dashboard": dataframe(list(reversed(payments[-10:])),["entry_date","project","shop_no","tenant","account","amount","mode"])
            else:
                dataframe([{"Mode":m,"Rent":sum((x["amount"] for x in payments if x["mode"]==m and x["account"]=="Rent"),ZERO),"HESCO":sum((x["amount"] for x in payments if x["mode"]==m and x["account"]=="HESCO"),ZERO)} for m in ("Cash","Bank","Other")])
                st.markdown("#### Agreements expiring in 30 days")
                dataframe([{"Project":x["project"],"Unit":x["shop_no"],"Customer":x["tenant"],"Expiry":x["end_date"]} for x in aa if x["end_date"] and TODAY<=x["end_date"]<=TODAY+timedelta(days=30)])
    elif page=="Electricity archive" and admin:
        from electricity_archive import archive_page
        archive_page(store,session,scope.get(pid))
    elif page=="Projects" and admin:
        st.subheader("Projects")
        if admin:
            with st.form("add_project",clear_on_submit=True):
                name=st.text_input("Project name")
                if st.form_submit_button("Add project",type="primary"):perform(lambda:store.add_project(session,name))
        dataframe(projects,["id","name"])
    elif page=="Floors" and admin:
        st.subheader("Floor register")
        p=pchoose(projects,"floor_project")
        if p:
            with st.form("floor",clear_on_submit=True):
                name=st.text_input("Floor name")
                if st.form_submit_button("Add floor",type="primary"):perform(lambda:store.add_floor(session,p["id"],name))
            dataframe([x for x in floors if x["project_id"]==p["id"]],["id","project","name"])
    elif page=="Shops / units":
        st.subheader("Unit inventory")
        p=pchoose(projects,"unit_project")
        if p:
            f=pick("Floor",[x for x in floors if x["project_id"]==p["id"]],lambda x:x["name"],"unit_floor")
            if f:
                with st.form("unit",clear_on_submit=True):
                    a,b=st.columns(2);no=a.text_input("Shop / unit number");area=b.number_input("Area (sq ft)",min_value=0.0,step=10.0)
                    if st.form_submit_button("Add unit",type="primary"):perform(lambda:store.add_unit(session,p["id"],f["id"],no,area))
            q=st.text_input("Search unit number or floor",key="unit_search").strip().casefold()
            occupied={a["shop_id"] for a in agreements if date_status(a)=="Active"}
            dataframe([{**x,"Status":"Rented" if x["id"] in occupied else "Vacant"} for x in units if x["project_id"]==p["id"] and (not q or q in str(x["shop_no"]).casefold() or q in str(x["floor"]).casefold())],["project","floor","shop_no","area_sqft","Status"])
    elif page=="Customers":
        st.subheader("Customer register")
        p=pchoose(projects,"customer_project")
        if p:
            with st.form("customer",clear_on_submit=True):
                a,b=st.columns(2)
                name=a.text_input("Customer name");guardian=b.text_input("Father / guardian name")
                phone=a.text_input("Phone (demo only)");cnic=b.text_input("CNIC (fictional only)")
                address=st.text_area("Address (optional)")
                if st.form_submit_button("Add customer",type="primary"):perform(lambda:store.add_customer(session,p["id"],name,guardian,phone,cnic,address))
            st.markdown("#### Customer directory")
            q=st.text_input("Search name, guardian or phone",key="customer_search").strip().casefold()
            dataframe([x for x in customers if x["project_id"]==p["id"] and (not q or any(q in str(x.get(k,"")).casefold() for k in ("name","guardian","phone")))],["id","project","name","guardian","phone"])
    elif page=="Agreements":
        st.subheader("Rental agreements")
        p=pchoose(projects,"agr_project")
        if p:
            unit=pick("Unit",[x for x in units if x["project_id"]==p["id"]],lambda x:f"{x['floor']} / {x['shop_no']}","agr_unit")
            cust=pick("Customer",[x for x in customers if x["project_id"]==p["id"]],lambda x:f"{x['name']} (#{x['id']})","agr_cust")
            if unit and cust:
                with st.form("agreement"):
                    a,b=st.columns(2)
                    start=a.date_input("Start date",TODAY);end=b.date_input("Expiry date (optional)",None)
                    rent=a.number_input("Monthly rent (PKR)",min_value=0.0,step=500.0);deposit=b.number_input("Security deposit (PKR)",min_value=0.0,step=500.0)
                    hesco=a.checkbox("HESCO applicable");consumer=b.text_input("Consumer no.")
                    if st.form_submit_button("Create agreement",type="primary"):perform(lambda:store.add_agreement(session,unit["id"],cust["id"],start,end,rent,deposit,hesco,consumer))
            dataframe([{**x,"Status":date_status(x)} for x in agreements if x["project_id"]==p["id"]],["id","shop_no","tenant","start_date","end_date","monthly_rent","has_hesco","Status"])
        if admin:
            with st.expander("Close / shorten agreement"):
                a=pick("Agreement",agreements,agreement_label,"close_agr")
                if a:
                    with st.form("close"):
                        end=st.date_input("Final date",TODAY);confirm=st.checkbox("Confirm closing; historical entries remain")
                        if st.form_submit_button("Close agreement"):
                            if confirm:perform(lambda:store.close_agreement(session,a["id"],end))
                            else:st.error("Confirmation required.")
    elif page=="Customer profile":
        st.subheader("Customer accounts")
        c=pick("Customer",customers,lambda x:f"{x['project']} — {x['name']} (#{x['id']})","profile_customer")
        if c:
            a=pick("Rental agreement",[x for x in agreements if x["customer_id"]==c["id"]],agreement_label,"profile_agreement")
            if a:
                st.subheader(c["name"])
                st.caption(f"{a['project']} · {a['floor']} · Shop {a['shop_no']} · {date_status(a)}")
                records=store.entries(session,a["id"])
                rr=agreement_summary([a],records,month_start(TODAY),TODAY)[0]
                metric_row([("Monthly rent",pk(a["monthly_rent"])),("Deposit reference",pk(a["deposit"])),("Rent balance",pk(rr["rent_closing"])),("HESCO balance",pk(rr["hesco_closing"]))])
                profile_tabs=["Rent charge","HESCO bill","Receive payment","Ledger","Receipt"]
                if admin: profile_tabs.append("Opening arrears")
                if st.session_state.get("profile_tab") not in profile_tabs: st.session_state.profile_tab="Ledger"
                tab=st.segmented_control("Account workspace",profile_tabs,key="profile_tab")
                if tab=="Rent charge":bill_form(a,"Charge","Rent","rent_charge")
                elif tab=="HESCO bill":
                    if a["has_hesco"]:bill_form(a,"Charge","HESCO","hesco_charge")
                    else:st.info("HESCO not applicable to this agreement.")
                elif tab=="Receive payment":
                    kind=st.radio("Payment for",["Rent","HESCO"] if a["has_hesco"] else ["Rent"],horizontal=True)
                    bill_form(a,"Payment",kind,"payment_"+kind)
                elif tab=="Ledger":ledger_view(a,records)
                elif tab=="Opening arrears":
                    st.caption("Admin only. One opening arrears entry per unit and account, including existing V2 openings. Do not duplicate already billed amounts.")
                    kind=st.radio("Opening account",["Rent","HESCO"] if a["has_hesco"] else ["Rent"],horizontal=True)
                    bill_form(a,"Opening",kind,"opening_"+kind)
                elif tab=="Receipt":
                    e=pick("Payment receipt",[x for x in records if x["kind"]=="Payment"],lambda x:f"HBD-{x['id']:06d} | {x['entry_date']} | {x['account']} | {pk(x['amount'])}","receipt_entry")
                    if e:
                        headers=["Particulars","Details"];rr=[["Receipt no.",f"HBD-{e['id']:06d}"],["Date",e["entry_date"]],["Customer",a["tenant"]],["Project / Floor / Unit",f"{a['project']} / {a['floor']} / {a['shop_no']}"],["Account",e["account"]],["Amount (PKR)",e["amount"]],["Mode",e["mode"]],["Reference",e["reference"]],["Recorded by",e["operator"]]]
                        dataframe([dict(zip(headers,x)) for x in rr])
                        st.download_button("Download payment receipt PDF",pdf("Payment receipt",f"HBD-{e['id']:06d} | PKR",headers,rr),f"HBD-receipt-{e['id']}.pdf","application/pdf")
    elif page=="Monthly rent" and admin:
        st.subheader("Generate monthly rent")
        p=pchoose(projects,"generate_project")
        if p:
            with st.form("monthly"):
                month=st.date_input("Billing month",month_start(TODAY));confirm=st.checkbox("Confirm rent generation")
                st.caption("Full monthly charge; duplicates skipped, turnover months with multiple agreements require manual review.")
                if st.form_submit_button("Generate rent",type="primary"):
                    if confirm:perform(lambda:store.generate_rent(session,p["id"],month),"Rent generation result")
                    else:st.error("Confirm first.")
    elif page=="User management" and admin:
        st.subheader("Users & project access")
        with st.form("new_user",clear_on_submit=True):
            a,b=st.columns(2);un=a.text_input("Username");pw=b.text_input("Initial password (12+ characters)",type="password");role=a.selectbox("Role",["staff","admin"])
            if st.form_submit_button("Create user",type="primary"):perform(lambda:store.create_user(session,un,pw,role))
        st.markdown("### Manage existing users & project permissions")
        st.caption("Select the staff username below, then select projects and save permissions. Admin accounts have all-project access.")
        users=store.users(session)
        staff=[u for u in users if u["role"]=="staff"]
        target=pick("Select user to manage",staff+[u for u in users if u["role"]!="staff"],lambda x:f"{x['username']} · {x['role']}","manage_user")
        if target:
            with st.form("manage_"+str(target["id"])):
                active=st.checkbox("Active",value=target["active"]);pw=st.text_input("Reset password (optional)",type="password")
                if st.form_submit_button("Save status / password"):perform(lambda:store.set_user(session,target["id"],active,pw or None))
            if target["role"]=="staff":
                st.markdown("#### Assign projects")
                options={p["id"]:p["name"] for p in all_projects}
                old=store.assignments(session,target["id"])
                with st.form("assign_"+str(target["id"])):
                    ids=st.multiselect("Assigned projects",list(options),default=[i for i in old if i in options],format_func=lambda x:options[x])
                    if st.form_submit_button("Save project permissions",type="primary"):perform(lambda:store.assign(session,target["id"],ids))
            else:st.info("Admin has all-project access.")
        st.markdown("#### User directory")
        dataframe(users,["username","role","active"])
    elif page=="Audit & corrections" and admin:
        st.subheader("Corrections & audit")
        a=pick("Agreement",agreements,agreement_label,"void_agreement")
        if a:
            entries=store.entries(session,a["id"],True)
            dataframe(entries,["id","entry_date","account","kind","amount","remarks","operator","voided_at","void_reason"])
            e=pick("Active entry to void",[x for x in entries if not x["voided_at"]],lambda x:f"#{x['id']} {x['account']} {x['kind']} {pk(x['amount'])}","void_entry")
            if e:
                with st.form("void"):
                    reason=st.text_input("Reason");confirm=st.checkbox("Confirm void (original retained)")
                    if st.form_submit_button("Void entry"):
                        if confirm:perform(lambda:store.void(session,e["id"],reason))
                        else:st.error("Confirm first.")
        audit=store.audit(session);dataframe([{**a,"details":json.dumps(a["details"],default=str)} for a in audit])
except Exception as e:fail(e)
