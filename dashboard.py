from cloud import api, sources, base
from requests import HTTPError

uid = "checkout-demo-local"
scope = 'job="checkout-demo",deployment_environment_name="local"'
def rate(metric, extra=""):
    return f"sum(rate({metric}{{{scope}{extra}}}[5m]))"

total = rate("checkout_requests_total")
errors = rate("checkout_requests_total", ',outcome="error"')
failure = f"100 * ({errors} or 0 * {total}) / {total}"
latency = f'histogram_quantile(0.95, sum by (le) (rate(checkout_duration_seconds_bucket{{{scope}}}[5m])))'
timeouts = f'sum(increase(checkout_payment_timeouts_total{{{scope}}}[5m]))'
volume = f'sum(increase(checkout_requests_total{{{scope}}}[5m]))'
logql = '{service_name="checkout-demo"} |= "checkout_completed"'
stats = [
    ("Checkouts · 5 min", volume, "short", 0, None),
    ("Failure rate", failure, "percent", 2, 1),
    ("P95 checkout time", latency, "s", 3, .5),
    ("Payment timeouts · 5 min", timeouts, "short", 0, 1),
]

def build(ds):
    panels = []
    def add(title, kind, pos, expr, unit="short", decimals=2, limit=None, source="prometheus"):
        x,y,w,h = pos
        target = {"refId":"A","datasource":ds[source],"expr":expr,"legendFormat":title}
        options = {}
        defaults = {"unit":unit,"decimals":decimals}
        if kind=="stat":
            target.update(instant=True, range=False)
            options = {"graphMode":"none","textMode":"value","colorMode":"value"}
            if limit:
                defaults.update(color={"mode":"thresholds"}, thresholds={"mode":"absolute","steps":[
                    {"value":None,"color":"green"},{"value":limit,"color":"red"}]})
        if kind=="logs":
            options = {"showTime":True,"showLabels":False,"sortOrder":"Descending"}
            target.update(maxLines=100,queryType="range")
        panels.append(dict(id=len(panels)+1,title=title,type=kind,datasource=ds[source],
            gridPos=dict(x=x,y=y,w=w,h=h),targets=[target],options=options,
            fieldConfig={"defaults":defaults,"overrides":[]}))
    for i,(title,*args) in enumerate(stats):
        add(title,"stat",(6*i,0,6,4),*args)
    add("Checkout throughput","timeseries",(0,4,8,8),total,"reqps")
    add("Failures","timeseries",(8,4,8,8),failure,"percent")
    add("P95 latency","timeseries",(16,4,8,8),latency,"s",3)
    add("Recent checkouts · expand a log for its trace ID","logs",(0,12,24,9),logql,source="loki")
    return dict(uid=uid,title="Checkout Demo · Service Health",schemaVersion=39,
        tags=["checkout-demo"],refresh="10s",time={"from":"now-15m","to":"now"},
        description="Local synthetic checkout. Five-minute rolling metrics. Interpret health after 100 requests.",
        panels=panels)

if __name__=="__main__":
    try:
        record = api("dashboards/uid/"+uid)
    except HTTPError as exc:
        if exc.response.status_code != 404:
            raise
        record = api("dashboards/db",json={"dashboard":build(sources()),"overwrite":False})
    saved = api("dashboards/uid/"+uid)
    assert saved["dashboard"]["panels"] and len(saved["dashboard"]["panels"])==8
    print(base+saved["meta"]["url"])
