이번엔 웹사이트 디자인을 바꿔보는 걸 할거야.
이건 결과물 v3로 저장해줘. 아래 프롬프트 내용 전체 내용 확인 후 진행해줘.

# 프로젝트
유성에어(Yuseong Air) — 유성구 미세먼지 측정망 점검 대시보드

# 작업 목표

기존 dashboard/ 디렉터리의 프론트엔드를 분석하고,
Blue Contour & Soft Glass 디자인 시스템을 적용해라.

기존 레이아웃, 데이터, 지도, 차트, 기능은 유지하면서
전체 바탕화면과 사이드바의 시각적 연결성을 개선한다.

첨부한 디자인 시안을 기본 레퍼런스로 사용하되,
왼쪽 사이드바와 메인 콘텐츠 사이의 뚜렷한 색상 경계를
자연스럽게 개선하는 것을 최우선으로 한다.

# 1. 핵심 디자인 콘셉트

- Blue Contour
- Soft Glassmorphism
- Seamless Background
- Atmospheric Data Visualization
- Modern Government Dashboard
- Minimal Premium SaaS

맑은 하늘, 공기의 흐름, 유성구의 지형을 연상시키는 디자인.

화면 전체가 하나의 공간처럼 느껴지도록 구성하고,
각 데이터 카드가 그 위에 자연스럽게 떠 있는 듯한
시각적 깊이감을 표현한다.

깔끔하고 전문적이며 고급스러운 분위기를 유지한다.

# 2. 전체 바탕화면 (최우선 적용)

사이드바를 포함한 브라우저 전체 화면에 하나의 공통 배경을 적용한다.

- 왼쪽 사이드바부터 오른쪽 콘텐츠 끝까지 배경이 연결되도록 구성
- 영역별로 배경이 끊기거나 분리되는 현상 제거
- 전체 화면에서 동일한 SVG 등고선 배경 공유
- 옅은 하늘색과 블루 그레이 기반의 부드러운 그라데이션 적용

배경 컬러

- #F6FAFF
- #EDF5FF
- #DEECFF
- #E4F0FF

상단 중앙과 오른쪽에는 은은한 블루 그라데이션을 적용하고,
왼쪽 사이드바 방향으로 자연스럽게 연해지도록 구성한다.

배경은 밝고 깨끗한 느낌을 유지하며,
과도하게 채도가 높거나 진한 파란색은 사용하지 않는다.

# 3. 블루 등고선 패턴

전체 배경에 SVG 기반의 유기적인 등고선 패턴을 구현한다.

등고선은 실제 지형도의 곡선과 공기의 흐름에서
영감을 받은 자연스러운 형태로 디자인한다.

- Color : #609BFF
- Stroke Width : 0.7~1px
- Opacity : 10~20%
- Line Spacing : 6~16px

패턴 배치

- 상단 중앙에서 오른쪽으로 흐르는 등고선
- 오른쪽 화면 가장자리를 따라 이어지는 곡선
- 왼쪽 사이드바 뒤로 자연스럽게 연결되는 곡선
- 화면 하단 모서리에서 다시 나타나는 패턴
- 데이터 카드 사이 여백에서 은은하게 보이는 패턴

사이드바와 메인 화면에 각각 별도의 등고선을 생성하지 말고,
하나의 연속된 배경이 화면 전체를 통과하도록 구현한다.

텍스트가 많은 영역에서는 패턴 농도를 낮춘다.

# 4. 왼쪽 사이드바 (가장 중요한 개선 사항)

기존의 불투명한 흰색 사이드바를 제거하고
반투명한 프로스트 글래스(Frosted Glass) 스타일을 적용한다.

사이드바와 메인 콘텐츠가 하나의 배경을 공유하고,
그 위에 얇은 반투명 유리 패널이 있는 듯한 느낌을 표현한다.

권장 스타일

- Background : rgba(255, 255, 255, 0.28)
- Backdrop Blur : 16px
- Saturation : 115%
- Border Right : none
- Box Shadow : none

필요한 경우 매우 미세한 반투명 경계선만 허용한다.

- Border : 1px solid rgba(255, 255, 255, 0.25)

다음 조건을 반드시 지켜라.

- 사이드바의 순백색 단색 배경 제거
- 메인 콘텐츠와 사이드바 사이의 진한 세로 구분선 제거
- 사이드바 뒤로 블루 등고선이 흐릿하게 비치도록 구현
- 메인 배경과 사이드바의 색상 차이를 최소화
- 사이드바 전체를 하나의 거대한 흰색 카드처럼 표현하지 않기
- 블러 효과는 배경에만 적용
- 메뉴 텍스트, 아이콘, 로고는 선명하게 유지
- 지나치게 반짝이거나 투명한 유리 효과 자제
- 눈에 띄는 그림자와 입체적인 테두리 제거

