# 꿀딜 특가 사이트 — 처음부터 끝까지 안내서

프로그램 설치 없이 **브라우저만으로** 끝낼 수 있습니다. 천천히 따라 하면 30~40분이면 내 주소로 특가 페이지가 열립니다.

> 만들고 나면 이렇게 됩니다
> - 주소: `https://kkuldeal.github.io`
> - 매일 오전 7시 10분과 7시 40분, 쿠팡 골드박스 특가가 **자동으로** 새로 올라옵니다. (골드박스는 오전 7시 30분에 목록이 바뀝니다)
> - 스레드 프로필 링크에 이 주소를 걸어 두면 됩니다.

---

## 0. 준비물 체크

- [ ] 이메일 하나 (GitHub 가입용)
- [ ] **쿠팡 파트너스에 가입되어 있고 승인된 계정** (API 키를 받으려면 필요합니다)
- [ ] 컴퓨터 (윈도우·맥 모두 됩니다)
- [ ] 이 폴더의 압축을 푼 파일들 (`index.html`, `assets`, `data`, `scripts` …)

---

## 1. GitHub 가입하기

이미 계정이 있으면 2단계로 넘어가세요.

1. 주소창에 `github.com` 을 입력합니다.
2. 오른쪽 위 **Sign up** 을 누릅니다.
3. 차례로 입력합니다.
   - **Email** — 자주 쓰는 메일
   - **Password** — 8자 이상, 영어·숫자 섞어서
   - **Username** — 이게 나중에 **내 사이트 주소**가 됩니다. 영문 소문자·숫자로 정하세요. (예: `kkuldeal`)
4. 메일로 온 인증 코드를 넣으면 가입 끝입니다.
5. 무료 요금제(**Free**)로 충분합니다. 결제 정보는 넣지 않아도 됩니다.

> ⚠️ Username 은 나중에 사이트 주소가 되니 신중하게 정하세요. (나중에 바꿀 수 있지만 주소도 같이 바뀝니다.)

---

## 2. 내 사이트 저장소 만들기

1. 주소창에 `github.com/new` 를 입력합니다.
2. **Repository name** 칸에 아래처럼 입력합니다.

   ```
   kkuldeal.github.io
   ```

   예를 들어 아이디가 `kkuldeal` 이면 `kkuldeal.github.io` 입니다.
   **`kkuldeal` 부분은 1단계에서 정한 Username 과 똑같이** 써야 합니다.

3. 아래로 내려 **Public** 을 선택합니다.
   > 무료 계정에서 GitHub Pages(무료 웹 호스팅)를 쓰려면 **반드시 Public** 이어야 합니다. Private 은 유료입니다.
4. **Add a README file** 에 체크합니다. (나중에 파일을 올리기 쉽게 해 줍니다.)
5. 맨 아래 **Create repository** 를 누릅니다.

---

## 3. 사이트 파일 올리기

1. 압축을 풀어 둡니다. 안에 이런 파일·폴더가 있습니다.

   ```
   index.html
   assets/      (style.css, app.js)
   data/        (deals.json)
   scripts/     (fetch_goldbox.py, test_fetch_goldbox.py)
   SETUP-GUIDE.md   ← 지금 보고 있는 이 문서
   README.md
   robots.txt
   404.html
   .nojekyll
   .github/     ← 컴퓨터에서 숨김 폴더라 안 보일 수 있습니다
   ```

2. 방금 만든 저장소 화면에서 **Add file** → **Upload files** 를 누릅니다.
3. 파일과 폴더를 **한 번에 끌어다 놓습니다.**
   - 폴더(`assets`, `data`, `scripts`)도 그대로 끌어다 놓으면 폴더째로 올라갑니다.
   - `.nojekyll` 처럼 점(.)으로 시작하는 파일은 컴퓨터에서 숨겨져 있을 수 있습니다.
     - 윈도우: 파일 탐색기 → 보기 → **숨긴 항목** 체크
     - 맥: `Command` + `Shift` + `.`
   - 못 올렸다면 4단계에서 만드는 방법으로 직접 만들면 됩니다(내용은 한 줄도 없는 빈 파일).
4. 아래로 내려 **Commit changes** → **Commit changes** 를 한 번 더 누릅니다.

