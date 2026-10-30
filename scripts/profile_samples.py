"""data/samples/ 의 대표 데이터셋을 읽어 품질 지표와 데이터셋 간 키 일치율을 마크다운으로 출력한다.

zip 은 풀지 않고 내부 CSV 를 직접 읽는다(다운로드 파일은 신뢰하지 않는 입력).
사용법: .venv/bin/python -I scripts/profile_samples.py > /dev/stdout
"""
import io
import zipfile
from pathlib import Path

import pandas as pd

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "samples"
YUSEONG_CODE = "30200"  # 행정동·법정동 코드 앞 5자리(시도 30 + 시군구 200), 표본 파일에서 확인
# ponytail: 유성구 경계의 대략적 사각형. 정확한 판정은 SGIS 경계로 point-in-polygon 해야 한다.
BBOX = {"lat": (36.28, 36.50), "lon": (127.24, 127.43)}
DATE_COLS = ["기준일자", "기준년월", "측정일시", "기준년도", "기준연도", "연도"]
SPATIAL = ["시군구명", "시군구이름", "행정동코드", "행정동명", "행정동이름", "법정동코드", "법정동명", "법정동이름",
           "주소", "도로명주소", "지번주소", "위도", "경도", "X좌표", "Y좌표"]
MAX_UNZIPPED = 500_000_000  # zip bomb 방지


def read_csv(raw):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(io.BytesIO(raw), dtype=str, encoding=enc), enc
        except UnicodeDecodeError:
            continue
    raise ValueError("인코딩 판별 실패")


def load(path):
    if path.suffix != ".zip":
        df, enc = read_csv(path.read_bytes())
        return df, enc, 1
    z = zipfile.ZipFile(path)
    members = [i for i in z.infolist() if i.filename.lower().endswith(".csv")]
    if sum(i.file_size for i in members) > MAX_UNZIPPED:
        raise ValueError("압축 해제 크기 초과")
    frames, encs = [], set()
    for i in members:
        df, enc = read_csv(z.read(i))
        frames.append(df)
        encs.add(enc)
    return pd.concat(frames, ignore_index=True), "/".join(sorted(encs)), len(members)


def kind(s):
    s = s.dropna()
    if s.empty:
        return "empty"
    return "numeric" if pd.to_numeric(s, errors="coerce").notna().mean() > 0.99 else "text"


def period(df):
    out = []
    if {"기준연도", "기준월"} <= set(df) or {"기준년도", "기준월"} <= set(df):
        y = "기준연도" if "기준연도" in df else "기준년도"
        ym = (df[y].str.strip() + "-" + df["기준월"].str.strip().str.zfill(2)).dropna()
        out.append(f"{y}+기준월: {ym.min()} ~ {ym.max()} ({ym.nunique()}개 시점)")
    for c in DATE_COLS:
        if c in df and not (c in ("기준연도", "기준년도") and "기준월" in df):
            v = df[c].dropna()
            out.append(f"{c}: {v.min()} ~ {v.max()} ({v.nunique()}개 값)")
    return "; ".join(out) or "날짜 컬럼 없음"


def outside(df):
    notes = []
    for c in ("시군구명", "시군구이름"):
        if c in df:
            other = df[c].dropna()[df[c].dropna() != "유성구"]
            notes.append(f"{c}≠유성구 {len(other)}행")
    for c in ("행정동코드", "법정동코드"):
        if c in df:
            v = df[c].dropna()
            notes.append(f"{c} 앞자리≠{YUSEONG_CODE} {(~v.str.startswith(YUSEONG_CODE)).sum()}행")
    for c in ("주소", "도로명주소"):
        if c in df:
            v = df[c].dropna()
            notes.append(f"{c}에 '유성' 없음 {(~v.str.contains('유성')).sum()}행")
    if {"위도", "경도"} <= set(df):
        lat, lon = pd.to_numeric(df["위도"], errors="coerce"), pd.to_numeric(df["경도"], errors="coerce")
        both = lat.notna() & lon.notna()
        out = both & ~(lat.between(*BBOX["lat"]) & lon.between(*BBOX["lon"]))
        notes.append(f"좌표 있음 {both.sum()}행 중 대략적 경계 밖 {out.sum()}행")
    return "; ".join(notes) or "판정 근거 컬럼 없음"


def profile(pid, path):
    df, enc, n_files = load(path)
    miss = df.isna().mean()
    lines = [f"### {pid} — {path.name}", "",
             f"- 파일: CSV {n_files}개, 인코딩 {enc}",
             f"- 행 × 열: {len(df):,} × {df.shape[1]}",
             f"- 완전 중복 행: {df.duplicated().sum():,}행 ({df.duplicated().mean():.2%})",
             f"- 기간: {period(df)}",
             f"- 공간 컬럼: {', '.join(c for c in SPATIAL if c in df) or '없음'}",
             f"- 유성구 외 혼입 점검: {outside(df)}",
             f"- 전체 결측률: {df.isna().to_numpy().mean():.2%}", "",
             "| 컬럼 | 추정 타입 | 결측률 | 고유값 수 |", "|---|---|---|---|"]
    for c in df.columns:
        lines.append(f"| {c} | {kind(df[c])} | {miss[c]:.1%} | {df[c].nunique():,} |")
    print("\n".join(lines) + "\n")
    return df


def keyset(df, col):
    return set(df[col].dropna().str.strip()) if col in df else set()


if __name__ == "__main__":
    frames = {}
    for d in sorted(SAMPLES.iterdir()):
        for f in sorted(d.iterdir()):
            frames[d.name] = profile(d.name, f)

    print("## 데이터셋 간 키 일치율\n")
    print("| 기준(A) | 대상(B) | 키 | B의 고유값 수 | A에 존재하는 비율 |")
    print("|---|---|---|---|---|")
    base = frames.get("15108901")
    for pid, df in frames.items():
        if base is None or pid == "15108901":
            continue
        for key in ("행정동코드", "법정동코드", "행정동명", "법정동명"):
            a_col = {"행정동명": "행정동이름", "법정동명": "법정동이름"}.get(key, key)
            b_col = key if key in df else {"행정동명": "행정동이름", "법정동명": "법정동이름"}.get(key, key)
            a, b = keyset(base, a_col), keyset(df, b_col)
            if b:
                print(f"| 15108901 | {pid} | {key} | {len(b)} | {len(b & a) / len(b):.1%} |")
