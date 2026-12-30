"""운영 원문 쓰기는 수집기만 수행한다. 재생·현장 확인은 별도 경로에 저장한다."""

import argparse
import json
import os
from collections import Counter
from contextlib import closing

from . import VAR, ledger, now, parse, rounds
from .track import confirm, track


def summary(s):
    keys = ("uid", "revision", "previous_uid", "source", "rule_version", "start", "end", "snaps", "valid",
            "stalled", "gaps", "unknown", "registered", "effective", "suspect", "undetermined")
    return dict({k: s[k] for k in keys}, changes=dict(Counter(c["change"] for c in s["changes"])))


def output(data):
    print(json.dumps(data, ensure_ascii=False, allow_nan=False))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(prog="python3 -m airv4")
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("history", help="v3 고정 자료로 기준 회차 생성·검증")
    commands.add_parser("auto", help="마감된 실제 일별·주별 회차 생성")
    commands.add_parser("status", help="실제 수집 예정표 기준 누적·일별 집계")
    replay = commands.add_parser("replay", help="보관 단면으로 별도 시험 회차 생성")
    replay.add_argument("start", type=parse)
    replay.add_argument("end_exclusive", type=parse)
    replay.add_argument("--previous")
    show = commands.add_parser("show", help="저장된 판정 조회 및 원문 검증")
    show.add_argument("uid")
    show.add_argument("--full", action="store_true")
    show.add_argument("--verify", action="store_true")
    listing = commands.add_parser("list", help="구분별 회차 목록")
    trace = commands.add_parser("track", help="기기별 변화·갱신 재개·현장 확인")
    for cmd in (listing, trace):
        cmd.add_argument("source", choices=("history", "live", "replay"))
    trace.add_argument("id")
    trace.add_argument("--period", choices=("day", "week", "legacy", "custom"))
    field = commands.add_parser("confirm", help="현장 확인 근거를 별도 기록")
    field.add_argument("uid")
    field.add_argument("id")
    field.add_argument("checked_at", type=parse)
    field.add_argument("evidence", help="현장 점검 기록 번호")
    args = parser.parse_args()
    if args.cmd in ("history", "auto"):
        for survey in rounds.history() if args.cmd == "history" else rounds.automatic(now()):
            output(summary(survey))
    elif args.cmd == "status":
        if not (VAR / "live/collection.sqlite3").is_file():
            output(dict(available=False, total=ledger.stats([]), daily={}, latest=None))
            return
        with closing(ledger.connect(VAR / "live")) as db:
            output(ledger.report(db, now()))
    elif args.cmd == "replay":
        prev = rounds.load(args.previous) if args.previous else None
        output(summary(rounds.archive(args.start, args.end_exclusive, previous=prev)))
    elif args.cmd == "list":
        output(rounds.list_rounds(args.source))
    elif args.cmd == "show":
        survey = rounds.load(args.uid)
        if args.verify:
            stamps = [stamp.isoformat() for stamp, _ in rounds.observations(survey)]
            if len(stamps) != survey["snaps"] or stamps != survey["times"]:
                raise ValueError("단면 수·시각 검증 실패")
            if survey["previous_uid"]:
                previous = rounds.load(survey["previous_uid"])
                if previous["revision"] != survey["previous_revision"]:
                    raise ValueError("직전 회차 참조 검증 실패")
        output(survey if args.full else summary(survey))
    elif args.cmd == "track":
        output(list(track(args.source, args.id, args.period)))
    elif args.cmd == "confirm":
        output(confirm(args.uid, args.id, args.checked_at, args.evidence))


if __name__ == "__main__":
    main()
