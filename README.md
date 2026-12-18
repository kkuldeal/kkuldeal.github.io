# 꿀딜 · 오늘의 특가

쿠팡 파트너스 **골드박스** 특가를 매일 아침 자동으로 받아 와서, 할인율 높은 순으로 보여 주는 정적 웹사이트입니다.
GitHub Pages(무료)에 그대로 올려 쓸 수 있고, 서버·데이터베이스·유료 프로그램이 필요 없습니다.

- 배포 주소: `https://kkuldeal.github.io`
- 자동 갱신: 매일 **한국시간 07:10 · 07:40** (GitHub Actions, 골드박스는 07:30 에 목록이 바뀝니다)
- 설치 순서: **[SETUP-GUIDE.md](SETUP-GUIDE.md)** 를 그대로 따라 하세요.

## 파일 구성

```
index.html                          화면 (브랜딩·카운트다운·요약·탭·검색·카드·FAQ)
assets/style.css                    스타일 (모바일 우선, 다크 모드 지원)
assets/app.js                       data/deals.json 을 읽어 목록을 그림
data/deals.json                     특가 데이터 (처음엔 예시 8개, 이후 자동 갱신)
scripts/fetch_goldbox.py            골드박스 API 호출 → data/deals.json 저장
scripts/test_fetch_goldbox.py       위 스크립트 검증용(개발용, 배포와 무관)
.github/workflows/update-deals.yml  매일 07:10 자동 실행 + 수동 실행 버튼
robots.txt / 404.html / .nojekyll   검색 로봇 안내, 없는 주소 처리, Jekyll 끄기
```

## 동작 방식

1. GitHub Actions 가 매일 07:10(KST)에 `scripts/fetch_goldbox.py` 를 실행합니다.
2. 스크립트가 쿠팡 파트너스 Open API(`/products/goldbox`)를 **HMAC-SHA256(CEA) 서명**으로 호출합니다.
3. 응답 상품을 정리해 할인율 높은 순 상위 50개를 `data/deals.json` 에 저장합니다.
4. 바뀐 내용이 있으면 자동으로 commit & push → GitHub Pages 가 몇십 초 뒤 새 화면을 배포합니다.
5. 브라우저는 `data/deals.json` 만 읽어서 화면을 그립니다(그래서 페이지가 아주 가볍습니다).

API 호출에 실패하면 **기존 `data/deals.json` 을 지우지 않고** 그대로 둡니다. 사이트가 비는 일은 없습니다.

## 필요한 Secret

| 이름 | 설명 |
| --- | --- |
| `COUPANG_ACCESS_KEY` | 쿠팡 파트너스 Open API Access Key |
| `COUPANG_SECRET_KEY` | 쿠팡 파트너스 Open API Secret Key |
| `COUPANG_SUB_ID` | (선택) 파트너스에 **등록한 채널** ID. 등록 안 된 값은 정산에서 빠집니다 |

## 알아 둘 것

- **할인율이 없을 수 있습니다.** 쿠팡 파트너스 골드박스 응답은 문서상 `categoryName, isRocket, isFreeShipping, productId, productImage, productName, productPrice, productUrl` 만 보장합니다. `discountRate`/`basePrice` 가 함께 오면 할인율 배지·할인율 정렬을 쓰고, 없으면 사이트가 자동으로 **최저가·평균가** 표시와 **추천 순** 정렬로 바뀝니다. (양쪽 모두 처리합니다)
- **API 호출 제한**: 1시간 30회를 넘기면 24시간 정지, 3회 누적이면 계정 정지입니다. 하루 2~3회 호출은 문제 없습니다. 수동 실행을 연발로 누르지 마세요.
- `imageSize`, `subId` 는 문서에 있는 선택 파라미터라 기본값(300x300)만 넘기고 있습니다. 바꾸려면 `scripts/fetch_goldbox.py` 실행 시 환경변수로 지정하세요.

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
