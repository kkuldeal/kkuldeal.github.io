# 꿀딜 · 오늘의 특가

쿠팡 파트너스 **골드박스** 특가를 매일 아침 자동으로 받아 와서, 할인율 높은 순으로 보여 주는 정적 웹사이트입니다.
GitHub Pages(무료)에 그대로 올려 쓸 수 있고, 서버·데이터베이스·유료 프로그램이 필요 없습니다.

- 배포 주소: `https://kkuldeal.github.io`
- 자동 갱신: 매일 **한국시간 07:10 · 07:40** (GitHub Actions, 골드박스는 07:30 에 목록이 바뀝니다)
- 설치 순서: **[SETUP-GUIDE.md](SETUP-GUIDE.md)** 를 그대로 따라 하세요.

## 파일 구성

```
index.html                          화면 (헤더·공유·히어로·오늘의 꿀딜!·가성비 최고! TOP 5·오늘의 행사(기획전 6개)·실시간 인기 특가)
assets/style.css                    스타일 (딱딜과 동일한 480px 중앙 컬럼 레이아웃·디자인 토큰, 다크 모드)
assets/app.js                       data/deals.json 을 읽어 카드·기획전·탭·정렬·공유를 그림
assets/logo.png                     브랜드 로고 (192×192, 투명 배경)
data/deals.json                     특가 데이터 (처음엔 예시 8개, 이후 자동 갱신: items 50개 + themes 6개 + moreLinks)
scripts/fetch_goldbox.py            골드박스 + 베스트셀러 + 기획전 검색 + 딥링크 → data/deals.json 저장
scripts/test_fetch_goldbox.py       위 스크립트 검증용(개발용, 배포와 무관)
.github/workflows/update-deals.yml  매일 07:10·07:40 자동 실행 + 수동 실행 버튼
robots.txt / 404.html / .nojekyll   검색 로봇 안내, 없는 주소 처리(정적 404 폴백), Jekyll 끄기
```

## 화면 구성 메모

- 상단 메뉴 줄(`menubar`)은 메뉴가 '오늘의 특가' 하나뿐이라 `index.html` 에서 뺐습니다. 메뉴가 늘어나면 헤더 아래에 `<nav class="menubar">` 를 다시 넣고 `.menu-link` 를 추가하면 됩니다.
- `discountRate` 가 0 인 상품은 배지 없이 현재 판매가만 보여 주고, 할인이 있으면 `N%`(오늘의 꿀딜! 카드는 `N% 할인`) 빨간 배지로 표시하며 절대 `0%` 를 보여 주지 않습니다.
- 정렬은 드롭다운(`할인율순 ∨` 기본 · `낮은가격순`) 2개이며, 할인율 데이터가 모두 0이면 `할인율순` 에서 원래 목록 순서를 유지합니다.
- 카테고리 칩은 `assets/app.js` 의 `GROUP_RULES` 로 `deals.json` 의 `category` 값을 묶어서 만들며, 상품이 있는 그룹만 표시합니다(식품·생활/주방·가전/디지털·홈/패션·뷰티·여행/레저·반려동물·유아동·기타).
- `오늘의 행사` 기획전 6개(`themes`)는 버튼을 누르면 펼쳐지는 아코디언입니다. `xmas` 기획전의 부제(D-day)는 프론트엔드가 한국 시간 기준으로 계산해 덮어씁니다.
- `더보기 >` 두 곳의 링크는 `deals.json` 의 `moreLinks.campaigns` / `moreLinks.goldbox` 를 쓰고, 값이 없으면 쿠팡 기본 주소로 연결됩니다.
- 히어로 아래 `.about` 한 줄 박스가 쿠팡 파트너스 고지입니다(푸터에는 중복 고지를 두지 않음).

## 동작 방식

