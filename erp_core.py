from core import summary, ZERO
def agreement_summary(agreements,entries,start,end):
    # Reuse validated V2 Decimal arithmetic, but partition balances by agreement.
    return summary([{"id":a["id"],"project":a["project"],"shop_no":a["shop_no"],"tenant":a["tenant"]} for a in agreements],
      [{**e,"shop_id":e["agreement_id"]} for e in entries],start,end)
def occupancy(units,agreements,end):
    ids={u["id"] for u in units}
    rented={a["shop_id"] for a in agreements if a["shop_id"] in ids and a["start_date"]<=end and (not a["end_date"] or a["end_date"]>=end)}
    return len(ids),len(rented),len(ids)-len(rented)
