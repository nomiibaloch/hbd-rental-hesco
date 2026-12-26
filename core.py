from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import base64, hashlib, hmac, os, re
ZERO = Decimal("0.00")
def money(value):
    try:
        d = Decimal(str(value))
        if not d.is_finite() or d < ZERO or d > Decimal("999999999999.99") or d != d.quantize(Decimal(".01")):
            raise ValueError("Invalid amount")
        return d.quantize(Decimal(".01"))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Enter a non-negative amount with at most two decimals.") from None
def month_start(d): return d.replace(day=1)
def next_month(d):
    return (d.replace(day=28)+timedelta(days=4)).replace(day=1)
def month_end(d): return next_month(d)-timedelta(days=1)
def clean(value, limit=150, required=False):
    value = str(value).strip()
    if len(value)>limit or (required and not value): raise ValueError("Required field is empty or too long.")
    return value
def username(value):
    v=clean(value,40,True).lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,40}",v): raise ValueError("Username: 3–40 lowercase letters, digits, dots, dashes or underscores.")
    return v
def password_hash(p):
    if not 12<=len(p)<=128: raise ValueError("Use a unique password of 12–128 characters.")
    salt=os.urandom(16)
    digest=hashlib.scrypt(p.encode(), salt=salt,n=32768,r=8,p=1,maxmem=64*1024*1024)
    return "scrypt$"+base64.b64encode(salt+digest).decode()
def verify(p, stored):
    try:
        if len(p)>128 or not stored.startswith("scrypt$"): return False
        raw=base64.b64decode(stored.split("$")[1],validate=True)
        if len(raw)!=80: return False
        return hmac.compare_digest(raw[16:],hashlib.scrypt(p.encode(),salt=raw[:16],n=32768,r=8,p=1,maxmem=64*1024*1024))
    except (ValueError, TypeError): return False
def ledger(entries, opening=ZERO):
    bal=opening
    result=[]
    for row in sorted(entries,key=lambda x:(x["entry_date"],x["id"])):
        if row.get("voided_at"): continue
        a=money(row["amount"])
        debit=a if row["kind"]!="Payment" else ZERO
        credit=a if row["kind"]=="Payment" else ZERO
        bal+=debit-credit
        result.append({**row,"debit":debit,"credit":credit,"balance":bal})
    return result
def summary(shops, entries, start, end):
    result=[]
    for s in shops:
        r={"project":s["project"],"shop":s["shop_no"],"tenant":s["tenant"],"shop_id":s["id"]}
        for k in ("rent","hesco"):
            for col in ("opening","billed","received","closing"): r[k+"_"+col]=ZERO
        result.append(r)
    index={r["shop_id"]:r for r in result}
    for t in entries:
        if t.get("voided_at") or t["entry_date"]>end or t["shop_id"] not in index: continue
        r=index[t["shop_id"]]; k=t["account"].lower(); a=money(t["amount"]); sign=-1 if t["kind"]=="Payment" else 1
        if t["entry_date"]<start: r[k+"_opening"]+=sign*a
        else: r[k+("_received" if sign<0 else "_billed")]+=a
    for r in result:
        for k in ("rent","hesco"):
            r[k+"_closing"]=r[k+"_opening"]+r[k+"_billed"]-r[k+"_received"]
        r["total"]=r["rent_closing"]+r["hesco_closing"]
    return result