1. GitHub Actions 가 매일 07:10·07:40(KST)에 `scripts/fetch_goldbox.py` 를 실행합니다.
2. 스크립트가 쿠팡 파트너스 Open API(`/products/goldbox`)를 **HMAC-SHA256(CEA) 서명**으로 호출합니다.
3. 골드박스 상품이 50개에 모자라면 카테고리별 베스트셀러 API를 카테고리당 1회(최대 6회: 식품·생활용품·주방용품·뷰티·가전디지털·**반려동물용품(1029)**)만 호출해 라운드 로빈으로 50개까지 보충한 뒤, 할인율 높은 순 상위 50개를 `data/deals.json` 에 저장합니다. **반려동물용품은 골드박스에 없어도 최소 4개**가 저장되도록 보장합니다.
4. 6개 기획전(`themes`)은 키워드 검색 API(`/products/search`, `limit=6`, `imageSize=512x512`, `subId`)로 기획전당 1회씩 모아 `themes: [{id, title, subtitle, keyword, items}]` 로 저장합니다.
5. 상품·기획전 링크와 `더보기 >` 두 링크는 Deeplink API(`POST /deeplink`) **한 번**의 호출로 제휴 단축 링크(`shortenUrl`)로 바꿔 `url` / `moreLinks: {campaigns, goldbox}` 에 저장합니다.
6. 바뀐 내용이 있으면 자동으로 commit & push → GitHub Pages 가 몇십 초 뒤 새 화면을 배포합니다.
7. 브라우저는 `data/deals.json` 만 읽어서 화면을 그립니다(그래서 페이지가 아주 가볍습니다).

API 호출에 실패하면 **기존 `data/deals.json` 을 지우지 않고** 그대로 둡니다. 기획전이나 딥링크 변환 같은 일부 호출만 실패해도 `items` 저장은 그대로 진행하고, 실패한 부분만 원래 링크/빈 목록으로 안전하게 폴백합니다.

## 필요한 Secret

| 이름 | 설명 |
| --- | --- |
| `COUPANG_ACCESS_KEY` | 쿠팡 파트너스 Open API Access Key |
| `COUPANG_SECRET_KEY` | 쿠팡 파트너스 Open API Secret Key |
| `COUPANG_SUB_ID` | (선택) 파트너스에 **등록한 채널** ID. 등록 안 된 값은 정산에서 빠집니다 |

## 알아 둘 것

- **할인율이 없을 수 있습니다.** 쿠팡 파트너스 골드박스 응답은 문서상 `categoryName, isRocket, isFreeShipping, productId, productImage, productName, productPrice, productUrl` 만 보장합니다. `discountRate`/`basePrice` 가 함께 오면 할인율 배지·할인율 정렬을 쓰고, 없으면 사이트는 자동으로 **현재 판매가만** 표시하며(배지 없음) `할인율순` 정렬에서는 원래 목록 순서를 유지합니다. (양쪽 모두 처리합니다)
- **API 호출 제한**: 1시간 30회를 넘기면 24시간 정지, 3회 누적이면 계정 정지입니다. 이 스크립트는 정상 1회 실행에 최대 14회(골드박스 1 + 베스트셀러 6 + 키워드 검색 6 + 딥링크 1)만 호출하고, 하루 두 번(07:10·07:40) 돌아도 28회로 한도 안에 들어옵니다. 수동 실행을 연발로 누르지 마세요.
- `imageSize`, `subId` 는 문서에 있는 선택 파라미터라 골드박스는 기본값(300x300), 카테고리 베스트셀러 보충과 기획전 키워드 검색은 512x512 를 넘기고 있습니다. 바꾸려면 `scripts/fetch_goldbox.py` 실행 시 환경변수로 지정하세요.
- `data/deals.json` 에는 `items`(50개), `themes`(기획전 6개), `moreLinks`(더보기 링크 2개)가 들어갑니다. 기존에 올려 둔 `data/deals.json` 이 있다면 ZIP 으로 덮어쓰지 말고 Actions 를 한 번 수동 실행해 새 형식으로 받는 편이 안전합니다.

## 로컬에서 확인하기

```bash
# 1) 문법 검사
python3 -m py_compile scripts/fetch_goldbox.py

# 2) 동작 검사 (네트워크를 쓰지 않는 가짜 응답으로 확인)
python3 scripts/test_fetch_goldbox.py

# 3) 실제 호출 (키가 있을 때). --dry-run 이면 파일을 쓰지 않습니다
COUPANG_ACCESS_KEY=... COUPANG_SECRET_KEY=... python3 scripts/fetch_goldbox.py --dry-run

# 4) 화면 보기 (index.html 을 그냥 더블클릭하면 data 가 안 열릴 수 있어 간단한 서버를 씁니다)
python3 -m http.server 8000
```

## 고지

이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.
상품 정보와 가격의 최종 확인 및 책임은 판매처인 쿠팡에 있습니다.
