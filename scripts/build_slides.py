"""2차 발표 자료 초안(.pptx)을 만든다. 참고 PPT(ref/ref_ppt.pptx, 커밋하지 않음)의 유형별 대표 장을 복제해 내용만 바꾼다.

복제한 장의 도형·선·제목 크기·여백은 그대로 두고, 상단 띠의 로고 이미지만 지운다(띠는 발표자가 직접 넣는다).
붙임3 기준: 겉표지 제외 15~20쪽, 발표 10분 안팎. 본문은 짧게 두고 쪽마다 발표 대본을 슬라이드 노트에 넣는다.
먼저 시연 영상을 만든다(scripts/record_demo.py). 수치는 docs/proposal_draft.md 제출본과 같다.
사용법: .venv/bin/python -I scripts/build_slides.py  → build/slides/발표자료_초안.pptx
"""
import copy
import subprocess
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "ref" / "ref_ppt.pptx"
OUT = ROOT / "build" / "slides"
FIG, MEDIA = ROOT / "docs" / "figures", OUT / "media"
REG, TBL = "Pretendard Regular", "S-Core Dream 5 Medium"
BLACK, GRAY = RGBColor(0, 0, 0), RGBColor(0x78, 0x78, 0x78)
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
# 참고 PPT에서 복제할 대표 장(0부터 센 번호)
COVER, BULLET_PHOTO, FIG_TEXT, TABLE, CONCL, THANKS, APPX = 0, 1, 3, 9, 11, 12, 13


# ---------- 그림: 그림 속 "그림 N." 제목을 뺀 슬라이드용 사본 ----------
def slide_figs():
    d = OUT / "fig"
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    for n, name in enumerate(["fig1_funnel", "fig2_gwanpyeong", "fig3_dong", "fig4_dashboard_overview",
                              "fig5_dashboard_list", "fig6_notice_draft", "fig7_change"], 1):
        im = Image.open(FIG / f"{name}.png").convert("RGB")
        if n >= 4:
            top = 134  # add_title 로 붙인 제목 띠 높이(2880px 폭 기준)
        else:  # matplotlib 제목: 위에서 첫 글자 줄이 끝나는 행까지 자른다
            bg, px = im.getpixel((3, 3)), im.load()
            ink = [any(sum(abs(a - b) for a, b in zip(px[x, y], bg)) > 60 for x in range(0, im.width, 2)) for y in range(im.height)]
            start = ink.index(True)
            top = ink.index(False, start) + 10
        im.crop((0, top, im.width, im.height)).save(d / f"fig{n}.png")
        out[n] = d / f"fig{n}.png"
    return out


# ---------- 복제와 내용 바꾸기 ----------
def clone(prs, ref, i):
    """참고 PPT의 i번째 장을 복제한다. 그림·영상 관계(rId)는 새 장에 다시 잇고, 상단 띠의 로고 이미지는 지운다."""
    src = ref[i]
    dst = prs.slides.add_slide(src.slide_layout)
    for el in list(dst.shapes._spTree)[2:]:
        dst.shapes._spTree.remove(el)
    rid = {}
    for k, rel in src.part.rels.items():
        if rel.reltype.endswith(("/slideLayout", "/notesSlide")):
            continue
        rid[k] = (dst.part.rels.get_or_add_ext_rel(rel.reltype, rel.target_ref) if rel.is_external
                  else dst.part.relate_to(rel.target_part, rel.reltype))
    for el in list(src.shapes._spTree)[2:]:
        e = copy.deepcopy(el)
        for node in e.iter():
            for a, v in node.attrib.items():
                if a.startswith("{%s}" % R_NS) and v in rid:
                    node.set(a, rid[v])
        dst.shapes._spTree.append(e)
    for sh in list(dst.shapes):
        if sh.shape_type == 13 and Emu(sh.top).inches < 0.1 and Emu(sh.height).inches < 1:
            drop(sh)
    return dst


def drop(sh):
    sh._element.getparent().remove(sh._element)


def find(slide, name, y=None):
    for sh in slide.shapes:
        if sh.name == name and (y is None or abs(Emu(sh.top).inches - y) < 0.15):
            return sh
    raise KeyError(f"{name} (y={y})")


def title(slide, s, sub=None):
    """제목(y≈1.64)과 부제(y≈3.04)를 바꾼다. sub=None 이면 부제 칸을 지운다."""
    set_text(find_any(slide, 1.64), s)
    t = find_any(slide, 3.04, need=False)
    if t is not None:
        set_text(t, sub) if sub else drop(t)


def find_any(slide, y, need=True):
    for sh in slide.shapes:
        if sh.has_text_frame and abs(Emu(sh.top).inches - y) < 0.1:
            return sh
    if need:
        raise KeyError(y)