> 💡 `.github` 폴더는 웹 업로드에서 빠지는 일이 흔합니다. 그래서 다음 단계에서 **직접 만듭니다.**

---

## 4. 자동 업데이트 설정 파일 만들기

이 파일이 "매일 아침 7시에 특가를 새로 받아 오는" 역할을 합니다.

1. 저장소 화면 위쪽 **Add file** → **Create new file** 을 누릅니다.
2. 파일 이름 칸에 아래를 **그대로** 입력합니다. (슬래시 `/` 를 치면 자동으로 폴더가 생깁니다.)

   ```
   .github/workflows/update-deals.yml
   ```

3. 본문 칸에 아래 내용을 **전부 복사해서 붙여넣습니다.**

```yaml
name: 골드박스 특가 자동 업데이트

# 매일 두 번 자동 실행합니다 (한국시간).
# 쿠팡 골드박스 목록은 매일 오전 7시 30분에 새로 바뀌기 때문에,
# 07:10(첫 확인)과 07:40(바뀐 목록 확인)에 한 번씩 돌립니다.
# GitHub Actions 는 UTC 기준이라 22:10 UTC = 다음 날 07:10 KST 입니다.
on:
  schedule:
    - cron: '10 22 * * *'
    - cron: '40 22 * * *'
  workflow_dispatch: {}

permissions:
  contents: write

concurrency:
  group: update-deals
  cancel-in-progress: false

jobs:
  update:
    name: 골드박스 받아서 data/deals.json 갱신
    runs-on: ubuntu-latest
    timeout-minutes: 15

    steps:
      - name: 저장소 내려받기
        uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: 파이썬 준비
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: 쿠팡 파트너스 골드박스 수집
        env:
          COUPANG_ACCESS_KEY: ${{ secrets.COUPANG_ACCESS_KEY }}
          COUPANG_SECRET_KEY: ${{ secrets.COUPANG_SECRET_KEY }}
          # (선택) 파트너스 링크에 붙일 추적 코드. 비워 두어도 됩니다.
          COUPANG_SUB_ID: ${{ secrets.COUPANG_SUB_ID }}
        run: |
          python scripts/fetch_goldbox.py

      - name: 실행 결과 요약 남기기
        if: always()
        run: |
          python - <<'PY'
          import json, os, pathlib
          path = pathlib.Path("data/deals.json")
          summary = os.environ.get("GITHUB_STEP_SUMMARY")
          if not path.exists() or not summary:
              raise SystemExit(0)
          data = json.loads(path.read_text(encoding="utf-8"))
          info = data.get("summary", {})
          lines = ["### 꿀딜 · 오늘의 특가", "", f"- 상품 수: **{data.get('count', 0)}개**"]
          if info.get("maxDiscount", 0) > 0:
              lines.append(f"- 최대 할인율: **{info.get('maxDiscount', 0)}%**")
              lines.append(f"- 평균 할인율: **{info.get('avgDiscount', 0)}%**")
          lines.append(f"- 갱신 시각: {data.get('updatedLabel', data.get('updatedAt', ''))}")
          lines.append("")
          for item in data.get("items", [])[:5]:
              rate = int(item.get("discountRate") or 0)
              head = f"{rate}% · " if rate > 0 else ""
              lines.append(f"- {head}{item['name']} · {item['price']:,}원")
          with open(summary, "a", encoding="utf-8") as handle:
              handle.write("\n".join(lines) + "\n")
          PY

      - name: 변경된 파일 커밋하고 올리기
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add data/deals.json
          if git diff --cached --quiet; then
            echo "바뀐 내용이 없어 커밋하지 않습니다."
            exit 0
          fi
          git commit -m "chore: 골드박스 특가 갱신 ($(TZ=Asia/Seoul date '+%Y-%m-%d %H:%M'))"
          for attempt in 1 2 3; do
            if git push; then
              echo "올리기 완료"
              exit 0
            fi
            echo "올리기 실패, ${attempt}번째 재시도 준비"
            git pull --rebase --autostash origin "${GITHUB_REF_NAME}" || true
            sleep 5
          done
          echo "::error::변경 내용을 저장소에 올리지 못했습니다."
          exit 1
```

4. 아래로 내려 **Commit changes** → **Commit new file** 을 누릅니다.

