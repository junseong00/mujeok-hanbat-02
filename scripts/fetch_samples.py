"""대표 데이터셋의 원본 파일을 공공데이터포털 공식 다운로드 절차로 받아 data/samples/<id>/ 에 저장한다.

절차(포털 페이지의 script_fileDetail.js / script_cmmFunction.js 와 동일):
  1) POST /tcs/dss/selectFileDataDownload.do  -> atchFileId, fileDetailSn
  2) POST /cmm/cmm/check-limit.json            -> needCaptcha 이면 중단(우회 금지, RESTRICTED 기록)
  3) GET  /cmm/cmm/fileDownload.do
무결성 정보(SHA-256, 바이트 수, 행 수)는 verification.csv 에 추가하고 datasets.csv 의 access_status 를 갱신한다.
사용법: .venv/bin/python -I scripts/fetch_samples.py [공공데이터포털 ID ...]
"""
import csv
import datetime as dt
import hashlib
import io
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "data_catalog"
SAMPLES = ROOT / "data" / "samples"
BASE = "https://www.data.go.kr"
DEFAULT_IDS = ["15108901", "15154811", "15108946", "15098232", "15097270"]  # 2026-10-30 사용자 승인

session = requests.Session()
session.headers["User-Agent"] = "yuseong-data-catalog/0.1"
last = 0.0


def call(method, path, **kw):
    global last
    time.sleep(max(0.0, 3.1 - (time.monotonic() - last)))
    try:
        r = session.request(method, BASE + path, timeout=60, **kw)
    finally:
        last = time.monotonic()
    r.raise_for_status()
    return r


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")


def count_rows(raw):
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        return enc, sum(1 for _ in csv.reader(io.StringIO(text))) - 1  # 헤더 제외
    return "UNKNOWN", None


def record(pid, status, http, evidence, note=""):
    with (CATALOG / "verification.csv").open("a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([f"datagokr:{pid}", now(), "FILE_DOWNLOAD", status, http, "PROJECT", evidence, note])
    path = CATALOG / "datasets.csv"
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        cols, rows = reader.fieldnames, list(reader)
    for row in rows:
        if row["dataset_id"] == f"datagokr:{pid}":
            row["access_status"] = status
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(rows)


def fetch(pid):
    page = call("GET", f"/data/{pid}/fileData.do").text
    m = re.search(r"fn_fileDataDown\('(\d+)',\s*'(uddi:[0-9a-f-]+)',\s*'([^']*)',\s*'(\d+)'", page)
    if not m or m.group(1) != pid:
        record(pid, "FAILED", 200, f"{BASE}/data/{pid}/fileData.do; 다운로드 버튼 정보 없음")
        return True
    info = call("POST", "/tcs/dss/selectFileDataDownload.do", data={
        "publicDataPk": pid, "publicDataDetailPk": m.group(2), "atchFileId": m.group(3),
        "fileDetailSn": m.group(4), "publicDataTyCode": "PR0051"}).json()
    if not info.get("status"):
        record(pid, "FAILED", 200, f"selectFileDataDownload status=false; error={info.get('error')}")
        return True
    atch, sn = info["atchFileId"], info["fileDetailSn"]
    name = info["dataSetFileDetailInfo"].get("dataNm") or pid
    if call("POST", "/cmm/cmm/check-limit.json", data={"atchFileId": atch, "fileDetailSn": sn}).json().get("needCaptcha"):
        record(pid, "RESTRICTED", 200, f"check-limit needCaptcha=true; atchFileId={atch}", "CAPTCHA 요구로 중단(우회 금지)")
        return False  # 이후 요청도 같은 제한에 걸리므로 전체 중단
    url = f"/cmm/cmm/fileDownload.do?atchFileId={atch}&fileDetailSn={sn}&dataNm={quote(name)}"
    r = call("GET", url)
    cd = r.headers.get("Content-Disposition", "")
    fname = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", cd)
    # requests 는 헤더를 latin-1 로 해석하므로 원래의 UTF-8 바이트로 되돌린다
    fname = requests.utils.unquote(fname.group(1).encode("latin-1").decode("utf-8")) if fname else f"{pid}.bin"
    out = SAMPLES / pid
    out.mkdir(parents=True, exist_ok=True)
    (out / Path(fname).name).write_bytes(r.content)
    enc, rows = count_rows(r.content) if fname.lower().endswith(".csv") else ("UNKNOWN", None)
    evidence = (f"{BASE}{url}; file={Path(fname).name}; sha256={hashlib.sha256(r.content).hexdigest()}; "
                f"bytes={len(r.content)}; rows={rows if rows is not None else 'UNKNOWN'}; encoding={enc}")
    record(pid, "SAMPLE_OK", r.status_code, evidence)
    print(pid, "SAMPLE_OK", Path(fname).name, len(r.content), "bytes", rows, "rows", enc, flush=True)
    return True


if __name__ == "__main__":
    for pid in sys.argv[1:] or DEFAULT_IDS:
        try:
            if not fetch(pid):
                print(pid, "RESTRICTED: CAPTCHA 요구로 전체 중단", flush=True)
                break
        except (requests.RequestException, ValueError, KeyError) as e:
            record(pid, "FAILED", "", f"{BASE}/data/{pid}/fileData.do; {type(e).__name__}")
            print(pid, "FAILED", type(e).__name__, flush=True)
