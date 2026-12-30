"""세션 1 저장 회차에서 근거 JSON을 출력한다. 수집기와 저장 회차는 변경하지 않는다."""

import argparse
import sys

from airv4 import encode
from airv4.rounds import load

from . import analyze


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("uids", nargs="*", default=["history-1", "history-2"], help="비교 순서대로 회차 UID")
    cli.add_argument("--boundary", help="2026-07-01 원본 행정경계 GeoJSON")
    args = cli.parse_args()
    try:
        result = analyze([load(uid) for uid in args.uids], boundary=args.boundary, verify_inputs=True)
    except (ValueError, FileNotFoundError) as error:
        cli.error(str(error))
    sys.stdout.buffer.write(encode(result) + b"\n")


if __name__ == "__main__":
    main()