> 💡 압축 파일 안의 `.github/workflows/update-deals.yml` 을 올릴 수 있었다면 이 단계는 건너뛰어도 됩니다. 같은 파일입니다.

---

## 5. 쿠팡 파트너스 API 키 발급받기

1. `partners.coupang.com` 에 로그인합니다.
2. 상단 메뉴에서 **Open API**(또는 **도구 → API 키 관리**)를 찾습니다.
3. **Access Key** 와 **Secret Key** 를 확인하고 메모장에 적어 둡니다.
   - Secret Key 는 **다시 보여 주지 않는 경우가 많습니다.** 꼭 적어 두세요.
   - 메뉴가 안 보이면 파트너스 승인 상태를 먼저 확인하세요. 승인 전이거나 실적 조건이 안 되면 파트너스 고객센터에 "Open API 키 발급" 문의를 남기면 됩니다.

---

## 6. 키를 GitHub 에 안전하게 넣기 (Secret)

키를 코드에 직접 쓰면 사이트를 보는 사람에게 그대로 노출됩니다. 그래서 **Secret** 에 넣습니다.

1. 저장소 화면 → **Settings** → 왼쪽 메뉴 **Secrets and variables** → **Actions**
2. **New repository secret** 을 누릅니다.
3. 첫 번째 키
   - **Name**: `COUPANG_ACCESS_KEY`
   - **Secret**: 5단계에서 적어 둔 Access Key 값
   - **Add secret**
4. **New repository secret** 을 한 번 더 눌러 두 번째 키
   - **Name**: `COUPANG_SECRET_KEY`
   - **Secret**: Secret Key 값
   - **Add secret**

> ⚠️ Name 은 **대소문자까지 똑같이** 써야 합니다. `coupang_access_key` 처럼 소문자로 쓰면 인식되지 않습니다. (가장 흔한 실수 1위)
> 💡 `COUPANG_SUB_ID` 는 선택입니다. 나중에 어느 링크로 팔렸는지 구분하고 싶을 때 추가하면 됩니다.

---

## 7. 사이트 켜기 (GitHub Pages)

1. 저장소 화면 → **Settings** → 왼쪽 메뉴 **Pages**
2. **Build and deployment** 아래 **Source** 를 **Deploy from a branch** 로 선택합니다.
3. **Branch** 에서 `main` 을 고르고, 옆 폴더 칸은 **`/ (root)`** 그대로 둡니다.
4. **Save** 를 누릅니다.
5. 1~2분 기다린 뒤 주소창에 `https://kkuldeal.github.io` 를 입력합니다.
   - 페이지 위쪽에 "Your site is live at …" 이 보이면 성공입니다.

> 💡 처음에는 **테스트용 예시 상품 8개**가 보입니다. 실제 특가는 다음 단계를 하면 채워집니다.

---

## 8. 자동 업데이트 한 번 직접 실행해 보기

예약(매일 7시)을 기다리지 않고 지금 바로 확인하는 방법입니다.

1. 저장소 화면 위쪽 **Actions** 탭을 누릅니다.
   - 처음 한 번은 "I understand my workflows, go ahead and enable them" 같은 버튼이 나올 수 있습니다. 눌러 주세요.
2. 왼쪽 목록에서 **골드박스 특가 자동 업데이트** 를 누릅니다.
3. 오른쪽 **Run workflow** → 초록색 **Run workflow** 버튼을 누릅니다.
4. 30초~2분 뒤 새로고침하면 목록에 실행 기록이 생깁니다.
   - **초록 체크** = 성공
   - **빨간 X** = 실패 → 아래 10단계 표를 보세요. (실패해도 사이트는 이전 상품 그대로 열립니다.)
5. 실행 기록을 눌러 **Summary** 를 보면 몇 개 상품을 받아 왔는지 한눈에 보입니다.
6. 사이트를 새로고침합니다. 예시 상품이 **실제 골드박스 특가 50개**로 바뀌고, 히어로의 날짜 칩(툴팁: 갱신 시각)과 `오늘의 행사` 기획전 6개가 함께 채워집니다.

---

## 9. 잘 됐는지 확인 목록