def set_text(sh, s):
    """첫 문단·첫 런의 서식을 그대로 두고 글자만 바꾼다. 줄바꿈(\\n)은 같은 서식의 문단으로 나눈다."""
    txb = sh.text_frame._txBody
    ps = txb.findall(qn("a:p"))
    tpl = ps[0]
    for p in ps:
        txb.remove(p)
    for line in s.split("\n"):
        p = copy.deepcopy(tpl)
        runs = p.findall(qn("a:r"))
        for r in runs[1:]:
            p.remove(r)
        runs[0].find(qn("a:t")).text = line
        txb.append(p)


def body(sh, lines, size=None):
    """글머리 칸을 다시 채운다. lines: 문자열(머리 문단) 또는 (문자열, 1)(하위 항목, '- ' 붙음).
    참고 PPT 문단을 본뜬다: 머리 문단(marL 없음), 하위 항목(marL 있음)."""
    txb = sh.text_frame._txBody
    ps = txb.findall(qn("a:p"))
    head = next(p for p in ps if p.find(qn("a:pPr")) is None or p.find(qn("a:pPr")).get("marL") is None)
    item = next((p for p in ps if p.find(qn("a:pPr")) is not None and p.find(qn("a:pPr")).get("marL")), None)
    for p in ps:
        txb.remove(p)
    for n, ln in enumerate(lines):
        s, lvl = (ln, 0) if isinstance(ln, str) else ln
        p = copy.deepcopy(item if lvl and item is not None else head)
        runs = p.findall(qn("a:r"))
        for r in runs[1:]:
            p.remove(r)
        runs[0].find(qn("a:t")).text = (("- " if lvl and item is not None else "") + s)
        ppr = p.find(qn("a:pPr"))
        if ppr is None:
            ppr = p.makeelement(qn("a:pPr"), {})
            p.insert(0, ppr)
        if lvl and item is None:
            ppr.set("marL", "411480")
        sb = ppr.find(qn("a:spcBef"))
        if sb is None:
            sb = ppr.makeelement(qn("a:spcBef"), {})
            sb.append(sb.makeelement(qn("a:spcPts"), {"val": "0"}))
            ppr.insert(0, sb)
        sb[0].set("val", "0" if n == 0 else ("800" if lvl else "2000"))
        if size:
            for rpr in p.iter(qn("a:rPr"), qn("a:endParaRPr")):
                rpr.set("sz", str(int((size - (4 if lvl else 0)) * 100)))
        txb.append(p)


def box(sh):
    return [Emu(v).inches for v in (sh.left, sh.top, sh.width, sh.height)]


def place(sh, x, y, w, h):
    sh.left, sh.top, sh.width, sh.height = Inches(x), Inches(y), Inches(w), Inches(h)


def font(run, face=REG, size=24, color=BLACK):
    run.font.size = Pt(size)
    run.font.color.rgb = color
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        e = rpr.find(qn(tag))
        if e is None:
            e = rpr.makeelement(qn(tag), {})
            rpr.append(e)
        e.set("typeface", face)


def pic(slide, path, x, y, w, h):
    iw, ih = Image.open(path).size
    k = min(w / iw, h / ih)
    return slide.shapes.add_picture(str(path), Inches(x + (w - iw * k) / 2), Inches(y + (h - ih * k) / 2), Inches(iw * k), Inches(ih * k))


def table(slide, x, y, w, rows, widths=None, size=22, row_h=0.62):
    """참고 PPT 표 모양: S-Core Dream, 머리 줄 회색 글자, 회색 위아래 선만."""
    for sh in list(slide.shapes):
        if sh.has_table:
            drop(sh)
    tbl = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(row_h * len(rows))).table
    tbl.first_row = tbl.horz_banding = False
    for j, cw in enumerate(widths or [w / len(rows[0])] * len(rows[0])):
        tbl.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, v in enumerate(row):
            c = tbl.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.08)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = c.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(v)
            font(r, TBL, size, GRAY if i == 0 else BLACK)
            tcpr = c._tc.get_or_add_tcPr()
            for tag, on in (("a:lnL", False), ("a:lnR", False), ("a:lnT", True), ("a:lnB", True)):
                ln = tcpr.makeelement(qn(tag), {"w": "19050" if on else "0"})
                f = ln.makeelement(qn("a:solidFill" if on else "a:noFill"), {})
                if on:
                    f.append(f.makeelement(qn("a:srgbClr"), {"val": "787878"}))
                ln.append(f)
                tcpr.append(ln)
            fill = tcpr.makeelement(qn("a:solidFill"), {})
            fill.append(fill.makeelement(qn("a:srgbClr"), {"val": "FFFFFF"}))
            tcpr.append(fill)
    return tbl


def movie(slide, mp4, x, y, w, h):
    k = min(w / 1536, h / 864)
    return slide.shapes.add_movie(str(mp4), Inches(x + (w - 1536 * k) / 2), Inches(y + (h - 864 * k) / 2),
                                  Inches(1536 * k), Inches(864 * k), poster_frame_image=str(mp4.with_suffix(".png")),
                                  mime_type="video/mp4")


