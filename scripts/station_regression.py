"""Bounded public API probes; not a production client."""
import datetime as dt
import json
import math
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request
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
    record = {"probe": name, "url": url, "checked_at": dt.datetime.now(dt.UTC).isoformat()}
    data = None
    try:
        if not url.startswith("https://"):
            raise ValueError("only https probes are allowed")
        req = urllib.request.Request(url, headers={"User-Agent": "HydroFrance-API-qualification/0.0.1", "Accept": "application/json" if kind == "json" else "application/xml,text/xml"})  # noqa: S310 - https checked above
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
            if isinstance(data, dict):
                record["count"] = data.get("count")
                record["has_next"] = bool(data.get("next"))
            if isinstance(rows, list):
                record["fields"] = {key: sorted({type(row[key]).__name__ for row in rows if isinstance(row, dict) and key in row}) for key in sorted({key for row in rows if isinstance(row, dict) for key in row})}
                if rows and isinstance(rows[0], dict):
                    record["sample"] = {k: rows[0][k] for k in ("code", "nom", "code_bss", "bss_id", "nom_commune", "date_mesure", "heure_mesure", "profondeur_nappe", "niveau_nappe_eau", "qualification", "date_fin_mesure", "code_reseau", "nom_reseau", "code_commune", "code_parametre", "libelle_parametre", "resultat_numerique", "resultat_alphanumerique", "date_prelevement", "symbole_unite", "conclusion_conformites_prelevement") if k in rows[0]}
        else:
            # Decode first: a UTF-16 body would hide declarations from a byte search.
            text = raw.decode("utf-8-sig")
            if "\x00" in text or "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
                raise ValueError("DTD/entity declarations refused")
            root = ET.fromstring(text)  # noqa: S314 - bounded, UTF-8, DTD/entities refused above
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
        geometry = row.get("geometry") or {}
        coords = geometry.get("coordinates") if geometry.get("type") == "Point" else None
        lon, lat = map(float, coords[:2] if coords else (row["x"], row["y"]))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return math.inf
        a = math.sin(math.radians(lat-LAT)/2)**2 + math.cos(math.radians(LAT))*math.cos(math.radians(lat))*math.sin(math.radians(lon-LON)/2)**2
        return 6371*2*math.asin(math.sqrt(min(1,a)))
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return math.inf

def main():
    OUT.mkdir(exist_ok=True)
    # Public station identifiers from the reported discovery problem, no home coordinates.
    for index, station in enumerate(("BSS001HNCN", "BSS004LBWJ", "BSS004CYSJ", "BSS004LBWE", "BSS001FHAU", "BSS003FVEA", "BSS004LBWK", "BSS001FFGK", "BSS001HNXA", "BSS001HMUN", "BSS001HMUM", "BSS001HMAP")):
        result = probe(f"station_{index}", BASE+"/stations", {"bss_id":station,"size":5})
        matches = [r for r in result.get("data",[]) if r.get("bss_id")==station] if isinstance(result,dict) else []
        probe(f"by_id_{index}", BASE+"/chroniques_tr", {"bss_id":station,"size":3,"sort":"desc"})
        if matches and matches[0].get("code_bss"):
            probe(f"by_code_{index}", BASE+"/chroniques_tr", {"code_bss":matches[0]["code_bss"],"size":3,"sort":"desc"})
    (OUT/"report.json").write_text(json.dumps(REPORT,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Probe results are evidence, not a certification of API contracts.")

if __name__ == "__main__":
    main()
