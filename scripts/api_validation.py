"""Bounded public API probes; not a production client."""
import datetime as dt
import json
import math
import pathlib
import time
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

OUT = pathlib.Path("api-validation-results")
MAX_BYTES = 2_000_000
# Public reference point: central Tours, not a user's address.
LAT, LON = 47.394, 0.684
BASE = "https://hubeau.eaufrance.fr/api/v1/niveaux_nappes"
REPORT = []

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = urllib.request.build_opener(NoRedirect())

def probe(name, base, params, kind="json"):
    url = base + "?" + urllib.parse.urlencode(params)
    start = time.monotonic()
    record = {"probe": name, "url": url, "checked_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    data = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "HydroFrance-API-qualification/0.0.1", "Accept": "application/json" if kind == "json" else "application/xml,text/xml"})
        with OPENER.open(req, timeout=25) as response:
            record["http_status"] = response.status
            record["content_type"] = response.headers.get("Content-Type")
            record["retry_after"] = response.headers.get("Retry-After")
            raw = response.read(MAX_BYTES + 1)
        record["bytes"] = len(raw)
        if len(raw) > MAX_BYTES:
            raise ValueError("response exceeds size limit")
        if kind == "json":
            data = json.loads(raw)
            rows = data.get("data") if isinstance(data, dict) else data
            record["top_level_keys"] = sorted(data) if isinstance(data, dict) else []
            record["row_count"] = len(rows) if isinstance(rows, list) else None
            if isinstance(rows, list):
                record["fields"] = {key: sorted({type(row[key]).__name__ for row in rows if isinstance(row, dict) and key in row}) for key in sorted({key for row in rows if isinstance(row, dict) for key in row})}
                if rows and isinstance(rows[0], dict):
                    record["sample"] = {k: rows[0][k] for k in ("code", "nom", "code_bss", "bss_id", "nom_commune", "date_mesure", "heure_mesure", "profondeur_nappe", "niveau_nappe_eau", "qualification", "date_fin_mesure") if k in rows[0]}
        else:
            if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
                raise ValueError("DTD/entity declarations refused")
            root = ET.fromstring(raw)
            record["xml_root"] = root.tag
            record["xml_tags"] = sorted({node.tag for node in root.iter()})[:100]
            if any("ExceptionReport" in node.tag or "ExceptionText" in node.tag for node in root.iter()):
                raise ValueError("WPS exception response")
        (OUT / (name + (".json" if kind == "json" else ".xml"))).write_bytes(raw)
        record["status"] = "parsed"
    except urllib.error.HTTPError as exc:
        record.update(status="http_error", http_status=exc.code, retry_after=exc.headers.get("Retry-After"))
    except Exception as exc:
        record.update(status="error", error=type(exc).__name__, detail=str(exc)[:250])
        data = None
    record["elapsed_seconds"] = round(time.monotonic() - start, 3)
    REPORT.append(record)
    print(json.dumps(record, ensure_ascii=True), flush=True)
    time.sleep(1)
    return data

def distance(row):
    try:
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        a = math.sin(math.radians(lat-LAT)/2)**2 + math.cos(math.radians(LAT))*math.cos(math.radians(lat))*math.sin(math.radians(lon-LON)/2)**2
        return 6371*2*math.asin(math.sqrt(min(1,a)))
    except (KeyError, ValueError, TypeError):
        return math.inf

def main():
    OUT.mkdir(exist_ok=True)
    probe("geo", "https://geo.api.gouv.fr/communes", {"lat":LAT,"lon":LON,"fields":"nom,code","format":"json"})
    # Candidate parameters: successful transport is not proof of correct filtering.
    stations = probe("stations", BASE+"/stations", {"latitude":LAT,"longitude":LON,"distance":20,"size":100,"format":"json"})
    rows = stations.get("data", []) if isinstance(stations, dict) else []
    if isinstance(rows, list):
        candidates = sorted((r for r in rows if isinstance(r,dict) and distance(r)<=20 and r.get("code_bss")), key=distance)[:3]
        for i, row in enumerate(candidates):
            probe(f"chroniques_tr_{i+1}", BASE+"/chroniques_tr", {"code_bss":row["code_bss"],"size":1,"sort":"desc","format":"json"})
    # WPS discovery only until the exact Execute endpoint and inputs are verified.
    probe("bdlisa_capabilities", "https://bdlisa.eaufrance.fr/", {"service":"WPS","request":"GetCapabilities","version":"1.0.0"}, "xml")
    (OUT/"report.json").write_text(json.dumps(REPORT,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Probe results are evidence, not a certification of API contracts.")

if __name__ == "__main__":
    main()