def notes(slide, s):
    ns = slide.notes_slide
    if ns.notes_placeholder is None:  # 참고 PPT의 노트 마스터에는 본문 칸이 없어서 직접 넣는다
        ns.shapes._spTree.append(etree.fromstring(
            '<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:nvSpPr><p:cNvPr id="90" name="Notes"/>'
            '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="685800" y="4400550"/><a:ext cx="5486400" cy="3600450"/></a:xfrm></p:spPr>'
            '<p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>'))
    ns.notes_text_frame.text = s


def concat(a, b, out):
    lst = OUT / "concat.txt"
    lst.write_text(f"file '{a}'\nfile '{b}'\n", encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.3", "-i", str(out), "-frames:v", "1", str(out.with_suffix(".png"))], check=True)
    return out


# ---------- 유형별 장 ----------
def table_slide(prs, ref, t, sub, rows, widths, size=22, row_h=0.7, y=4.1, note=None, note_y=None):
    s = clone(prs, ref, TABLE)
    title(s, t, sub)
    w = sum(widths)
    table(s, (20 - w) / 2, y, w, rows, widths, size, row_h)
    nb = find(s, "TextBox 11")
    if note:
        body(nb, note if isinstance(note, list) else [note], size=24)
        place(nb, 1.25, note_y or (y + row_h * len(rows) + 0.35), 17.5, 1.6)
    else:
        drop(nb)
    return s


def fig_slide(prs, ref, t, sub, media, side=None, video=False, wide=False):
    """그림(또는 영상) + 오른쪽 설명. wide=True 면 설명 없이 가로로 크게 넣는다."""
    s = clone(prs, ref, FIG_TEXT)
    title(s, t, sub)
    old = find(s, "Picture 10")
    drop(old)
    tb = find(s, "TextBox 11")
    if wide or not side:
        drop(tb)
        x, y, w, h = 1.0, 3.95, 18.0, 6.25
    else:
        x, y, w, h = (0.6, 3.95, 12.6, 6.25) if video else (0.8, 3.95, 11.4, 6.25)
        body(tb, side)
        place(tb, x + w + 0.5, 4.1, 19.4 - (x + w + 0.5), 6.0)
    (movie if video else pic)(s, media, x, y, w, h)
    return s


def overview_fig():
    """scripts/fig_overview.tex(TikZ)를 xelatex 으로 컴파일해 투명 배경 PNG 로 만든다."""
    d = OUT / "fig"
    d.mkdir(parents=True, exist_ok=True)
    subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", str(d),
                    str(ROOT / "scripts" / "fig_overview.tex")], check=True, capture_output=True)
    subprocess.run(["pdftocairo", "-png", "-r", "300", "-transp", "-singlefile", str(d / "fig_overview.pdf"),
                    str(d / "overview")], check=True)
    return d / "overview.png"


def overview(prs, ref, fig):
    """분석 과정 개요: 네 단계 흐름도(TikZ 그림)."""
    s = clone(prs, ref, TABLE)
    title(s, "분석 과정 개요", "측정기마다 판정한 결과를 동·시설 단위로 묶어 자치구의 조치로 연결")
    for sh in list(s.shapes):
        if sh.has_table or sh.name == "TextBox 11":
            drop(sh)
    pic(s, fig, 0.6, 3.95, 18.8, 6.3)
    notes(s, "분석은 네 단계로 진행했습니다. 현 시점 정보를 제공하는 데이터허브 API를 5분 간격으로 수집해 기록을 쌓고, 측정시각과 측정값만으로 측정기마다 실효인지 판정했습니다. "
             "그 결과를 행정동과 학교·복지시설 위치, 국가측정소와 결합해 동별로 이상을 진단했고, 마지막으로 유성구가 실행할 수 있는 조치와 점검 도구로 연결했습니다.")
    return s


def finish(prs, n_ref, out):
    """복제가 끝난 뒤 참고 PPT의 원래 장을 지우고, 도형 id를 장마다 다시 매겨 저장한다."""
    for sid in list(prs.slides._sldIdLst)[:n_ref]:
        prs.part.drop_rel(sid.rId)
        prs.slides._sldIdLst.remove(sid)
    for sl in prs.slides:  # 복제·붙여 넣은 도형의 id가 겹치지 않게 한다
        for n, e in enumerate(sl.shapes._spTree.iter(qn("p:cNvPr")), 2):
            e.set("id", str(n))
    prs.save(out)