사이드바의 존재감은 배경색보다 메뉴 배치와
타이포그래피, 활성 상태를 통해 구분한다.

# 5. 사이드바 메뉴 디자인

기존 메뉴 구성과 아이콘을 유지한다.

- 유성에어 로고
- 통합 검색
- 대시보드
- 측정기 점검
- 시설 안내
- 통보문 작성
- 조치 이력
- 판정 기준 및 출처
- 다크 모드

기본 메뉴

- 배경 투명
- 텍스트 #334155
- 아이콘 #526580
- 모서리 곡률 12px

활성화된 메뉴

- Background : rgba(49, 94, 245, 0.10)
- Text : #315EF5
- Icon : #315EF5
- Font Weight : 600
- Border Radius : 12px

마우스 Hover

- Background : rgba(255, 255, 255, 0.45)
- Transition : 180ms ease

통합 검색창

- 반투명 화이트 배경
- 미세한 밝은 테두리
- 부드러운 모서리
- 사이드바 배경과 자연스럽게 조화

# 6. 사이드바 하단 일러스트

기존 대전광역시 유성구 랜드마크 일러스트를 유지한다.

일러스트가 독립된 사각형 이미지처럼 보이지 않도록 개선한다.

- 일러스트 가장자리의 경계를 부드럽게 처리
- 상단과 하단에 그라데이션 마스크 적용
- 블루 등고선 배경과 자연스럽게 연결
- 옅은 하늘색 배경과 일러스트의 색상 통일
- 기존 유성구의 지역적 정체성 유지

사이드바 배경에서 자연스럽게 풍경이 나타나는 느낌을 구현한다.

# 7. 상단 헤더

- 헤더 배경은 투명하게 유지
- 전체 바탕화면의 블루 등고선이 그대로 보이도록 구현
- 별도의 흰색 헤더 박스 사용 금지
- 제목은 진한 네이비와 Bold 폰트 사용
- 부가 정보는 블루 그레이 컬러 적용
- 날짜 선택 버튼은 반투명 화이트 스타일
- 점검표 내보내기 버튼은 브랜드 블루 그라데이션

# 8. 상단 KPI 카드

기존 4개 카드 구성을 유지한다.

① 등록 측정기

- #2854E8 → #5385FF 블루 그라데이션
- 카드 우측 하단에 화이트 등고선 패턴
- 흰색 텍스트와 아이콘
- 부드러운 블루 그림자

② 실효 측정기

- 화이트 배경
- 민트 그린 진행률 그래프

③ 이상 의심 측정기

- 화이트 배경
- 오렌지 진행률 그래프

④ 점검 필요 지역

- 화이트 배경
- 레드 포인트와 기존 미니맵 유지

모든 KPI 카드에 동일한 모서리 곡률과 그림자를 적용한다.

# 9. 지도 및 데이터 패널

사이드바에는 반투명 효과를 적용하되,
데이터를 표시하는 영역에는 충분한 불투명도를 유지한다.

- 행정동별 측정망 지도
- 이상 의심 유형 도넛 차트
- 우선 점검 지역 목록
- 측정기 상세 정보
- 데이터 테이블

위 영역의 배경은 불투명한 화이트로 유지한다.

지도와 차트 위에 등고선 패턴이 겹치지 않도록 한다.
기존 상태별 색상과 실제 데이터를 유지한다.

# 10. 디자인 토큰

Primary Blue       : #315EF5
Primary Light      : #EAF2FF
Background         : #F6FAFF
Background Accent  : #DEECFF
Surface            : #FFFFFF
Glass Surface      : rgba(255,255,255,0.28)
Glass Blur         : 16px
Border             : #DCE8FA
Text Primary       : #14213D
Text Secondary     : #64748B
Success            : #14B8A6
Warning            : #FF8A5B
Danger             : #F43F5E
Contour            : #609BFF

Card Radius        : 20px
Button Radius      : 12px
Card Gap           : 20px
Content Padding    : 32px

Card Shadow
0 4px 16px rgba(49, 94, 245, 0.07)

Card Hover Shadow
0 8px 24px rgba(49, 94, 245, 0.12)

# 11. 다크 모드

다크 모드에서도 사이드바와 메인 영역이
하나의 배경으로 자연스럽게 연결되도록 구현한다.

- Background : #0B1426
- Surface : #17243A
- Sidebar : rgba(20, 36, 60, 0.32)
- Backdrop Blur : 16px
- Contour : #438BFF
- Contour Opacity : 8~15%
- Text Primary : #F1F5F9

