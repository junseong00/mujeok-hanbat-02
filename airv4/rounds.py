"""Immutable inspection rounds. Only committed v3 inputs or the live ledger supply measurements."""

import datetime as dt
import json
import os
import re
import tempfile
from contextlib import closing
from pathlib import Path

from . import BASE, KST, ROOT, SAMPLES, VAR, digest, encode, parse
from . import ledger
from .collect import validated


def location(uid):
    if not re.fullmatch(r"(?:history|live|replay)-[a-zA-Z0-9_-]+", uid):
        raise ValueError("회차 ID 형식 오류")
    return VAR / uid.split("-")[0] / "rounds" / (uid + ".json")


def load(uid):
    survey = json.loads(location(uid).read_bytes())
    revision = survey.pop("revision")
    if survey["uid"] != uid or digest(encode(survey)) != revision:
        raise ValueError(f"회차 무결성 오류 {uid}")
    return dict(survey, revision=revision)


def list_rounds(source="history"):
    if source not in {"history", "live", "replay"}:
        raise ValueError("알 수 없는 자료 구분")
    names = [p.stem for p in (VAR / source / "rounds").glob("*.json")]
    if source != "live":
        return sorted(names)

    def closed(uid):
        _, period, anchor = uid.split("-", 2)
        last = dt.date.fromisoformat(anchor) + dt.timedelta(days=6 if period == "week" else 0)
        return last, uid

    # 월요일에 주간 회차가 생겨도 앞서 마감한 일별 회차의 순서가 바뀌지 않는다.
    return sorted(names, key=closed)


def immutable(path, data):
    """동일 내용은 재사용한다. 다른 내용은 동시 생성 중에도 교체할 수 없다."""
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        try:
            os.link(f.name, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise ValueError(f"기존 기록과 다릅니다. 새 ID가 필요합니다. {path.name}")


def observations(survey):
    """Yield (KST timestamp, complete Daejeon rows), checking original bytes against the manifest."""
    def read(source, db=None):
        for item in survey["inputs"]:
            if source == "live":
                row = db.execute("SELECT body FROM raw WHERE scheduled_at=?", (item["scheduled_at"],)).fetchone()
                raw = row[0] if row else b""
            else:
                path = (ROOT / item["ref"]).resolve()
                if path.parent != SAMPLES or path.suffix != ".json":
                    raise ValueError("원본 경로 오류")
                raw = path.read_bytes()
            if digest(raw) != item["sha256"]:
                raise ValueError(f"원본 검증 실패 {item['ref']}")
            yield parse(item["stamp"]), validated(raw)

    if survey["source"] == "live":
        with closing(ledger.connect(VAR / "live")) as db:
            yield from read("live", db)
    else:
        yield from read(survey["source"])


def build(uid, period, start, stop, inputs, *, previous=None, number=None, slots=None, partial=False):
    from .diagnose import analyze, changes, RULE

    if start >= stop:
        raise ValueError("시작·종료 시각 확인 필요")
    source = uid.split("-")[0]
    if previous and (previous["source"] != source or previous["period"] != period
                     or parse(previous["window"]["end_exclusive"]) > start):
        raise ValueError("같은 자료·주기의 앞선 회차만 비교할 수 있습니다")
    survey = dict(schema=1, uid=uid, round=number, period=period, source=source,
                  previous_uid=previous and previous["uid"], previous_revision=previous and previous["revision"],
                  base_commit=BASE, rule_version=RULE, partial=partial,
                  window=dict(start=start.isoformat(), end_exclusive=stop.isoformat()),
                  inputs=inputs, collection=ledger.stats(slots) if slots is not None else None)
    if slots is not None:
        survey["slots"] = slots
    survey.update(analyze(observations(survey)))
    survey["changes"] = changes(previous, survey)
    survey["revision"] = digest(encode(survey))
    immutable(location(uid), encode(survey))
    return survey


def archive(start, stop, *, legacy=None, previous=None):
    refs = []
    for path in sorted(SAMPLES.glob("*.json")):
        stamp = dt.datetime.strptime(path.stem, "%Y%m%d_%H%M").replace(tzinfo=KST)
        if start <= stamp < stop:
            refs.append(dict(ref=str(path.relative_to(ROOT)), sha256=digest(path.read_bytes()),
                             stamp=stamp.isoformat(), scheduled_at=None, responded_at=None))
    if not refs:
        raise ValueError("선택한 기간에 보관 단면이 없습니다")
    if legacy:
        manifest = [(Path(r["ref"]).name, r["sha256"]) for r in refs]
        if digest(encode(manifest)) != legacy["manifest_sha256"]:
            raise ValueError("v3 고정 단면 목록 또는 원문 변경")
        return build(f"history-{legacy['round']}", "legacy", start, stop, refs,
                     previous=previous, number=legacy["round"])
    uid = f"replay-{start:%Y%m%dT%H%M%S}-{stop:%Y%m%dT%H%M%S}"
    return build(uid, "custom", start, stop, refs, previous=previous)


def history():
    previous = None
    for legacy in json.loads(Path(__file__).with_name("history.json").read_bytes()):
        previous = archive(parse(legacy["start"]), parse(legacy["end_exclusive"]),
                           legacy=legacy, previous=previous)
        yield previous


def automatic(at):
    """KST 자정과 월요일에 닫힌 기간만 발행한다. 재시작 시 빠진 기간을 순서대로 이어 만든다."""
    if not (VAR / "live/collection.sqlite3").is_file():
        return
    with closing(ledger.connect(VAR / "live")) as db:
        span = ledger.bounds(db)
        if not span:
            return
        start, stop = span
        timeline = ledger.timeline(db, at)
    midnight = start.replace(hour=0, minute=0, second=0, microsecond=0)
    for period, days in (("day", 1), ("week", 7)):
        anchor = midnight if days == 1 else midnight - dt.timedelta(days=start.weekday())
        prior_uid = None
        while anchor < stop:
            boundary = anchor + dt.timedelta(days=days)
            left, right = max(anchor, start), min(boundary, stop)
            if right > at:
                break
            uid = f"live-{period}-{anchor.date()}"
            since, until = left.isoformat(), right.isoformat()
            slots = [r for r in timeline if since <= r["scheduled_at"] < until]
            if any(s["status"] in ("pending", "unrecorded") for s in slots):
                break  # 수집기가 재시작·누락 처리를 끝내기 전에 미확정 자료를 발행하지 않는다.
            if slots:
                if not location(uid).exists():
                    inputs = [dict(ref="var/live/collection.sqlite3#raw/" + r["scheduled_at"],
                                   sha256=r["sha256"], stamp=r["responded_at"],
                                   responded_at=r["responded_at"], scheduled_at=r["scheduled_at"])
                              for r in slots if r["status"] == "saved"]
                    yield build(uid, period, left, right, inputs, slots=slots,
                                previous=load(prior_uid) if prior_uid else None,
                                partial=left != anchor or right != boundary)
                prior_uid = uid
            anchor = boundary
