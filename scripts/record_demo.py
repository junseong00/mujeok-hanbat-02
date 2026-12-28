"""발표용 시연 영상 세 장면을 녹화한다. 실제 AI는 부르지 않는다(통보문은 점검 화면의 예시 문안, #notice&demo).

먼저 점검 화면을 build/demo/ 에 만든다(vendor/ 폴더도 복사해 둔다):
  .venv/bin/python -I scripts/build_dashboard.py --until 20261101_0455 --out build/demo/base.html
  .venv/bin/python -I scripts/build_dashboard.py --since 20261103_1721 --until 20261104_1720 \
      --prev 20261031_0000:20261101_0455 --out build/demo/cmp.html
사용법: .venv/bin/python -I scripts/record_demo.py  → build/slides/media/scene{1,2,3}.mp4(1536×864)와 미리보기용 마지막 화면 png
지도 타일은 처음 한 번만 OSM 에서 받아 build/demo/tiles/ 에 저장하고 이후에는 저장본을 쓴다(장면당 수십 장).
"""
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "build" / "demo"
MEDIA = ROOT / "build" / "slides" / "media"
TILES = DEMO / "tiles"
UA = "yuseong-data-catalog/0.1"
MAX_FETCH = 300  # 타일 대량 내려받기 방지
INTENT = "구즉동 먼저 쓰고, 고장 난 측정기들 현장 확인 요청.\n11월 말까지 회신 받기. 0 고착은 쉽게 설명."

# 헤드리스 녹화에는 마우스 포인터가 안 찍히므로 화면에 포인터 표시를 그린다
CURSOR = """addEventListener('DOMContentLoaded', () => {
  const c = document.createElement('div');
  c.style.cssText = 'position:fixed;left:-50px;top:-50px;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;' +
    'background:rgba(235,104,52,.3);border:2px solid rgba(235,104,52,.95);z-index:10000;pointer-events:none;transition:transform .12s';
  document.body.append(c);
  addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => c.style.transform = 'scale(.65)', true);
  addEventListener('mouseup', () => c.style.transform = '', true);
});"""

fetched = 0


def tile(route):
    global fetched
    z, x, y = route.request.url.rstrip(".png").split("/")[-3:]
    f = TILES / z / x / f"{y}.png"
    if not f.exists():
        fetched += 1
        assert fetched <= MAX_FETCH, "타일 요청이 너무 많습니다"
        f.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(route.request.url, headers={"User-Agent": UA})
        f.write_bytes(urllib.request.urlopen(req, timeout=20).read())
        time.sleep(0.1)
    route.fulfill(path=str(f), content_type="image/png")


class Scene:
    def __init__(self, browser, name, url):
        self.name, self.t0 = name, time.monotonic()
        self.ctx = browser.new_context(viewport={"width": 1536, "height": 864},
                                       record_video_dir=str(DEMO / "raw"), record_video_size={"width": 1536, "height": 864})
        self.ctx.route("**/tile.openstreetmap.org/**", tile)
        self.ctx.add_init_script(CURSOR)
        self.p = self.ctx.new_page()
        self.p.goto(url)
        self.p.wait_for_load_state("networkidle")
        self.p.mouse.move(1300, 500)
        self.p.wait_for_timeout(300)
        self.start = time.monotonic() - self.t0  # 영상에서 잘라 낼 로딩 구간

    def wait(self, s):
        self.p.wait_for_timeout(int(s * 1000))

    def point(self, sel, click=True, steps=30):
        box = self.p.locator(sel).first.bounding_box()
        self.p.mouse.move(box["x"] + min(box["width"] / 2, 60), box["y"] + box["height"] / 2, steps=steps)
        self.wait(0.25)
        if click:
            self.p.mouse.down(); self.wait(0.08); self.p.mouse.up()

    def scroll_to(self, sel):
        self.p.locator(sel).first.evaluate("e => e.scrollIntoView({behavior: 'smooth', block: 'start'})")
        self.wait(1.4)

    def close(self):
        video = self.p.video
        self.ctx.close()
        src, out = Path(video.path()), MEDIA / f"{self.name}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{self.start:.2f}", "-i", str(src),
                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", "-an", str(out)], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.3", "-i", str(out), "-frames:v", "1",
                        str(out.with_suffix(".png"))], check=True)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                   capture_output=True, text=True, check=True).stdout)
        assert dur > 5, f"{out.name} 영상이 너무 짧습니다({dur:.1f}s)"
        print(f"wrote {out.relative_to(ROOT)} ({dur:.1f}s)")


def main():
    for f in ("base.html", "cmp.html"):
        assert (DEMO / f).exists(), f"build/demo/{f} 가 없습니다. 모듈 설명의 build_dashboard 명령을 먼저 실행하세요."
    shutil.rmtree(DEMO / "raw", ignore_errors=True)
    MEDIA.mkdir(parents=True, exist_ok=True)
    base, cmp_ = (DEMO / "base.html").as_uri(), (DEMO / "cmp.html").as_uri()
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", args=["--allow-file-access-from-files"])

        # 장면 1: 조치 필요 동 → 동 막대 클릭 → 목록이 그 동으로 걸러짐 → 보고 이력 펼치기
        s = Scene(b, "scene1", base)
        s.wait(1.2); s.point(".kpi.alert", click=False); s.wait(1.2)
        s.point('.dong[data-dong="구즉동"]'); s.wait(2.2)
        s.scroll_to("#sus-title"); s.point("#sus tr.row"); s.wait(2.6)
        s.point("#sus tr.row >> nth=1"); s.wait(2.6)
        s.close()

        # 장면 2: 지난 점검 대비 변화 → '신규만' → 새로 생긴 간헐 측정기의 보고 이력
        s = Scene(b, "scene2", cmp_)
        s.wait(1.0); s.point(".kpi >> nth=3", click=False); s.wait(2.0)
        s.scroll_to("#sus-title"); s.point('label:has(#fnew)'); s.wait(2.0)
        s.point('#sus tr.row:has(td:text-is("상대동"))'); s.wait(3.0)
        s.close()

        # 장면 3: 요청 사항 입력 → AI 초안 작성(예시 문안이 차례로 나타남) → 판정과 어긋난 표현 경고
        s = Scene(b, "scene3", base + "#notice&demo")
        s.wait(1.2); s.point("#notice textarea"); s.wait(0.3)
        s.p.locator("#notice textarea").press_sequentially(INTENT, delay=65); s.wait(0.8)
        s.point("#notice .btn.pri"); s.wait(7.5)
        s.point("#chk p:last-child", click=False); s.wait(2.5)
        s.close()
        b.close()
    print(f"새로 받은 지도 타일 {fetched}장")


if __name__ == "__main__":
    sys.exit(main())
