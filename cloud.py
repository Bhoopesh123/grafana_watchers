from dotenv import dotenv_values
import requests

env = dotenv_values(".env")
base = env["GRAFANA_URL"].rstrip("/")
def api(path, **kwargs):
    response = requests.request("POST" if "json" in kwargs else "GET", base + "/api/" + path,
        headers={"Authorization":"Bearer " + env["GRAFANA_SERVICE_ACCOUNT_TOKEN"]}, timeout=20, **kwargs)
    response.raise_for_status()
    return response.json()

def sources():
    available = api("datasources")
    result = {}
    for key, kind in zip(("MIMIR","LOKI","TEMPO"), ("prometheus","loki","tempo")):
        uid = env[key+"_UID"]
        matches = [s for s in available if s["type"] == kind and
                   (s["uid"] == uid if uid else s["name"].endswith("-"+{"prometheus":"prom","loki":"logs","tempo":"traces"}[kind]))]
        if len(matches)!=1:
            raise ValueError(f"Set {key}_UID to select one of {kind} sources")
        result[kind] = dict(type=kind, uid=matches[0]["uid"])
    return result

if __name__ == "__main__":
    print([(s["type"],s["name"]) for s in api("datasources") if s["type"] in ("prometheus","tempo","loki")])
