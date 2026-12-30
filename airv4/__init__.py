"""유성에어 v4. 원래 측정 자료와 운영·재생 자료의 경계를 유지한다."""

import datetime as dt
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VAR = ROOT / "var"
SAMPLES = ROOT / "data/samples/djhub/snapshots"
KST = dt.timezone(dt.timedelta(hours=9))
STEP = dt.timedelta(minutes=5)
BASE = "3e1967fc37367640d976f9e2c1a5d60b54ce5da7"


def now():
    return dt.datetime.now(KST).replace(microsecond=0)


def parse(value):
    t = dt.datetime.fromisoformat(value)
    return t.astimezone(KST) if t.tzinfo else t.replace(tzinfo=KST)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
