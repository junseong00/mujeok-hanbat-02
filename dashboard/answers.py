"""Qwen selects a supported query. Only versioned inspection data can populate an answer."""

import re
from http.client import HTTPException

import writer

TOPICS = {
    "점검 요약": r"요약|정리|현황|브리핑|정기|결과",
    "우선 점검": r"우선|먼저|순위|시급|추가 검토|점검해",
    "시설 안내": r"시설|학교|복지|관측소|국가측정소|농도|대체|측정소",
    "공통 후보": r"동시|여러|집단|한꺼번|같이|공통|미갱신|멈|원인|장애",
    "판정 보류": r"보류|고착|표본",
    "상태 변화": r"변화|신규|새로|지속|해제|재개|복구|갱신|저보고|무보고|간헐|이상|비교|실효|등록",
    "수집 상태": r"수집|공백|누락|허브",
    "자료 부족": r"예측|내일|정확도|만족|절감|날씨|고장 확정|실시간|다음 달|미래",
}


def choose(question, use_ai, fallback):
    if use_ai and writer.available():
        try:
            token = writer.complete(
                [
                    {
                        "role": "system",
                        "content": "유성구 측정망 점검 질문을 분류하세요. "
                        "우선순위는 우선 점검, 동시 미갱신은 공통 후보, 시설이나 국가측정소는 시설 안내, "
                        "지원하지 않는 내용은 자료 부족입니다. 다음 목록에서 한 항목만 그대로 출력하세요. "
                        + " / ".join(TOPICS),
                    },
                    {"role": "user", "content": question},
                ]
            ).strip(' ."‘’“”\n')
            if token in TOPICS and (
                token == fallback
                or fallback == "자료 부족"
                or re.search(TOPICS[token], question)
                and token != "자료 부족"
            ):
                return token, writer.model_name() + " 질문 분류 · 기록 대조"
        except (OSError, HTTPException, ImportError, RuntimeError, ValueError, LookupError, TypeError):
            pass
    return fallback, "기록 검색" + (" · 모델 분류 미적용" if use_ai else "")


