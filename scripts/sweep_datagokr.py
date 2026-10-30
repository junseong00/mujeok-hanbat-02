#!/usr/bin/env python3
"""Rebuild Yuseong list records; preserve other records and append verification attempts."""
import csv
import datetime as dt
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit
import requests
from validate_catalog import DATASET_COLS, PORTAL_COLS, VERIFICATION_COLS, CATEGORY

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'data_catalog'
UA = {'User-Agent': 'yuseong-data-catalog/0.1'}
last = 0.0

def get(url, **kwargs):
    global last
    time.sleep(max(0, 3.1 - (time.monotonic() - last)))
    try:
        return requests.get(url, headers=UA, timeout=35, **kwargs)
    except requests.RequestException:
        raise requests.RequestException('request failed') from None
    finally:
        last = time.monotonic()

def read(name):
    path = OUT / name
    if not path.exists(): return []
    with path.open(encoding='utf-8', newline='') as f: return list(csv.DictReader(f))

def write(name, cols, rows):
    path = OUT / name
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
    tmp.replace(path)

def now(): return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec='seconds')
def env():
    values = {}
    for line in (ROOT / '.env').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.split('=', 1); values[k.strip()] = v.strip().strip('"\'')
    return values

def main():
    OUT.mkdir(exist_ok=True)
    key = env().get('DATA_API')
    if not key: raise SystemExit('DATA_API missing')
    rows = read('datasets.csv'); logs = read('verification.csv')
    atlas = get('https://govapiatlas.com/ko/org/3670000/')
    if atlas.status_code != 200: raise SystemExit('Atlas HTTP ' + str(atlas.status_code))
    ids = set(re.findall(r'https://www\.data\.go\.kr/data/(\d+)/openapi\.do', atlas.text))
    if not ids: raise SystemExit('No Atlas item links found')
    print('Atlas IDs:', len(ids), sorted(ids), flush=True)
    page = 1; items = []
    while True:
        r = get('https://api.odcloud.kr/api/15077093/v1/dataset', params={'page':page,'perPage':200,'cond[org_cd::EQ]':'3670000','serviceKey':key})
        if r.status_code != 200: raise SystemExit('List API HTTP ' + str(r.status_code))
        j = r.json(); items.extend(j['data']); count = j['matchCount']
        if len(items) >= count: break
        if not j['data']: raise SystemExit('List API returned an empty page before matchCount')
        page += 1
    print('matchCount:', count, 'received:',len(items),flush=True)
    bad = sorted({str(x.get('new_category_nm')) for x in items} - CATEGORY)
    if bad: raise SystemExit('Unexpected categories: ' + repr(bad))
    if any(x['list_type'] not in ('DATA','OPEN API') for x in items): raise SystemExit('Unexpected list_type')
    open_ids = {x['id'] for x in items if x['list_type']=='OPEN API'}
    print('Atlas unmatched:', sorted(ids-open_ids), 'open APIs absent from Atlas:', sorted(open_ids-ids),flush=True)
    existing = {x['dataset_id']:x for x in rows}
    today = dt.date.today(); cutoff = today.replace(year=today.year-2).isoformat()
    for n, item in enumerate(items, 1):
        did = 'datagokr:' + item['id']; api = item['list_type']=='OPEN API'
        url = 'https://www.data.go.kr/catalog/' + item['id'] + ('/openapi.json' if api else '/fileData.json')
        status='FAILED'; code=''; doc={}; note=''
        try:
            response=get(url); code=str(response.status_code)
            if response.status_code == 200:
                doc=response.json()
                if str(doc.get('identifier')) == item['id'] and doc.get('name') == item['title']: status='DOCS_VERIFIED'
                else: note='identifier or name mismatch'
        except (requests.RequestException, ValueError): note='request or JSON error'
        desc=doc.get('description') or 'UNKNOWN'
        lic=doc.get('license'); lic=lic.get('name') if isinstance(lic,dict) else lic
        formats = ['API'] if api else []
        for f in re.split(r'[+,;/ ]+', str(item.get('ext') or '').upper()):
            if f in {'CSV','XLSX','XLS','JSON','XML','PDF','HWP','ZIP','SHP','HTML'} and f not in formats: formats.append(f)
        if not formats: formats=['UNKNOWN']
        props=[x.get('name','') for x in doc.get('variableMeasured',[]) if isinstance(x,dict)]
        spatial=[]
        for name, pattern in [('주소',r'주소'),('좌표',r'위도|경도|좌표'),('행정동',r'행정동'),('법정동',r'법정동'),('시군구',r'시군구|시군구명'),('시도',r'시도명')]:
            if any(re.search(pattern,p) for p in props): spatial.append(name)
        previous=existing.get(did,{})
        for unit in previous.get('spatial_unit', '').split(';'):
            if unit and unit != 'UNKNOWN' and unit not in spatial: spatial.append(unit)
        updated=item.get('updated_at') or 'UNKNOWN'
        row={c:'UNKNOWN' for c in DATASET_COLS}
        row.update(dataset_id=did,title=item['title'],category=item['new_category_nm'],provider=item['org_nm'],provider_class='YUSEONG_PROVIDED',portal='datagokr',source_url=item['page_url'],description=str(desc)[:300],format=';'.join(formats),reference_date='UNKNOWN',last_updated=updated,spatial_unit=';'.join(spatial) or 'UNKNOWN',auth_required='DATA_API' if api else 'UNKNOWN',license=lic or 'UNKNOWN',yuseong_filter='전체',access_status=status,stale=('Y' if updated < cutoff else 'N') if updated != 'UNKNOWN' else 'UNKNOWN',same_as=previous.get('same_as',''),found_via='LIST_API'+(';GOVAPIATLAS' if item['id'] in ids else ''),slot=previous.get('slot','1'),notes=previous.get('notes',''),key_columns=';'.join(props) or 'UNKNOWN')
        # 실측한 값(대표 데이터셋의 기준일·심화 항목)은 재실행해도 지우지 않는다
        for c in ('reference_date','key_columns','row_count','time_range','quality_notes'):
            if previous.get(c,'UNKNOWN') != 'UNKNOWN': row[c]=previous[c]
        basis=row['reference_date'] if row['reference_date'] != 'UNKNOWN' else updated  # 기준일 우선(spec 2절 6번)
        row['stale']=('Y' if basis < cutoff else 'N') if basis != 'UNKNOWN' else 'UNKNOWN'
        existing[did]=row
        logs.append(dict(dataset_id=did,attempted_at=now(),method='DOCS',result_status=status,http_status=code,user_agent='PROJECT',evidence=url,note=note))
        write('datasets.csv',DATASET_COLS,list(existing.values())); write('verification.csv',VERIFICATION_COLS,logs)
        print(n, did, status, code, flush=True)
    print('DONE',flush=True)

if __name__ == '__main__': main()