- [ ] `https://kkuldeal.github.io` 에서 `꿀딜 · 오늘의 특가` 화면이 보인다
- [ ] 날짜 칩과 **자정까지 남은 시간**이 1초마다 줄어든다
- [ ] `실시간 인기 특가` 목록이 50개이고, 카테고리 탭(반려동물 포함)을 누르면 목록이 걸러진다
- [ ] `오늘의 꿀딜!` 카드와 `가성비 최고! TOP 5` 카드 5개가 보인다
- [ ] 정렬 드롭다운(`할인율순 ∨`)을 눌러 `낮은가격순` 을 고르면 순서가 바뀐다
- [ ] `오늘의 행사` 기획전 버튼 6개가 있고, 누르면 해당 상품이 펼쳐진다(크리스마스 부제는 `D-6` 처럼 자동 계산)
- [ ] `특가 확인하기` 를 누르면 **새 창**으로 쿠팡이 열린다
- [ ] `더보기 >` 두 곳이 제휴 단축 링크(`link.coupang.com/...`)로 열린다
- [ ] Actions 실행 결과가 **초록 체크**다

---

## 10. 안 될 때 (증상별 해결)

| 증상 | 원인 | 해결 |
| --- | --- | --- |
| 사이트가 **404** | Pages 가 아직 준비 중이거나 저장소 이름이 다름 | 1~2분 더 기다리기. 저장소 이름이 `kkuldeal.github.io` 인지, Pages 의 Branch 가 `main` 인지 확인 |
| 화면에 **"특가 목록을 불러오지 못했어요"** | `data/deals.json` 이 없거나 경로가 다름 | 저장소에 `data` 폴더 안 `deals.json` 이 있는지 확인. 파일명은 소문자 `deals.json` |
| `오늘의 행사` 기획전이 안 보임 | `deals.json` 에 `themes` 가 없거나 검색 API 가 모두 실패 | Actions Summary/로그에서 `기획전 수집: n/6개` 확인. 다음 실행에 다시 시도 |
| Actions 가 **빨간 X**, 로그에 `COUPANG_ACCESS_KEY … 설정되지 않았습니다` | Secret 이름 오타 또는 미등록 | 6단계를 다시. 이름은 `COUPANG_ACCESS_KEY`, `COUPANG_SECRET_KEY` 정확히 |
| 로그에 `인증에 실패했습니다 (HTTP 401)` | 키 값이 틀렸거나 다른 서비스 키 | 파트너스에서 키를 다시 확인해 Secret 값을 새로 등록 |
| 로그에 `골드박스 응답에 상품이 없습니다` | 쿠팡 쪽 일시 오류 | 다음 날 자동으로 다시 시도됩니다. 필요하면 Run workflow 로 재실행 |
| **사진이 안 보이고 "이미지 준비 중"** | 상품 이미지 주소가 바뀌었거나 쿠팡이 막은 경우 | 상품 정보는 정상입니다. 다음 갱신 때 대부분 해결 |
| 매일 7시가 아니라 **7시 20~40분에 갱신** | GitHub 예약 작업은 몰릴 때 늦게 시작 | 정상 동작입니다. 시간이 꼭 맞아야 하면 여유를 두세요 |
| **예전 상품이 계속 보임** | 브라우저가 예전 화면을 기억 | 새로고침(당겨서 새로고침) 한 번 |
| 카드에 **할인율 배지가 없음** | 쿠팡 응답에 할인율 정보가 없는 날 | 정상 동작입니다. 현재 판매가만 표시합니다. 아래 13번 항목을 보세요 |
| 60일 넘게 아무 활동이 없으면 예약이 멈출 수 있음 | GitHub 정책 | 매일 자동 커밋이 쌓이면 대부분 계속 돕니다. Actions 탭에서 **Enable** 로 다시 켤 수 있습니다 |

---

## 11. 나중에 바꾸고 싶을 때