def answer(d, s, data):
    question = d["question"]
    if not isinstance(question, str) or not question.strip() or len(question) > 240:
        raise ValueError()
    q = question.strip()
    ref = re.search(r"(\d+)\s*차", q)
    if ref:
        target = next((v for v in data["surveys"] if v["round"] == int(ref[1])), None)
        if not target or len(set(re.findall(r"(\d+)\s*차", q))) > 1:
            return {
                "method": "기록 검색",
                "rows": [],
                "reason": "한 회차를 선택하고 ‘이전 대비’로 비교하세요.",
            }
        s = target
        q = q.replace(ref[0], "")
    previous = next((v for v in data["surveys"] if v["uid"] == s["previous"]), None)
    rows = []
    result = {
        "method": "기록 검색",
        "rows": rows,
        "uid": s["uid"],
        "period": f"{s['start']} ~ {s['end']}",
        "rule": s["rule"],
        "reason": "자료 부족 · 해당 회차에서 질문의 근거를 찾을 수 없습니다.",
    }

    def add(title, text, page="devices", *, survey=s, **params):
        rows.append(
            {"title": title, "text": text, "page": page, "params": dict(round=survey["uid"], **params)}
        )

    def device(v, context=""):
        flags = " · ".join("간헐 보고" if f == "간헐" else f for f in v["flags"]) or v["state"]
        add(
            v["dong"] + " · " + v["id"],
            f"{context}{flags} · 보고율 {v['rateLabel']} · 마지막 측정 {v['last']}. "
            + (v["hold"] or "")
            + (" 현장 확인 " + v["field"] if v["field"] else " 현장 복구 기록 없음."),
            search=v["id"],
            open=v["id"],
        )

    def area(r):
        note = "우선 점검" if r["priority"] else "추가 검토" if r["extra"] else "일반"
        if r["priority"] is None:
            note = "우선순위 보류"
        stats = f"실효 {r['eff']} / 등록 {r['reg']}대"
        if r["new"] is not None:
            stats += f" · 신규 이상 의심 {r['new']}대"
        add(f"{r['dong']} · {note}", stats + (". " + r["extra"] if r["extra"] else ""), dong=r["dong"])

    def facility(f):
        if f["km"] is None:
            return
        link = s["observed"][f["id"]]
        obs = "이 기간 국가측정소 관측 자료 없음."
        if link:
            time, val = s["hourly"][link["name"]][-1]
            obs = f"관측 가능 {link['name']} · {time} PM2.5 {val} µg/m³. 시설 자체 농도는 미확인."
        add(
            f["name"],
            f"좌표 기준 {f['dong']} · {f['allocation']}. 최근접 {f['station']} · {f['km']:.2f} km. {obs}",
            "facilities",
            dong=f["dong"],
            facilityId=f["id"],
        )

    def group(g):
        add(
            g["title"],
            g["detail"] + " 확인할 항목은 " + ", ".join(g["checks"]) + "입니다.",
            ids=",".join(g["ids"]),
        )

    if re.search(TOPICS["자료 부족"], q) or re.search(r"\d+월\s*\d+일|\d{4}-\d{2}-\d{2}", q):
        return result
    if re.search("고장|정비 이력|수리 여부|원인.*확정", q):
        result["reason"] = "자료 부족 · 실제 고장과 원인은 운영·정비 기록 및 현장 확인이 필요합니다."
        return result
    districts = [r for r in s["districts"] if r["dong"] in q]
    named = [f for f in data["facilities"] if f["name"] in q]
    code = re.search(
        r"(?<![A-Z0-9])(?:A2[A-Z0-9]{14}|[0-9A-F]{4})(?![A-Z0-9])", q.upper().replace("PM10", "")
    )
    if code:
        for v in s["devices"]:
            if v["id"].endswith(code[0]) and (not districts or v["dong"] in q):
                device(v)
        return result
    if named:
        for f in named:
            facility(f)
        return result
    if not named and re.search(r"[가-힣]+(?:초등학교|요양원|복지관)", q) and not districts:
        return result
    if not districts and re.search(r"[가-힣0-9]{2,}동(?:은|에서|을|의|에|\s|$)", q):
        return result
    transition = "무보고" in q and re.search(r"전환|바뀐|바뀌|변경|변화|차이", q)
    if not previous and (transition or re.search(r"이전|지난|전회|비교|신규|새로|해제|재관측", q)):
        result["reason"] = "자료 부족 · 이 회차에 연결된 이전 점검이 없습니다."
        return result

    # These terms identify specific sets from the analysis. Keep each evidence link scoped
    # to the displayed IDs even if the model would classify the question more generally.
    scoped = [v for v in s["devices"] if not districts or v["dong"] in q]

    def subset(title, explanation, selected):
        if selected:
            add(f"{title} {len(selected)}대", explanation, ids=",".join(v["id"] for v in selected))
        else:
            add(f"{title} 0대", explanation, "dashboard")

    if "무보고" in q and not re.search(r"원인|공통|동시|복구|해제|지속|신규 등록|보류", q):
        current = [v for v in scoped if "무보고" in v["flags"]]
        new = [v for v in current if v["change"] == "신규"]
        switched = [v for v in current if v["became_no_report"] is True]
        if transition or re.search(r"신규|새로", q):
            if transition:
                subset(
                    "무보고 전환", "직전 회차에 보고가 있었고 이번 회차에 무보고로 바뀐 기기입니다.", switched
                )
            subset("신규 무보고", "직전 회차 실효에서 이번 회차 무보고로 바뀐 기기입니다.", new)
            if transition:
                prior = {v["id"]: v for v in previous["devices"]}
                for v in switched:
                    if v["change"] == "지속":
                        old = " · ".join(prior[v["id"]]["flags"])
                        device(v, f"전회 {old} → 현재 ")
            subset("현재 무보고", "이전부터 무보고였던 기기도 포함합니다.", current)
            return result

    if "이상" in q and re.search(r"유형|중복", q) and not re.search(r"신규|지속|해제", q):
        flagged = [v for v in scoped if v["flags"]]
        total = sum(len(v["flags"]) for v in flagged)
        subset("이상 의심", f"기기 ID로 한 번씩 셉니다. 중복 포함 유형 합계는 {total}건입니다.", flagged)
        for v in flagged:
            if len(v["flags"]) > 1:
                device(v)
        return result

    if "재관측" in q:
        subset(
            "갱신 재관측",
            "직전 회차 이후 더 늦은 측정시각을 확인했습니다.",
            [v for v in scoped if v["resumed"]],
        )
        subset(
            "이상 의심 해제",
            "직전 이상 의심에서 실효로 바뀐 기기입니다.",
            [v for v in scoped if v["change"] == "해제"],
        )
        subset("현장 복구 확인", "현장 증빙이 등록된 기기만 셉니다.", [v for v in scoped if v["field"]])
        return result

    topic = next(
        (title for title, pattern in TOPICS.items() if re.search(pattern, q)),
        "상태 변화" if districts else "자료 부족",
    )
    topic, result["method"] = choose(q, d.get("ai") is True, topic)
    if topic == "자료 부족":
        return result
    if topic == "수집 상태":
        add(
            "선택 기간의 수집",
            f"{s['snaps']}개 단면 · 유효 {s['valid']}구간 · 허브 정지 {s['stalled']}구간 · "
            f"수집 공백 {s['gaps']}구간 · 구분 불가 {s['unknown']}구간. 개별 기기 무보고와 구분합니다.",
            "dashboard",
        )
    elif topic == "시설 안내":
        places = [
            f
            for f in data["facilities"]
            if (not districts or f["dong"] in q)
            and ("학교" not in q or f["type"] == "초등학교")
            and ("복지" not in q or f["type"] == "복지시설")
            and ("불일치" not in q or f["match"] == "불일치")
        ]
        for f in places[:6]:
            facility(f)
        if len(places) > 6:
            add(
                "시설 목록",
                f"조건에 맞는 시설 {len(places)}곳 중 앞의 6곳을 표시했습니다.",
                "facilities",
                dong=districts[0]["dong"] if len(districts) == 1 else "전체 행정동",
                category="초등학교" if "학교" in q else "복지시설" if "복지" in q else "전체 유형",
                audit="불일치" if "불일치" in q else "전체 배정",
            )
    elif topic == "공통 후보":
        for g in s["groups"]:
            if not districts or any(v["dong"] in g["dongs"] for v in districts):
                group(g)
    elif topic == "판정 보류":
        held = [v for v in s["devices"] if v["hold"] and (not districts or v["dong"] in q)]
        if held:
            add(
                "판정 보류 사유",
                f"보류 항목이 있는 기기 {len(held)}대. 0 고착은 PM10 양수 고유 관측 "
                f"{s['minSamples']}회 미만이면 보류합니다.",
                ids=",".join(v["id"] for v in held),
            )
            for v in held:
                if "0 고착" in v["legacy_flags"] and "0 고착" not in v["flags"]:
                    device(v)
    elif topic == "상태 변화":
        for r in districts:
            area(r)
        selected = scoped
        for flag in ("무보고", "간헐", "저보고", "이상값"):
            if flag in q:
                selected = [v for v in selected if flag in v["flags"]]
        for status in ("신규 등록", "신규", "지속", "해제"):
            if status in q:
                selected = [v for v in selected if v["change"] == status]
                break
        if "재개" in q:
            selected = [v for v in selected if v["resumed"]]
        if "복구" in q:
            selected = [v for v in selected if v["field"]]
            if not selected:
                rows.clear()
                result["reason"] = "자료 부족 · 현장 복구 확인 기록이 없습니다."
                return result
        if "실효" in q:
            selected = [v for v in selected if v["state"] == "실효"]
        if "이상" in q:
            selected = [v for v in selected if v["flags"]]
        if selected:
            add(
                "기기 근거",
                f"선택 조건에 해당하는 측정기 {len(selected)}대 · 실제 원인 미확인.",
                ids=",".join(v["id"] for v in selected),
            )
    else:
        if topic == "점검 요약":
            stats = s["summary"]["after"]
            add(
                "정기 점검 요약",
                f"등록 {len(s['devices'])}대 중 실효 {stats['effective']}대, "
                f"이상 의심 {stats['suspect']}대, 판정 보류 {stats['undetermined']}대입니다. "
                f"유형은 중복 포함 {stats['total_flags']}건입니다.",
            )
        if previous:
            add(
                "이전 점검",
                f"{previous['uid']} · 실효 {previous['summary']['after']['effective']}대."
                " 같은 기기 ID로 비교했습니다.",
                "dashboard",
                survey=previous,
            )
        for r in districts or s["districts"]:
            if districts or r["priority"] or r["extra"]:
                area(r)
        if topic == "점검 요약":
            for g in s["groups"]:
                group(g)
            changed = [f for f in data["facilities"] if f["match"] == "불일치"]
            if changed:
                add(
                    "시설 배정 확인",
                    f"좌표 기준과 기존 배정이 다른 시설 {len(changed)}곳. 현재 운영 여부 미확인.",
                    "facilities",
                    dong="전체 행정동",
                    audit="불일치",
                )
    return result