딥 네이비 배경 위에 은은한 블루 등고선이 흐르고,
사이드바는 반투명 다크 글래스 스타일로 구현한다.

# 12. 기술적 구현 조건

- 기존 프로젝트의 기술 스택 유지
- CSS Variables 기반 디자인 토큰 관리
- 공통 최상위 레이아웃에 배경 적용
- SVG 등고선 패턴은 하나의 공통 배경 레이어로 관리
- Sidebar와 Main은 동일한 배경 레이어 공유
- backdrop-filter를 활용한 사이드바 블러 구현
- filter: blur()로 사이드바 자체를 흐리게 처리하지 않기
- backdrop-filter 미지원 환경에서는 반투명 배경으로 대체
- 배경 레이어에 pointer-events: none 적용
- 기존 지도와 인터랙션의 성능 유지
- 반응형 화면 대응
- 불필요한 외부 라이브러리 추가 금지

# 13. 적용 범위

다음 모든 화면에 공통 디자인 시스템을 적용한다.

- 대시보드
- 측정기 점검
- 시설 안내
- 통보문 작성
- 조치 이력
- 기기 상세 화면
- 모달 및 드롭다운

# 14. 기존 기능 유지

- 기존 데이터와 분석 결과 변경 금지
- 기존 API와 백엔드 로직 유지
- 지도와 차트 데이터 유지
- 기존 메뉴 구성 및 사용자 동선 유지
- 기존 브랜드 로고 유지
- 라이트 모드 및 다크 모드 전환 기능 유지

# 15. 최종 검증

1440×836 데스크톱 해상도를 기준으로 다음을 확인한다.

- 사이드바와 메인 화면의 배경이 자연스럽게 이어지는가?
- 사이드바에 흰색 세로 띠처럼 보이는 경계가 남아 있지 않은가?
- 등고선이 사이드바 뒤에서 자연스럽게 흐려지는가?
- 메뉴 텍스트와 아이콘이 선명하게 유지되는가?
- 지도와 차트의 가독성이 유지되는가?
- 전체 화면이 하나의 일관된 디자인으로 보이는가?

구현 완료 후 빌드와 기능 테스트를 수행하고,
라이트 모드와 다크 모드의 전체 화면 스크린샷을 제공해라.


---------------------------

핵심 CSS 참고 코드
프롬프트와 함께 아래 스타일을 전달하면 의도를 더 명확하게 표현할 수 있습니다.
:
.app-layout {
  position: relative;
  isolation: isolate;
  min-height: 100vh;
  background:
    radial-gradient(
      ellipse at 80% 0%,
      #deecff 0%,
      transparent 65%
    ),
    linear-gradient(
      135deg,
      #f6faff 0%,
      #edf5ff 50%,
      #e4f0ff 100%
    );
}

.app-layout::before {
  content: "";
  position: fixed;
  inset: 0;
  background: url("/blue-contour.svg")
    center / cover no-repeat;
  opacity: 0.16;
  pointer-events: none;
  z-index: -1;
}

.sidebar {
  background: rgba(255, 255, 255, 0.28);
  backdrop-filter: blur(16px) saturate(115%);
  -webkit-backdrop-filter: blur(16px) saturate(115%);

  border-right: none;
  box-shadow: none;
}

.main-content {
  background: transparent;
}

.sidebar-item.active {
  background: rgba(49, 94, 245, 0.1);
  color: #315ef5;
  border-radius: 12px;
  font-weight: 600;
}

.dashboard-card {
  background: #ffffff;
  border: 1px solid rgba(220, 232, 250, 0.8);
  border-radius: 20px;
  box-shadow: 0 4px 16px rgba(49, 94, 245, 0.07);
}


---------------------------
2. 디자인 벤치마킹 레퍼런스
위 프롬프트에 다음 링크도 함께 전달하는 것을 추천합니다.

레퍼런스	참고할 요소
Project Management SaaS	전체 레이아웃, 배경, 카드
AI Code Review	등고선 패턴
Productivity SaaS	부드러운 그라데이션
Automation Agency	다크 모드 분위기

## 레퍼런스 링크

| 레퍼런스 | 참고할 요소 |
|---|---|
| [Project Management SaaS](https://getdesign.md/website-templates/project-management-saas-website-template) | 전체 레이아웃, 배경, 카드 |
| [AI Code Review](https://getdesign.md/designer/templates/code-review-saas/previews/site-card.webp) | **등고선 패턴** |
| [Productivity SaaS](https://getdesign.md/website-templates/productivity-app-website-template) | 부드러운 그라데이션 |
| [Automation Agency](https://getdesign.md/website-templates/business-automation-website-template) | 다크 모드 분위기 |