| 바꾸고 싶은 것 | 고칠 파일 | 위치 |
| --- | --- | --- |
| 사이트 이름·문구 | `index.html` | `<header>` 안 `.brand`, 히어로 제목·부제 |
| 포인트 색(파랑·빨강) | `assets/style.css` | 맨 위 `--blue: #3182f6;` / `--red: #d92b3a;` 값 |
| 한 번에 보여 줄 상품 수 | `scripts/fetch_goldbox.py` | 맨 위 `MAX_ITEMS = 50` |
| 수집 카테고리·반려동물 최소 개수 | `scripts/fetch_goldbox.py` | `BESTSELLER_CATEGORIES`, `PET_MIN_ITEMS` |
| 기획전 6개 제목·부제·검색어 | `scripts/fetch_goldbox.py` | `THEMES` |
| `더보기 >` 링크 | `scripts/fetch_goldbox.py` | `MORE_LINKS` |
| 갱신 시간 | `.github/workflows/update-deals.yml` | `cron: '10 22 * * *'` |
| 상품 카드 버튼 문구 | `assets/app.js` | `'특가 확인하기'` 부분 |

**갱신 시간(cron) 계산법** — GitHub 는 **UTC(세계표준시)** 로 적습니다. 한국시간에서 **9시간을 빼세요.**

| 원하는 한국시간 | cron 에 적을 값 |
| --- | --- |
| 오전 6:00 | `0 21 * * *` |
| 오전 7:10 (기본·첫 확인) | `10 22 * * *` |
| 오전 7:40 (기본·바뀐 목록 확인) | `40 22 * * *` |
| 오전 8:00 | `0 23 * * *` |
| 오후 6:00 | `0 9 * * *` |

> 왜 두 번일까요? 쿠팡 골드박스 목록이 **매일 오전 7시 30분**에 새로 바뀝니다. 7시 10분에 한 번 받아 두고, 바뀐 뒤인 7시 40분에 한 번 더 받아 오면 하루 종일 최신 목록이 유지됩니다. 한 번만 돌리고 싶으면 `- cron: '10 22 * * *'` 줄 하나를 지우세요.

---

## 12. 다 됐으면 — 스레드에 연결하기

1. 스레드 앱 → 프로필 → **프로필 편집** → **링크** 칸에 `https://kkuldeal.github.io` 를 넣습니다.
2. 글을 올릴 때 "오늘 특가 정리해 뒀어요" 같은 문장과 함께 링크를 붙이면 됩니다.
   (본문에 링크를 넣기보다 **프로필 링크 + 댓글** 쪽이 도달에 유리합니다.)

---

## 13. 꼭 알아 둘 것

- 이 페이지는 **쿠팡 파트너스 활동의 일환**이며, 링크를 통해 구매가 일어나면 일정액의 수수료를 받습니다. 그래서 히어로 아래 `.about` 한 줄 박스에 고지 문구를 넣어 두었습니다(모든 페이지에 이 고지를 유지하세요). **지우지 마세요.**
- 상품 가격은 **갱신 시점 기준**입니다. 쿠팡에서 실시간으로 바뀌므로 "최저가"라고 단정하지 말고 "확인" 이라고 안내하는 편이 안전합니다.
- **할인율이 안 나올 때가 있습니다.** 쿠팡 파트너스 API 응답에 `discountRate`(할인율)와 정가가 없으면, 사이트는 자동으로 **현재 판매가만** 보여 주고(빨간 배지 없음) `할인율순` 정렬에서는 원래 목록 순서를 유지합니다. 화면이 비거나 0%로 도배되지 않으니 그대로 쓰셔도 됩니다. (할인율이 함께 내려오는 날에는 원래대로 % 표시가 나옵니다.)
- **수동 실행(Run workflow)을 여러 번 누르지 마세요.** 쿠팡은 1시간에 30회가 넘으면 24시간 정지하고, 그게 3번 쌓이면 계정이 정지됩니다. 스크립트는 정상 1회 실행에 최대 14회(골드박스 1 + 베스트셀러 6 + 기획전 검색 6 + 딥링크 1)를 호출하고, 하루 두 번 자동 실행은 합쳐도 28회로 한도 안에 들어옵니다.
- `subId` 는 **쿠팡 파트너스에 채널로 등록한 값**만 넣으세요. 등록하지 않은 값을 넣으면 그 클릭은 정산에서 빠집니다. 모르면 비워 두면 됩니다.
- 상품명·이미지·링크는 **쿠팡이 제공하는 값**을 그대로 씁니다. 직접 가격을 만들어 넣지 마세요.
- 무료 계정 + Public 저장소면 호스팅도 자동화도 **0원**입니다. 도메인을 사고 싶어지면 나중에 `kkuldeal.com` 같은 주소를 연결할 수 있습니다(연 1~2만 원).
