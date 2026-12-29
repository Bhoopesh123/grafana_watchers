from cloud import api, sources
from dashboard import stats, total, logql
from pathlib import Path
import math

ds = sources()

def query(kind, path, **params):
    return api("datasources/proxy/uid/"+ds[kind]["uid"]+"/"+path,params=params)

def prom(expr):
    rows = query("prometheus","api/v1/query",query=expr)["data"]["result"]
    if not rows:
        raise RuntimeError("No metric data yet. Retry after two export intervals.")
    return float(rows[0]["value"][1])

if __name__ == "__main__":
    values = [prom(row[1]) for row in stats]
    for row,value in zip(stats,values):
        print(row[0],round(value,3))
    print("Checkouts/s",round(prom(total),2))
    lines = Path(".run/load.log").read_text().splitlines()
    tid = lines[max(0,len(lines)-60)].split()[1]
    logs = query("loki","loki/api/v1/query_range",query=logql+' | checkout_trace_id="'+tid+'"',limit=1)["data"]["result"]
    assert logs, "Missing matching log"
    trace = query("tempo","api/traces/"+tid)
    names = {span["name"] for batch in trace["batches"] for scope in batch["scopeSpans"] for span in scope["spans"]}
    print("Correlated log and trace",tid,sorted(names))
    assert {"POST /checkout","payment.authorize","inventory.reserve","order.create"} <= names
    n,errors,p95,timeouts = values
    assert all(map(math.isfinite,values)) and n>=100 and errors<1 and p95<.5 and timeouts==0, "Baseline not met"