# ---------- 슬라이드 ----------
def build():
    for n in (1, 2, 3):
        assert (MEDIA / f"scene{n}.mp4").exists(), "시연 영상이 없습니다. scripts/record_demo.py 를 먼저 실행하세요."
    F = slide_figs()
    OV = overview_fig()
    v12 = concat(MEDIA / "scene1.mp4", MEDIA / "scene2.mp4", MEDIA / "scene12.mp4")

    prs = Presentation(str(REF))
    ref = list(prs.slides)
    n_ref = len(ref)

    # 표지
    s = clone(prs, ref, COVER)
    set_text(find(s, "TextBox 4"), "설치된 측정기는 지금도 재고 있는가\n유성구 스마트시티 미세먼지 측정기망의 실효 진단과 자치구 조치 제안")
    t4 = find(s, "TextBox 4").text_frame.paragraphs[1]
    t4.space_before = Pt(14)  # 부제 줄: 첫 줄과 띄우고, 제목용 좁은 자간(-4pt)을 풀어 준다
    for r in t4.runs:
        r.font.size = Pt(36)
        r._r.get_or_add_rPr().set("spc", "-100")
    set_text(find(s, "TextBox 5"), "길기훈, 노도원")
    set_text(find(s, "TextBox 7"), "국립한밭대학교")
    set_text(find(s, "TextBox 8"), "발표자: 길기훈")
    notes(s, "안녕하십니까. '설치된 측정기는 지금도 재고 있는가'를 주제로 발표할 길기훈입니다.")

    # 1. 조원 소개 및 역할
    s = table_slide(prs, ref, "조원 소개 및 역할", None,
                    [["이름", "소속", "역할"],
                     ["길기훈 (팀장, 발표)", "국립한밭대학교 소프트웨어전문대학원 컴퓨터공학과", "주제 기획, 데이터 수집·분석, 판정 규칙 설계, 점검 화면 구현, 제안서 작성"],
                     ["노도원", "국립한밭대학교 컴퓨터공학과", "제안서 교차 검증(수치·표현 검토), 발표 자료 제작"]],
                    [3.6, 6.4, 7.6], size=20, row_h=1.0, y=4.0)
    notes(s, "저희 팀은 두 명입니다. 저는 주제 기획부터 수집, 분석, 점검 화면 구현과 제안서 작성을 맡았고, 노도원 학생은 제안서의 수치와 표현을 교차 검증하고 발표 자료를 함께 만들었습니다.")

    # 2. 주제 선정 이유 (글머리 + 오른쪽 사진 칸)
    s = clone(prs, ref, BULLET_PHOTO)
    title(s, "주제 선정 이유")
    drop(find(s, "그림 8"))  # 참고 PPT의 사진. 사진 자리 표시는 남긴다
    set_text(find(s, "사진 자리 안내"), "사진 삽입\n방범 CCTV 기둥의 측정기 등")
    body(find(s, "TextBox 10", 3.35), [
        "배경",
        ("대전시 스마트시티 챌린지 사업으로 방범 CCTV 기둥 등에 미세먼지 측정기 설치", 1),
        ("2022년 11월 목록 기준 유성구 166대, 국가측정소는 5곳", 1),
        ("유성구의 동 단위 공공 미세먼지 측정망으로는 사실상 유일", 1),
        "문제",
        ("지금도 제대로 재고 있는지 수치로 점검한 공개 자료가 없음", 1),
        ("2024년 보도의 \"비교적 원활하게 운영\" 한 줄이 전부", 1),
        "왜 중요한가",
        ("보고가 멈추거나 0만 보내는 측정기는 동네 정보를 주지 못함", 1),
        ("주민 안내에 쓰이면 '0µg/m³'가 안심 정보로 오인될 수 있음", 1)])
    notes(s, "대전시는 스마트시티 챌린지 사업으로 미세먼지 측정기를 설치했고, 2022년 목록에는 유성구에 166대가 있습니다. "
             "국가측정소가 5곳뿐인 유성구에서는 사실상 유일한 동 단위 측정망입니다. 그런데 이 측정기들이 지금도 제대로 재고 있는지 점검한 공개 자료는 찾을 수 없었습니다.")

    # 3. 분석 목표
    s = table_slide(prs, ref, "분석 목표", "명목상 설치 대수 가운데 실제로 정보를 전달하는 측정기는 몇 대인가",
                    [["목표", "내용"],
                     ["① 측정기별 실효 판정", "공개 API를 5분 간격으로 수집해 측정기마다 정보를 보내고 있는지 판정"],
                     ["② 동별 공백과 취약시설", "행정동별 등록 대비 실효 대수, 실효 1대 이하인 동의 학교·복지시설"],
                     ["③ 유성구의 조치와 도구", "관리 권한이 없는 자치구가 실행할 수 있는 조치, 반복 점검 화면"]],
                    [5.0, 12.5], row_h=1.0, y=4.3)
    notes(s, "그래서 세 가지를 목표로 했습니다. 첫째, 측정기마다 실제로 정보를 보내고 있는지 판정하고, 둘째, 동별로 어디에 공백이 있는지 취약시설과 함께 보며, "
             "셋째, 관리 권한이 없는 유성구가 실행할 수 있는 조치와 도구로 잇는 것입니다.")
    overview(prs, ref, OV)

    # 4. 분석 방법 - 자료 수집
    s = table_slide(prs, ref, "분석 방법 - 자료 수집", "현 시점 정보를 제공하는 API → 5분 간격으로 수집해 직접 쌓음",
                    [["데이터", "제공", "용도"],
                     ["대전 스마트시티 데이터허브 미세먼지 API", "대전광역시", "측정기별 측정값·상태값 (5분 간격 수집)"],
                     ["노인 및 장애인 복지시설 현황", "유성구", "취약시설 위치"],
                     ["초중등학교위치", "한국교육시설안전원", "초등학교 위치"],
                     ["에어코리아 대기오염정보·측정소정보", "한국환경공단", "국가측정소 시간별 PM2.5, 좌표"],
                     ["미세먼지 측정소 (2022-11-30)", "대전광역시", "2022년 설치 목록 (유성구 166대)"],
                     ["소상공인 신규 이탈 사업체 데이터", "유성구", "학교의 행정동 추정"]],
                    [7.6, 3.6, 6.8], size=20, row_h=0.66, y=3.95,
                    note="수집 기간 2026-10-31 05:05 ~ 11-01 04:55 · 대전 전체 364대 · 수집 287회")
    notes(s, "데이터허브 API는 현 시점 정보만 제공하고 과거 자료를 주지 않습니다. 그래서 전체 364대의 정보를 5분 간격으로 수집해 저장했고, 24시간 동안 287회 기록을 모았습니다. "
             "여기에 유성구 복지시설 현황, 학교 위치, 에어코리아 국가측정소 자료를 결합했습니다.")

    # 5. 분석 방법 - 판정 규칙
    s = table_slide(prs, ref, "분석 방법 - 판정 규칙", "측정시각이 바뀌는지와 측정값만으로 판정",
                    [["판정", "기준"],
                     ["무보고", "수집 기간 동안 측정시각이 한 번도 바뀌지 않음"],
                     ["저보고", "보고율 0% 초과 50% 미만"],
                     ["간헐", "보고율 50% 이상이면서 30분 이상 연속 무갱신"],
                     ["0 고착", "PM10 > 0인 측정값의 95% 이상에서 PM2.5 = 0"],
                     ["이상값", "측정시각이 미래이거나 측정값 500µg/m³ 초과"]],
                    [3.5, 12.5], row_h=0.72, y=3.95,
                    note=["하나 이상 해당하면 '이상 의심', 하나도 해당하지 않으면 '실효'",
                          "허브 전체가 멈춘 간격(5회)은 측정기 탓이 아니므로 보고율 계산에서 제외"])
    notes(s, "판정은 다섯 가지입니다. 보고가 아예 없는 무보고, 드문 저보고, 30분 넘게 끊긴 적이 있는 간헐, PM10은 오는데 PM2.5만 0인 0 고착, 그리고 이상값입니다. "
             "하나라도 해당하면 이상 의심, 아니면 실효로 봅니다. 원인은 모르기 때문에 고장이 아니라 이상 의심이라고 부릅니다.")

    # 6. 결과 1: 퍼널
    s = fig_slide(prs, ref, "등록 대비 실효 측정기", "API 등록 122대 중 실효 70대 (등록의 57%)", F[1], wide=True)
    notes(s, "결과입니다. API에 등록된 유성구 측정기 122대 가운데 수집 기간에 한 번이라도 보고한 것은 89대, 이상 의심이 아닌 실효 측정기는 70대였습니다. "
             "33대는 한 번도 보고하지 않았고, 보고한 89대 중 19대도 이상 의심이었습니다.")

    # 7. 결과 2: 0 고착 군집과 상태값
    s = table_slide(prs, ref, "0 고착의 공간 군집", "0 고착 17대 모두 구즉동·관평동에 있고, 상태값으로는 드러나지 않음",
                    [["판정", "유성구 대수", "같은 동 쌍", "p값 (순열 10,000회)"],
                     ["0 고착", "17", "64", "< 0.001"],
                     ["무보고", "33", "68", "0.11"]], [4.0, 4.0, 4.0, 5.0], size=24, row_h=0.8, y=4.2,
                    note=["구즉동 9대 중 9대, 관평동 9대 중 8대가 0 고착",
                          "상태값이 0인데 이상 의심인 측정기 16대 중 15대가 0 고착 (무보고 기기는 거의 모두 상태값 1)"])
    notes(s, "0 고착 17대는 모두 구즉동과 관평동에 있습니다. 판정을 무작위로 섞은 경우와 비교하면 p값이 0.001보다 작아 우연으로 보기 어렵습니다. "
             "또 무보고 기기는 거의 모두 상태값이 1이었지만, 0 고착 기기는 대부분 상태값이 0이어서 상태값만으로는 찾을 수 없습니다.")

    # 8. 결과 3: 국가측정소 대조
    s = fig_slide(prs, ref, "국가측정소와의 대조", "0 고착의 0은 깨끗한 공기가 아니라 빠진 정보", F[2], side=[
        "관평동 국가측정소", ("같은 시간 PM2.5 4~49µg/m³", 1),
        "관평동 0 고착 측정기 7대", ("PM10 17~50µg/m³ 보고", 1), ("PM2.5는 모두 0", 1),
        "PM2.5 최댓값도 수집 기간 내내 0"])
    notes(s, "혹시 정말 공기가 깨끗했던 것일까요. 같은 시간 관평동 국가측정소의 PM2.5는 4에서 49였습니다. 같은 시간에 0 고착 측정기는 PM10은 17에서 50을 보내면서 PM2.5만 0이었습니다. "
             "이 0은 측정값이 아니라 정보가 빠진 것입니다.")

    # 9. 결과 4: 동별 실효
    s = fig_slide(prs, ref, "행정동별 명목 대 실효", "구즉동 0/9, 관평동 1/9: 측정기는 있지만 PM2.5 정보는 사실상 없음", F[3], side=[
        "구즉동", ("PM2.5 실효 0대", 1), ("PM10은 9대 모두 보고", 1),
        "관평동", ("실효 1대", 1),
        "원신흥동", ("13대 중 10대 무보고", 1), ("10대 모두 10-12에 멈춤", 1)])
    notes(s, "동별로 보면 구즉동은 9대 중 실효가 0대, 관평동은 9대 중 1대입니다. 두 동 모두 0 고착 때문입니다. 설치 대수만 보면 측정기가 있는 동이지만 PM2.5 정보는 사실상 없습니다.")

    # 10. 결과 5: 대체 정보원
    s = table_slide(prs, ref, "대체 정보원까지의 거리", "구즉동 시설 7곳은 가장 가까운 국가측정소에서 1.2~3.7km",
                    [["시설", "유형", "가장 가까운 측정소", "거리"],
                     ["명성실버대학", "복지시설", "관평동", "1.21km"], ["대전두리초등학교", "초등학교", "관평동", "1.30km"],
                     ["대전송강초등학교", "초등학교", "관평동", "1.47km"], ["노인사랑재가센터", "복지시설", "관평동", "1.68km"],
                     ["송강사회복지관", "복지시설", "관평동", "1.69km"], ["구즉초등학교", "초등학교", "문평동 (대덕구)", "2.07km"],
                     ["대전둔곡초등학교", "초등학교", "문평동 (대덕구)", "3.65km"]], [5.0, 3.0, 5.0, 3.0], size=20, row_h=0.6, y=3.95,
                    note="관평동은 시설 10곳 중 9곳이 관평동 국가측정소에서 1.5km 안")
    notes(s, "측정기가 없으면 가장 가까운 국가측정소 값을 대신 안내할 수 있습니다. 관평동은 시설 대부분이 국가측정소에서 1.5km 안이지만, "
             "구즉동은 7곳이 1.2에서 3.7km 떨어져 있고, 구즉초와 둔곡초는 대덕구 측정소가 가장 가깝습니다. 그래서 구즉동이 복구 1순위입니다.")

    # 11. 결과 6: 사흘 뒤 재확인
    s = fig_slide(prs, ref, "사흘 뒤 재확인", "11-03 17:21 ~ 11-04 17:17 (수집 282회)을 첫 수집과 비교", F[7], side=[
        "이상 의심 52대", ("모두 그대로 (해제 0대)", 1),
        "새로 생긴 이상 의심 12대", ("무보고 7대, 간헐 5대", 1),
        "실효 측정기", ("70대 → 58대", 1), ("상대동도 실효 1대 이하", 1)])
    notes(s, "사흘 뒤 같은 길이의 24시간을 다시 확인했습니다. 처음의 이상 의심 52대는 하나도 해제되지 않았고, 오히려 12대가 새로 생겨 실효 측정기는 58대로 줄었습니다. "
             "한 번의 진단으로 끝낼 문제가 아니라는 뜻입니다.")

    # 12. 정책 제안
    s = table_slide(prs, ref, "정책 제안", "측정기 관리는 대전시 소관 → 유성구가 할 수 있는 네 가지 조치",
                    [["조치", "유성구 주관", "시기", "산출물", "성과지표"],
                     ["(1) 원인 확인·복구 요청", "환경 담당 부서", "단기(1개월)", "점검 통보문, 동별 진단표", "구즉·관평 회복 대수"],
                     ["(2) 대체 정보원 지정", "환경·복지 담당 부서", "단기(1개월)", "지정표, 시설 안내문", "지정 완료 시설 / 17곳"],
                     ["(3) 월간 원격 점검", "정보화 담당 부서", "중기(6개월)", "점검 화면, 월간 점검표", "신규 발견 → 통보 기간"],
                     ["(4) 기둥 점검 항목 추가", "방범 CCTV 담당 부서", "조건 충족 후", "점검 체크리스트", "현장 확인 무보고 기기 수"]],
                    [4.4, 3.8, 2.6, 4.0, 3.6], size=19, row_h=0.95, y=4.1)
    notes(s, "측정기 관리는 대전시 소관이므로 유성구가 할 수 있는 조치를 제안합니다. 첫째, 진단 결과로 대전시에 원인 확인과 복구를 요청하고, 둘째, 복구 전까지 취약시설에 국가측정소 값을 안내합니다. "
             "셋째, 점검 화면으로 매월 점검하고, 넷째, 조건이 갖춰지면 방범 CCTV 기둥 정기점검에 측정기 확인을 더합니다.")

    # 13. 프로토타입 ①: 점검 화면
    s = fig_slide(prs, ref, "측정기망 점검 화면", "정책 (3)의 월간 점검을 위한 시제품 (실제 수집 자료)", v12, video=True, side=[
        "동 막대 클릭", ("목록이 그 동으로 걸러짐", 1),
        "측정기 줄 클릭", ("보고 이력 띠가 펼쳐짐", 1),
        "지난 점검 대비", ("새로 생긴 이상 의심만 보기", 1)])
    notes(s, "정책 3번의 점검 화면은 실제로 구현했습니다. (영상) 조치가 필요한 구즉동을 누르면 목록이 그 동의 측정기로 걸러지고, 줄을 누르면 언제 보고가 끊겼는지 보고 이력이 펼쳐집니다. "
             "지난 점검과 비교하면 새로 생긴 이상 의심만 골라 볼 수 있어, 매달 그것만 대전시에 알리면 됩니다.")

    # 14. 프로토타입 ②: 점검 통보문 초안
    s = fig_slide(prs, ref, "점검 통보문 초안 (시안)", "담당자가 요청 사항을 적으면 AI가 판정 결과를 근거로 초안을 씀",
                  MEDIA / "scene3.mp4", video=True, side=[
                      "측정기 ID·수치", ("판정 결과에서 코드가 채움", 1), "AI", ("요청 사항의 방향에 맞춰 문장만 씀", 1),
                      "판정과 어긋난 표현", ("'고장' → '이상 의심'으로 바꾸고 알림", 1)])
    notes(s, "대전시에 보낼 점검 통보문은 담당자가 키워드나 거친 초안으로 요청 사항을 적으면 AI가 초안을 쓰도록 설계했습니다. (영상, 예시 문안) 수치와 측정기 ID는 판정 결과에서 코드가 채우고 AI는 문장만 씁니다. "
             "요청 사항에 '고장'이라고 적어도 원인을 확인하지 않았으므로 '이상 의심'으로 바꾸고 그 사실을 알려 줍니다.")

    # 15. 결론 및 다음 단계 (오른쪽 사진 칸)
    s = clone(prs, ref, CONCL)
    title(s, "결론 및 다음 단계")
    drop(find(s, "그림 8"))
    for name in ("사진 자리", "사진 자리 안내"):  # 주제 선정 이유 장의 사진 자리 표시를 그대로 가져온다
        s.shapes._spTree.append(copy.deepcopy(find(ref[BULLET_PHOTO], name)._element))
    set_text(find(s, "사진 자리 안내"), "사진 삽입\n점검 화면 또는 현장 사진 등")
    body(find(s, "TextBox 10", 3.21), [
        "결론",
        ("유성구 측정기 122대 중 실효는 70대", 1),
        ("0 고착은 구즉동·관평동에 몰려 있고 상태값으로는 드러나지 않음", 1),
        ("구즉동(0/9)·관평동(1/9)은 동 단위 PM2.5 정보 공백", 1)])
    body(find(s, "TextBox 11"), [
        "다음 단계",
        ("대전시에 원인 확인·복구 요청 (구즉동 1순위)", 1),
        ("복구 전까지 취약시설에 국가측정소 값 안내", 1),
        ("점검 화면으로 매월 재확인하며 기간을 늘려 감", 1)])
    notes(s, "정리하겠습니다. 설치된 측정기 122대 중 실제로 정보를 주는 측정기는 70대였고, 구즉동과 관평동은 PM2.5 정보가 사실상 비어 있습니다. "
             "유성구는 대전시에 복구를 요청하고, 그동안 취약시설에 국가측정소 값을 안내하며, 점검 화면으로 매월 다시 확인할 수 있습니다.")

    # 16. 참고 문헌 및 자료
    s = clone(prs, ref, APPX)
    title(s, "참고 문헌 및 자료")
    for sh in list(s.shapes):
        if sh.has_table:
            drop(sh)
    nb = find(s, "TextBox 11")
    body(nb, [
        "Callahan. Evaluating Sensor Health. 미국 EPA 발표자료.",
        "Connolly, R. E., et al. (2022). Science of the Total Environment, 807, 150797.",
        "Lin, T.-H., et al. (2022). Learning to identify malfunctioning sensors in a large-scale sensor network. IEEE Sensors Journal.",
        "Park, M.-S., & Baek, K. (2023). Quality management system for an IoT meteorological sensor network (S-DoT). Sensors, 23(5), 2384.",
        "Sun, Y., et al. (2022). Socioeconomic disparities of low-cost air quality sensors in California. AJPH, 112(3), 434–442.",
        "최화진 (2024. 7. 1.). 259억 투입된 대전 '스마트시티 챌린지' 사업 지속성 떨어져 실효성 의문. 중도일보.",
        "자료: 대전광역시 스마트시티 데이터허브, 한국환경공단 에어코리아(공공누리 제3유형), 유성구 노인 및 장애인 복지시설 현황, "
        "한국교육시설안전원 초중등학교위치, 대전광역시 미세먼지 측정소, 유성구 소상공인 신규 이탈 사업체 데이터. 지도 © OpenStreetMap contributors."], size=20)
    place(nb, 1.25, 3.4, 17.5, 6.7)
    for p in nb.text_frame._txBody.findall(qn("a:p")):
        p.find(qn("a:pPr")).set("algn", "l")
    notes(s, "참고 문헌과 사용한 자료입니다.")

    # 감사합니다
    s = clone(prs, ref, THANKS)
    notes(s, "들어 주셔서 감사합니다.")

    # 부록 1, 2
    s = clone(prs, ref, APPX)
    title(s, "부록 - 판정 규칙의 근거", "간헐 기준은 보고율보다 연속 무갱신 시간이 측정기를 잘 구분함")
    table(s, 2.0, 4.0, 16.0, [["간헐 기준", "유성구 간헐", "유성구 실효"], ["처음: 보고율 95% 미만", "8대", "65대"], ["현재: 30분 이상 연속 무갱신", "2대", "70대"]],
          [7.0, 4.5, 4.5], size=22, row_h=0.75)
    nb = find(s, "TextBox 11")
    body(nb, ["처음 기준의 간헐 8대 중 6대는 가장 긴 연속 무갱신이 20분 이하",
              "온천2동 두 측정기: 보고율 94.3%와 91.8%로 비슷, 가장 긴 무갱신은 5분과 40분",
              "0 고착: 같은 측정시각 값은 한 번만 셈. 무보고 1대를 빼고 16대로 검정해도 같은 동 쌍 57개, p < 0.001"], size=24)
    place(nb, 1.25, 6.75, 17.5, 3.2)
    notes(s, "(질문 대비) 간헐 기준을 바꾼 이유와 0 고착 예외 기기에 대한 근거입니다.")

    s = clone(prs, ref, APPX)
    title(s, "부록 - 기간과 원인", "24시간 자료이지만, 무보고는 오래전부터 멈춘 기기가 대부분")
    table(s, 2.5, 4.0, 15.0, [["무보고 33대의 마지막 보고", "대수"], ["수집 당일", "1"], ["12일 전", "1"], ["10-12 (같은 날 멈춤)", "17"], ["1개월 이상 전 (41~504일)", "14"]],
          [10.0, 5.0], size=22, row_h=0.62)
    nb = find(s, "TextBox 11")
    body(nb, ["사흘 뒤 24시간: 0 고착 17대 PM2.5 모두 0, 무보고 33대 중 다시 보고한 기기 0대",
              "원인(기종·설치 차수·통신 구간 등)은 정책 (1)에서 대전시에 확인을 요청할 내용"], size=24)
    place(nb, 1.25, 7.55, 17.5, 2.4)
    notes(s, "(질문 대비) 수집 기간과 원인에 대한 근거입니다.")

    out = OUT / "발표자료_초안.pptx"
    finish(prs, n_ref, out)

    # 따로 고친 덱에 붙여 넣을 수 있게 개요 장만 담은 파일도 만든다
    one = Presentation(str(REF))
    k = len(one.slides)
    overview(one, list(one.slides), OV)
    finish(one, k, OUT / "분석과정_개요.pptx")

    n_main = len(prs.slides) - 1 - 2  # 표지와 부록 2쪽 제외
    assert 15 <= n_main <= 20, f"본문 쪽수 {n_main}"
    assert 15 <= len(prs.slides) - 1 <= 20, "부록 포함 쪽수가 20쪽을 넘습니다"
    print(f"wrote {out.relative_to(ROOT)}: 슬라이드 {len(prs.slides)}장(표지 제외 본문 {n_main}쪽 + 부록 2쪽), {out.stat().st_size / 1e6:.1f}MB")


if __name__ == "__main__":
    build()
