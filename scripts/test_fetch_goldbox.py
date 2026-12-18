#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_goldbox.py 검증용 스크립트 (개발용, 배포에는 영향 없음).

실행: python3 scripts/test_fetch_goldbox.py
- 네트워크를 쓰지 않습니다. 쿠팡 응답을 흉내 낸 가짜 데이터로 확인합니다.
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fetch_goldbox as fg  # noqa: E402

passed = 0
failed = 0


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print("  ✓ " + name)
    else:
        failed += 1
        print("  ✗ " + name + (" — " + str(detail) if detail else ""))


FAKE_RESPONSE = {
    "rCode": "0",
    "rMessage": "",
    "data": [
        {
            "productId": 8001,
            "productName": "가짜 상품 A",
            "productPrice": 12000,
            "basePrice": 40000,
            "discountRate": 70,
            "productImage": "https://image.example/a.jpg",
            "productUrl": "https://www.coupang.com/vp/products/8001",
            "categoryName": "생활용품",
            "isRocket": True,
            "isFreeShipping": True,
        },
        {
            "productId": 8002,
            "productName": "가짜 상품 B",
            "productPrice": 9000,
            "basePrice": 0,
            "discountRate": 40,
            "productImage": "",
            "productUrl": "",
            "categoryName": "",
            "isRocket": "Y",
            "isFreeShipping": False,
        },
        {
            "productId": 8003,
            "productName": "가짜 상품 C",
            "productPrice": 5000,
            "basePrice": 20000,
            "discountRate": 0,
            "productUrl": "https://link.coupang.com/a/abc",
            "categoryName": "식품",
            "isRocket": False,
            "isFreeShipping": True,
        },
        {"productId": 8004, "productName": "가격 없는 상품", "productPrice": 0},
        "잘못된 형식",
    ],
}

FAKE_DEEPLINK = {
    "rCode": "0",
    "data": [
        {
            "originalUrl": "https://www.coupang.com/vp/products/8001",
            "shortenUrl": "https://link.coupang.com/a/converted1",
        }
    ],
}

CATEGORY_LABELS = {
    "1012": "식품",
    "1014": "생활용품",
    "1013": "주방용품",
    "1010": "뷰티",
    "1016": "가전디지털",
    "1029": "반려동물용품",
}


def make_product(pid, price=10000, rate=10, cat="식품", url=None):
    return {
        "productId": pid,
        "productName": "가짜 상품 {}".format(pid),
        "productPrice": price,
        "basePrice": int(price / (1 - rate / 100.0)) if rate else price,
        "discountRate": rate,
        "productImage": "https://image.example/{}.jpg".format(pid),
        "productUrl": url if url is not None else "https://www.coupang.com/vp/products/{}".format(pid),
        "categoryName": cat,
        "isRocket": True,
        "isFreeShipping": True,
    }


def test_signature():
    print("[1] CEA 서명")
    auth = fg.build_authorization(
        "GET",
        "/v2/providers/affiliate_open_api/apis/openapi/v1/products/goldbox",
        "limit=50",
        "ACCESS-KEY",
        "SECRET-KEY",
        signed_date="261218T000000Z",
    )
    check("CEA 형식으로 시작", auth.startswith("CEA algorithm=HmacSHA256, access-key=ACCESS-KEY"), auth)
    check("signed-date 포함", "signed-date=261218T000000Z" in auth)
    sig = auth.split("signature=")[-1]
    check("서명은 64자리 16진수", len(sig) == 64 and all(c in "0123456789abcdef" for c in sig), sig[:20])

    # 서명 대상 문자열 = 날짜 + 메서드 + 경로 + 쿼리
    import hashlib
    import hmac

    expected = hmac.new(
        b"SECRET-KEY",
        b"261218T000000Z" + b"GET" + b"/v2/providers/affiliate_open_api/apis/openapi/v1/products/goldbox" + b"limit=50",
        hashlib.sha256,
    ).hexdigest()
    check("계산식이 공식 예제와 동일", sig == expected)

    auth2 = fg.build_authorization("GET", "/x", "", "A", "B", signed_date="261218T000000Z")
    auth3 = fg.build_authorization("GET", "/x", "", "A", "B", signed_date="261218T000001Z")
    check("날짜가 다르면 서명도 달라짐", auth2 != auth3)


def test_normalize():
    print("[2] 응답 정리")
    a = fg.normalize_product(FAKE_RESPONSE["data"][0], 0)
    check("상품명 유지", a["name"] == "가짜 상품 A", a["name"])
    check("가격/정가 숫자 변환", a["price"] == 12000 and a["originalPrice"] == 40000)
    check("할인율 유지", a["discountRate"] == 70)
    check("로켓배송 플래그", a["isRocket"] is True)
    check("id 는 문자열", a["id"] == "8001")

    b = fg.normalize_product(FAKE_RESPONSE["data"][1], 1)
    check("카테고리 없으면 '기타'", b["category"] == "기타", b["category"])
    check("링크 없으면 빈 문자열", b["url"] == "")
    check("'Y' 문자열은 True", b["isRocket"] is True)

    c = fg.normalize_product(FAKE_RESPONSE["data"][2], 2)
    check("할인율 0이면 정가로 계산", c["discountRate"] == 75, c["discountRate"])
    check("이미 제휴 링크면 그대로", fg.is_partner_link(c["url"]) is True)

    check("가격 0원 상품은 쓰지 않음", fg.normalize_product({"productPrice": 0, "productName": "x"}, 3)["price"] == 0)

    # http 이미지/링크는 https 로 바꿔 준다(혼합 콘텐츠 방지)
    httpsed = fg.normalize_product(
        {"productPrice": 1000, "productName": "y", "productImage": "http://static.coupangcdn.com/a.jpg",
         "productUrl": "http://link.coupang.com/a/b"}, 4)
    check("http 이미지 -> https", httpsed["image"].startswith("https://"), httpsed["image"])
    check("http 링크 -> https", httpsed["url"].startswith("https://"), httpsed["url"])

    # 반려동물 판별 (반려동물용품 / 반려·애완 혼합 표기 모두)
    check("반려동물용품 -> 반려동물", fg.is_pet_item({"category": "반려동물용품"}) is True)
    check("반려/애완용품 -> 반려동물", fg.is_pet_item({"category": "반려/애완용품"}) is True)
    check("식품 -> 반려동물 아님", fg.is_pet_item({"category": "식품"}) is False)
    check("빈 카테고리 -> 반려동물 아님", fg.is_pet_item({}) is False)


def test_payload():
    print("[3] 저장 데이터 만들기")
    items = [fg.normalize_product(row, i) for i, row in enumerate(FAKE_RESPONSE["data"]) if isinstance(row, dict)]
    items = [item for item in items if item["price"] > 0]
    now = fg.now_kst()
    payload = fg.build_payload(items, now, limit=2)

    check("개수 제한 적용", payload["count"] == 2, payload["count"])
    check("할인율 높은 순 정렬", [i["discountRate"] for i in payload["items"]] == [75, 70],
          [i["discountRate"] for i in payload["items"]])
    check("최대 할인율", payload["summary"]["maxDiscount"] == 75)
    check("평균 할인율 반올림(0.5 올림)", payload["summary"]["avgDiscount"] == 73, payload["summary"])
    check("updatedAt 은 한국시간 표기", "+09:00" in payload["updatedAt"], payload["updatedAt"])
    check("샘플 플래그 해제", payload["isSample"] is False)

    required = {"id", "name", "price", "originalPrice", "discountRate", "image",
                "category", "isRocket", "isFreeShipping", "url"}
    check("사이트가 쓰는 필드 전부 있음", required.issubset(set(payload["items"][0].keys())))
    check("themes 기본은 빈 목록", payload["themes"] == [], payload.get("themes"))
    check("moreLinks 기본 키 2개(campaigns, goldbox)",
          set(payload["moreLinks"].keys()) == {"campaigns", "goldbox"}, payload.get("moreLinks"))
    check("moreLinks 기본값은 쿠팡 주소",
          payload["moreLinks"]["campaigns"] == "https://www.coupang.com/np/campaigns/82" and
          payload["moreLinks"]["goldbox"] == "https://www.coupang.com/np/goldbox", payload.get("moreLinks"))
    json.dumps(payload, ensure_ascii=False)  # 직렬화 가능한지

    # themes 를 넘기면 그대로 저장되고, moreLinks 도 넘긴 값을 쓴다
    themes = [{"id": "xmas", "title": "설레는 크리스마스 준비", "subtitle": "D-7",
               "keyword": "크리스마스 트리 장식", "items": items[:1]}]
    with_theme = fg.build_payload(items, now, limit=2, themes=themes,
                                  more_links={"campaigns": "https://link.coupang.com/a/c",
                                              "goldbox": "https://link.coupang.com/a/g"})
    check("themes 저장", len(with_theme["themes"]) == 1 and with_theme["themes"][0]["id"] == "xmas")
    check("moreLinks 넘긴 값 저장", with_theme["moreLinks"]["campaigns"] == "https://link.coupang.com/a/c" and
          with_theme["moreLinks"]["goldbox"] == "https://link.coupang.com/a/g")


def build_fake_api(gold_payload=None, pet_ok=True, search_fail_keywords=(), deeplink_fail=False,
                   deeplink_rows=None):
    """경로별로 응답하는 가짜 call_api. 호출 기록도 함께 돌려준다."""
    calls = []

    def fake_call_api(method, url_path, params=None, body=None, access_key="", secret_key=""):
        calls.append({"method": method, "path": url_path, "params": dict(params or {}), "body": body})
        if url_path == fg.GOLDBOX_PATH:
            return gold_payload if gold_payload is not None else FAKE_RESPONSE
        if url_path.startswith("/v2/providers/affiliate_open_api/apis/openapi/v1/products/bestcategories/"):
            cid = url_path.rsplit("/", 1)[-1]
            if cid == "1029" and not pet_ok:
                raise RuntimeError("HTTP 503 Service Unavailable")
            label = CATEGORY_LABELS.get(cid, cid)
            rows = [make_product(int(cid) * 1000 + i, price=5000 + i * 100, rate=20, cat=label)
                    for i in range(10)]
            if cid == "1029":
                # 카테고리명이 비어 오는 상품도 반려동물로 채워지는지 확인용
                rows.append(make_product(102999, price=4900, rate=20, cat=""))
            return {"rCode": "0", "rMessage": "", "data": rows}
        if url_path == fg.SEARCH_PATH:
            keyword = (params or {}).get("keyword", "")
            if keyword in search_fail_keywords:
                return {"rCode": "ERROR", "rMessage": "temporary error"}
            base = 70000 + abs(hash(keyword)) % 1000 * 10
            rows = [make_product(base + i, price=7000 + i * 100, rate=15, cat="기타") for i in range(8)]
            return {"rCode": "0", "rMessage": "", "data": {"productData": rows}}
        if url_path == fg.DEEPLINK_PATH:
            if deeplink_fail:
                raise RuntimeError("HTTP 503 Service Unavailable")
            urls = (body or {}).get("coupangUrls", [])
            if deeplink_rows is not None:
                return {"rCode": "0", "data": deeplink_rows}
            rows = [{"originalUrl": url, "shortenUrl": "https://link.coupang.com/a/short{}".format(i)}
                    for i, url in enumerate(urls)]
            return {"rCode": "0", "data": rows}
        raise RuntimeError("예상치 못한 경로: " + url_path)

    return fake_call_api, calls


def test_end_to_end():
    print("[4] 전체 실행 (가짜 API)")
    fake_call_api, calls = build_fake_api()

    original_call = fg.call_api
    original_out = fg.OUT_PATH
    original_retries = fg.RETRIES
    temp_dir = tempfile.mkdtemp()
    try:
        fg.call_api = fake_call_api
        fg.RETRIES = 1
        fg.OUT_PATH = os.path.join(temp_dir, "deals.json")
        os.environ["COUPANG_ACCESS_KEY"] = "test-access"
        os.environ["COUPANG_SECRET_KEY"] = "test-secret"
        os.environ.pop("COUPANG_SUB_ID", None)

        code = fg.run()
        check("정상 종료 코드 0", code == 0, code)
        check("파일 생성", os.path.isfile(fg.OUT_PATH))

        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved = json.load(handle)

        gets = [c for c in calls if c["method"] == "GET"]
        posts = [c for c in calls if c["method"] == "POST"]
        check("골드박스 1회 + 베스트셀러 6개(1029 포함) + 키워드 검색 6회",
              len(gets) == 13, [c["path"].rsplit("/", 1)[-1] for c in gets])
        check("베스트셀러에 반려동물용품(1029) 호출 포함",
              any(c["path"].endswith("/bestcategories/1029") for c in gets))
        check("딥링크 POST 는 1회만", len(posts) == 1, len(posts))
        check("총 API 호출 14회 이하(시간당 30회 한도 여유)", len(calls) <= 14, len(calls))

        check("저장된 상품 50개", saved["count"] == 50 and len(saved["items"]) == 50, saved["count"])
        check("반려동물 상품 4개 이상", fg.count_pet_items(saved["items"]) >= fg.PET_MIN_ITEMS,
              fg.count_pet_items(saved["items"]))
        check("반려동물 상품 카테고리 = '반려동물용품'",
              all(item["category"] == "반려동물용품" for item in saved["items"] if fg.is_pet_item(item)))
        check("상품 중복 없음", len(set(i["id"] for i in saved["items"])) == 50)

        # themes
        check("기획전 themes 6개", len(saved["themes"]) == 6, len(saved["themes"]))
        check("기획전 id 순서", [t["id"] for t in saved["themes"]] ==
              ["xmas", "gift", "heating", "drycare", "newyear", "fruit"], [t["id"] for t in saved["themes"]])
        check("기획전 제목/부제/키워드", saved["themes"][0]["title"] == "설레는 크리스마스 준비" and
              saved["themes"][0]["subtitle"] == "D-7" and saved["themes"][0]["keyword"] == "크리스마스 트리 장식" and
              saved["themes"][5]["keyword"] == "제철 과일 귤 딸기", saved["themes"][0])
        check("기획전마다 상품 6개(limit)", all(len(t["items"]) == 6 for t in saved["themes"]),
              [len(t["items"]) for t in saved["themes"]])
        search_calls = [c for c in gets if c["path"] == fg.SEARCH_PATH]
        check("키워드 검색 파라미터 limit=6, imageSize=512x512, keyword",
              all(c["params"].get("limit") == 6 and c["params"].get("imageSize") == "512x512" and
                  c["params"].get("keyword") for c in search_calls),
              search_calls[0]["params"] if search_calls else None)
        check("subId 없으면 검색 파라미터에 subId 없음", all("subId" not in c["params"] for c in search_calls))

        # deeplink / moreLinks
        check("딥링크 본문에 더보기 두 URL 포함",
              "https://www.coupang.com/np/campaigns/82" in posts[0]["body"]["coupangUrls"] and
              "https://www.coupang.com/np/goldbox" in posts[0]["body"]["coupangUrls"], posts[0]["body"])
        check("moreLinks.campaigns 단축 링크로 변환",
              saved["moreLinks"]["campaigns"].startswith("https://link.coupang.com/a/short"), saved["moreLinks"])
        check("moreLinks.goldbox 단축 링크로 변환",
              saved["moreLinks"]["goldbox"].startswith("https://link.coupang.com/a/short"), saved["moreLinks"])
        check("상품 링크도 단축 링크로 변환",
              all(i["url"].startswith("https://link.coupang.com/a/") for i in saved["items"]),
              saved["items"][0]["url"])
        check("새로 변환된 상품 링크는 short 링크",
              any(i["url"] == "https://link.coupang.com/a/short{}".format(
                  posts[0]["body"]["coupangUrls"].index("https://www.coupang.com/vp/products/8001"))
                  for i in saved["items"] if i["id"] == "8001"),
              [i["url"] for i in saved["items"] if i["id"] == "8001"])
        check("기획전 상품 링크도 단축 링크로 변환",
              all(i["url"].startswith("https://link.coupang.com/a/short")
                  for t in saved["themes"] for i in t["items"]))
        check("이미 제휴 링크인 8003 은 그대로", any(i["url"] == "https://link.coupang.com/a/abc"
                                               for i in saved["items"]),
              [i["url"] for i in saved["items"] if i["id"] == "8003"])
        check("임시 파일 남지 않음", not os.path.exists(fg.OUT_PATH + ".tmp"))

        # 키가없으면 파일을 건드리지 않고 코드 2
        before = open(fg.OUT_PATH, encoding="utf-8").read()
        del os.environ["COUPANG_ACCESS_KEY"]
        code_missing = fg.run()
        after = open(fg.OUT_PATH, encoding="utf-8").read()
        check("키가 없으면 코드 2", code_missing == 2, code_missing)
        check("키가 없으면 기존 파일 유지", before == after)

        # API 가 오류를 돌려주면 파일 유지 + 코드 1
        os.environ["COUPANG_ACCESS_KEY"] = "test-access"

        def failing_call_api(*args, **kwargs):
            return {"rCode": "ERROR", "rMessage": "invalid key"}

        fg.call_api = failing_call_api
        code_error = fg.run()
        check("API 오류면 코드 1", code_error == 1, code_error)
        check("API 오류면 기존 파일 유지", before == open(fg.OUT_PATH, encoding="utf-8").read())

        # 빈 응답도 파일을 지우지 않는다
        fg.call_api = lambda *a, **k: {"rCode": "0", "data": []}
        check("빈 응답이면 코드 1", fg.run() == 1)
        check("빈 응답이면 기존 파일 유지", before == open(fg.OUT_PATH, encoding="utf-8").read())
    finally:
        fg.call_api = original_call
        fg.OUT_PATH = original_out
        fg.RETRIES = original_retries


def test_sample_data():
    print("[5] 초기 data/deals.json 확인")
    path = os.path.join(fg.BASE_DIR, "data", "deals.json")
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    items = data["items"]
    check("샘플 상품 6~8개", 6 <= len(items) <= 8, len(items))
    check("개수 표기 일치", data["count"] == len(items))

    rates = [i["discountRate"] for i in items]
    check("할인율 순 정렬", rates == sorted(rates, reverse=True), rates)
    for item in items:
        check("필수 필드 " + item["id"],
              all(k in item for k in ("id", "name", "price", "originalPrice", "discountRate",
                                      "image", "category", "isRocket", "isFreeShipping", "url")))
        check("가격이 정가보다 낮음 " + item["id"], 0 < item["price"] < item["originalPrice"])

    max_rate = max(rates)
    avg_rate = int(round(sum(rates) / float(len(rates))))
    check("summary 최대값 일치", data["summary"]["maxDiscount"] == max_rate, data["summary"])
    check("summary 평균값 일치", data["summary"]["avgDiscount"] == avg_rate, data["summary"])


def test_bestseller_fill():
    print("[6] 베스트셀러 50개 보충 + 반려동물(1029) 최소 4개 보장")
    gold_payload = {
        "rCode": "0",
        "rMessage": "",
        "data": [make_product(100 + i, price=10000 + i * 100, rate=30, cat="식품") for i in range(20)],
    }
    calls = []

    def fake_call_api(method, url_path, params=None, body=None, access_key="", secret_key=""):
        calls.append((method, url_path, dict(params or {})))
        if url_path == fg.GOLDBOX_PATH:
            return gold_payload
        for cid in CATEGORY_LABELS:
            if url_path.endswith("/bestcategories/" + cid):
                rows = [
                    make_product(100, cat=CATEGORY_LABELS[cid]),  # 골드박스와 중복
                    make_product(101, cat=CATEGORY_LABELS[cid]),  # 골드박스와 중복
                ]
                rows += [make_product(int(cid) * 100 + i, price=5000 + i * 100, rate=20,
                                      cat=CATEGORY_LABELS[cid]) for i in range(6)]
                rows.append(make_product(int(cid) * 100 + 99, price=0, cat=CATEGORY_LABELS[cid]))  # 가격 없음
                return {"rCode": "0", "rMessage": "", "data": rows}
        raise RuntimeError("예상치 못한 경로: " + url_path)

    original_call = fg.call_api
    try:
        fg.call_api = fake_call_api
        items = [fg.normalize_product(row, i) for i, row in enumerate(gold_payload["data"])]
        added = fg.fill_with_bestsellers(items, "access", "secret", sub_id="sub-test", target=50)

        best_calls = [c for c in calls if "/bestcategories/" in c[1]]
        check("50개까지 보충", len(items) == 50 and added == 30, (len(items), added))
        check("카테고리 6회 호출(카테고리당 1회, 1029 포함)", len(best_calls) == 6, len(best_calls))
        check("호출 카테고리 순서에 1029 마지막",
              [c[1].rsplit("/", 1)[-1] for c in best_calls] ==
              ["1012", "1014", "1013", "1010", "1016", "1029"], [c[1] for c in best_calls])
        check("limit=20, imageSize=512x512 전달", all(
            c[2].get("limit") == 20 and c[2].get("imageSize") == "512x512" for c in best_calls),
              best_calls[0][2] if best_calls else None)
        check("subId 전달", all(c[2].get("subId") == "sub-test" for c in best_calls))
        check("GET 메서드 사용", all(c[0] == "GET" for c in best_calls))

        ids = [item["id"] for item in items]
        check("productId 중복 없음", len(ids) == len(set(ids)) == 50, (len(ids), len(set(ids))))
        check("반려동물 상품 4개 이상", fg.count_pet_items(items) >= 4, fg.count_pet_items(items))
        check("반려동물 상품이 먼저 4개 채워짐 (102900~102903)",
              ids[20:24] == ["102900", "102901", "102902", "102903"], ids[20:28])
        check("그다음 라운드 로빈(1라운드: 1012,1014,1013,1010,1016 + 남은 반려동물)",
              ids[24:30] == ["101200", "101400", "101300", "101000", "101600", "102904"], ids[24:30])
        check("가격 없는 상품 제외", all(item["price"] > 0 for item in items))
        check("보충 상품 링크 없으면 쿠팡 주소", all(item["url"] for item in items))
    finally:
        fg.call_api = original_call


def test_bestseller_pet_category_blank():
    print("[6-1] 1029 상품 카테고리명이 비어도 반려동물용품으로 채움")
    calls = []

    def fake_call_api(method, url_path, params=None, body=None, access_key="", secret_key=""):
        calls.append(url_path)
        if url_path.endswith("/bestcategories/1029"):
            return {"rCode": "0", "data": [
                make_product(9101, price=8000, rate=10, cat=""),
                make_product(9102, price=8100, rate=10, cat="생활용품"),
            ]}
        return {"rCode": "0", "data": []}

    original_call = fg.call_api
    try:
        fg.call_api = fake_call_api
        items = [fg.normalize_product(make_product(1, price=9000, rate=0, cat="식품"), 0)]
        added = fg.fill_with_bestsellers(items, "a", "s", target=10)
        pet_items = [i for i in items if fg.is_pet_item(i)]
        check("1029 응답은 카테고리가 비어도 반려동물로 보정", len(pet_items) == 2 and
              all(i["category"] == "반려동물용품" for i in pet_items), [i["category"] for i in items])
        check("보충 개수", added == 2, added)
    finally:
        fg.call_api = original_call


def test_bestseller_failure_and_skip():
    print("[7] 베스트셀러 실패해도 나머지로 보충")
    gold_payload = {
        "rCode": "0", "rMessage": "",
        "data": [make_product(100 + i, price=10000 + i * 100, rate=30, cat="식품") for i in range(20)],
    }
    calls = []

    def fake_call_api(method, url_path, params=None, body=None, access_key="", secret_key=""):
        calls.append((method, url_path, dict(params or {})))
        if url_path == fg.GOLDBOX_PATH:
            return gold_payload
        if url_path.endswith("/bestcategories/1013"):
            raise RuntimeError("HTTP 503 Service Unavailable")
        if url_path.endswith("/bestcategories/1012"):
            # rCode 오류로 돌아오는 카테고리도 건너뛴다
            return {"rCode": "ERROR", "rMessage": "temporary error"}
        for cid in ("1014", "1010", "1016", "1029"):
            if url_path.endswith("/bestcategories/" + cid):
                rows = [make_product(int(cid) * 100 + i, price=5000 + i * 100, rate=20,
                                     cat=CATEGORY_LABELS[cid]) for i in range(6)]
                return {"rCode": "0", "rMessage": "", "data": rows}
        if method == "POST":
            return {"rCode": "0", "data": []}
        raise RuntimeError("예상치 못한 경로: " + url_path)

    original_call = fg.call_api
    original_out = fg.OUT_PATH
    original_retries = fg.RETRIES
    temp_dir = tempfile.mkdtemp()
    try:
        fg.call_api = fake_call_api
        fg.OUT_PATH = os.path.join(temp_dir, "deals.json")
        fg.RETRIES = 1  # 재시도 대기로 테스트가 느려지지 않게
        os.environ["COUPANG_ACCESS_KEY"] = "test-access"
        os.environ["COUPANG_SECRET_KEY"] = "test-secret"
        os.environ.pop("COUPANG_SUB_ID", None)

        code = fg.run()
        check("일부 카테고리 실패해도 정상 종료 코드 0", code == 0, code)
        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved = json.load(handle)
        check("골드박스 20 + 성공한 4개 카테고리 24 = 44개 살림", saved["count"] == 44, saved["count"])
        check("실패해도 반려동물 4개 이상 보장", fg.count_pet_items(saved["items"]) >= 4,
              fg.count_pet_items(saved["items"]))
        best_calls = [c for c in calls if "/bestcategories/" in c[1]]
        best_cats = [c[1].rsplit("/", 1)[-1] for c in best_calls]
        check("카테고리 6개 모두 시도(최대 6회 이하)",
              len(best_calls) == 6 and sorted(best_cats) == ["1010", "1012", "1013", "1014", "1016", "1029"],
              best_cats)
        ids = [item["id"] for item in saved["items"]]
        check("저장 상품 중복 없음", len(ids) == len(set(ids)), len(ids))
    finally:
        fg.call_api = original_call
        fg.OUT_PATH = original_out
        fg.RETRIES = original_retries


def test_bestseller_call_count_rules():
    print("[8] 베스트셀러 최소 호출 / 골드박스에 반려동물이 이미 있을 때 생략")
    calls = []
    original_call = fg.call_api
    original_out = fg.OUT_PATH
    temp_dir = tempfile.mkdtemp()
    try:
        os.environ["COUPANG_ACCESS_KEY"] = "test-access"
        os.environ["COUPANG_SECRET_KEY"] = "test-secret"
        os.environ.pop("COUPANG_SUB_ID", None)

        # 1) 골드박스가 50개이고 반려동물도 4개 이상이면 베스트셀러 호출 없음
        enough = {"rCode": "0", "data": [
            make_product(200 + i, price=9000 + i * 10, rate=10,
                         cat="반려동물용품" if i < 4 else "식품") for i in range(50)]}
        calls.clear()

        def fake_enough(method, url_path, params=None, body=None, access_key="", secret_key=""):
            calls.append((method, url_path))
            if url_path == fg.GOLDBOX_PATH:
                return enough
            return {"rCode": "0", "data": []}

        fg.call_api = fake_enough
        fg.OUT_PATH = os.path.join(temp_dir, "enough.json")
        check("골드박스 50개 + 반려동물 4개면 저장 성공", fg.run() == 0)
        best_calls = [c for c in calls if "/bestcategories/" in c[1]]
        check("베스트셀러 0회 호출", len(best_calls) == 0, len(best_calls))
        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved = json.load(handle)
        check("50개 저장됨", saved["count"] == 50)
        check("반려동물 4개 유지", fg.count_pet_items(saved["items"]) == 4, fg.count_pet_items(saved["items"]))

        # 2) 골드박스 50개지만 반려동물이 없으면 1029 한 곳만 호출해 4개를 guarantees
        no_pet = {"rCode": "0", "data": [
            make_product(500 + i, price=9000 + i * 10, rate=10, cat="식품") for i in range(50)]}
        calls.clear()

        def fake_no_pet(method, url_path, params=None, body=None, access_key="", secret_key=""):
            calls.append((method, url_path))
            if url_path == fg.GOLDBOX_PATH:
                return no_pet
            if url_path.endswith("/bestcategories/1029"):
                return {"rCode": "0", "data": [
                    make_product(6000 + i, price=5000 + i * 10, rate=5, cat="반려동물용품") for i in range(10)]}
            return {"rCode": "0", "data": []}

        fg.call_api = fake_no_pet
        fg.OUT_PATH = os.path.join(temp_dir, "nopet.json")
        check("골드박스에 반려동물이 없어도 저장 성공", fg.run() == 0)
        best_calls = [c for c in calls if "/bestcategories/" in c[1]]
        check("1029 한 곳만 1회 호출", len(best_calls) == 1 and best_calls[0][1].endswith("/1029"),
              [c[1] for c in best_calls])
        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved = json.load(handle)
        check("저장 50개 유지", saved["count"] == 50, saved["count"])
        check("반려동물 4개 확보(뒤에서 끌어올림)", fg.count_pet_items(saved["items"]) == 4,
              fg.count_pet_items(saved["items"]))
        check("반려동물 보장 후에도 할인율 순 정렬",
              [i["discountRate"] for i in saved["items"]] == sorted(
                  [i["discountRate"] for i in saved["items"]], reverse=True),
              [i["discountRate"] for i in saved["items"]])

        # 3) 골드박스 48개 + 부족분 적을 때: 1012 한 번 + 반려동물 보장용 1029 한 번 = 2회
        short = {"rCode": "0", "data": [make_product(300 + i, price=9000 + i * 10, rate=10, cat="식품")
                                        for i in range(48)]}
        calls.clear()

        def fake_short(method, url_path, params=None, body=None, access_key="", secret_key=""):
            calls.append((method, url_path))
            if url_path == fg.GOLDBOX_PATH:
                return short
            if url_path.endswith("/bestcategories/1012"):
                return {"rCode": "0", "data": [make_product(4000 + i, price=4000 + i * 10, rate=10, cat="식품")
                                               for i in range(20)]}
            if url_path.endswith("/bestcategories/1029"):
                return {"rCode": "0", "data": [make_product(4100 + i, price=4500 + i * 10, rate=10,
                                                            cat="반려동물용품") for i in range(10)]}
            return {"rCode": "0", "data": []}

        fg.call_api = fake_short
        fg.OUT_PATH = os.path.join(temp_dir, "short.json")
        check("48개에서 50개로 보충", fg.run() == 0)
        best_calls = [c for c in calls if "/bestcategories/" in c[1]]
        check("부족분이 적어도 1012 + 1029 2회만 호출",
              len(best_calls) == 2 and best_calls[0][1].endswith("/1012") and best_calls[1][1].endswith("/1029"),
              [c[1] for c in best_calls])
        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved = json.load(handle)
        check("최대 50개까지만 저장", saved["count"] == 50, saved["count"])
        check("반려동물 4개 이상 포함", fg.count_pet_items(saved["items"]) >= 4, fg.count_pet_items(saved["items"]))
    finally:
        fg.call_api = original_call
        fg.OUT_PATH = original_out


def test_themes():
    print("[9] 기획전 6개 키워드 검색 (성공 / 일부 실패 / 전체 실패)")
    calls = []
    original_call = fg.call_api
    try:
        def fake_ok(method, url_path, params=None, body=None, access_key="", secret_key=""):
            calls.append((method, url_path, dict(params or {})))
            if url_path == fg.SEARCH_PATH:
                keyword = params.get("keyword", "")
                rows = [make_product(90000 + abs(hash(keyword)) % 1000 * 10 + i,
                                     price=8000 + i * 100, rate=15, cat="식품") for i in range(8)]
                return {"rCode": "0", "data": {"productData": rows}}
            raise RuntimeError("예상치 못한 경로: " + url_path)

        fg.call_api = fake_ok
        themes = fg.fetch_themes("access", "secret", sub_id="sub-1")
        check("기획전 6개 모두 수집", len(themes) == 6, len(themes))
        check("기획전 id 순서", [t["id"] for t in themes] ==
              ["xmas", "gift", "heating", "drycare", "newyear", "fruit"], [t["id"] for t in themes])
        check("기획전 필드(id, title, subtitle, keyword, items)",
              all(set(("id", "title", "subtitle", "keyword", "items")).issubset(set(t.keys())) for t in themes))
        check("기획전 키워드 6종",
              [t["keyword"] for t in themes] == ["크리스마스 트리 장식", "연말 선물세트", "전기요 온풍기 난방",
                                               "가습기 핸드크림 보습", "2027 다이어리 달력", "제철 과일 귤 딸기"],
              [t["keyword"] for t in themes])
        check("부제 6종", [t["subtitle"] for t in themes] == ["D-7", "송년 선물", "겨울 내내", "겨울 보습",
                                                           "새해 맞이", "지금 제철"],
              [t["subtitle"] for t in themes])
        check("기획전마다 limit=6 개 상품", all(len(t["items"]) == 6 for t in themes),
              [len(t["items"]) for t in themes])
        check("키워드 검색 API 파라미터", all(
            c[2].get("limit") == 6 and c[2].get("imageSize") == "512x512" and c[2].get("subId") == "sub-1"
            for c in calls), calls[0][2] if calls else None)
        check("검색은 GET /products/search", all(c[0] == "GET" and c[1] == fg.SEARCH_PATH for c in calls))

        # 일부 기획전 실패 -> 나머지 5개는 저장
        calls.clear()

        def fake_partial(method, url_path, params=None, body=None, access_key="", secret_key=""):
            calls.append((method, url_path, dict(params or {})))
            if params.get("keyword") == "연말 선물세트":
                return {"rCode": "ERROR", "rMessage": "temporary error"}
            if params.get("keyword") == "제철 과일 귤 딸기":
                raise RuntimeError("HTTP 503 Service Unavailable")
            rows = [make_product(91000 + abs(hash(params.get("keyword", ""))) % 1000 * 10 + i,
                                 price=8000 + i * 100, rate=15, cat="식품") for i in range(4)]
            return {"rCode": "0", "data": {"productData": rows}}

        fg.RETRIES = 1
        fg.call_api = fake_partial
        themes2 = fg.fetch_themes("access", "secret")
        check("일부 실패해도 나머지 4개 반환", [t["id"] for t in themes2] == ["xmas", "heating", "drycare", "newyear"],
              [t["id"] for t in themes2])
        check("실패해도 6회 모두 시도", len(calls) == 6, len(calls))
        check("상품 없는 기획전도 상품 4개만 담음", all(len(t["items"]) == 4 for t in themes2))

        # 전체 실패 -> 빈 목록 (items 저장은 별도로 계속)
        def fake_all_fail(method, url_path, params=None, body=None, access_key="", secret_key=""):
            raise RuntimeError("HTTP 503 Service Unavailable")

        fg.call_api = fake_all_fail
        themes3 = fg.fetch_themes("access", "secret")
        check("전체 실패 시 빈 목록", themes3 == [], themes3)

        # 검색 결과가 0개인 기획전은 건너뜀
        def fake_empty(method, url_path, params=None, body=None, access_key="", secret_key=""):
            return {"rCode": "0", "data": {"productData": []}}

        fg.call_api = fake_empty
        check("검색 결과 0개면 빈 목록", fg.fetch_themes("access", "secret") == [])
    finally:
        fg.call_api = original_call
        fg.RETRIES = 3


def test_more_links_and_fallback():
    print("[10] moreLinks 딥링크 변환 / 실패 시 폴백")
    original_call = fg.call_api
    original_out = fg.OUT_PATH
    original_retries = fg.RETRIES
    temp_dir = tempfile.mkdtemp()
    try:
        os.environ["COUPANG_ACCESS_KEY"] = "test-access"
        os.environ["COUPANG_SECRET_KEY"] = "test-secret"
        os.environ["COUPANG_SUB_ID"] = "sub-more"
        fg.RETRIES = 1

        # 1) 딥링크 성공: 더보기 두 링크와 상품 링크가 shortenUrl 로 바뀐다
        fake_call, calls = build_fake_api()
        fg.call_api = fake_call
        fg.OUT_PATH = os.path.join(temp_dir, "ok.json")
        check("딥링크 성공 실행 코드 0", fg.run() == 0)
        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved = json.load(handle)
        post = [c for c in calls if c["method"] == "POST"][0]
        check("Deeplink body coupangUrls 에 campaigns/82, goldbox 포함",
              "https://www.coupang.com/np/campaigns/82" in post["body"]["coupangUrls"] and
              "https://www.coupang.com/np/goldbox" in post["body"]["coupangUrls"], post["body"]["coupangUrls"])
        check("Deeplink body 에 subId 전달", post["body"].get("subId") == "sub-more", post["body"].get("subId"))
        check("moreLinks 가 shortenUrl 로 저장",
              saved["moreLinks"]["campaigns"] == "https://link.coupang.com/a/short{}".format(
                  post["body"]["coupangUrls"].index("https://www.coupang.com/np/campaigns/82")) or
              saved["moreLinks"]["campaigns"].startswith("https://link.coupang.com/a/short"),
              saved["moreLinks"])
        check("moreLinks 값은 서로 다름(각각 단축 링크)",
              saved["moreLinks"]["campaigns"] != saved["moreLinks"]["goldbox"], saved["moreLinks"])

        # 2) 딥링크 실패: 원래 링크로 폴백, items 저장은 그대로
        fake_fail, calls2 = build_fake_api(deeplink_fail=True)
        fg.call_api = fake_fail
        fg.OUT_PATH = os.path.join(temp_dir, "fail.json")
        check("딥링크 실패해도 실행 코드 0", fg.run() == 0)
        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved2 = json.load(handle)
        check("딥링크 실패 시 items 50개 그대로 저장", saved2["count"] == 50, saved2["count"])
        check("딥링크 실패 시 기획전 6개 그대로 저장", len(saved2["themes"]) == 6, len(saved2["themes"]))
        check("moreLinks.campaigns 폴백 = 원래 주소",
              saved2["moreLinks"]["campaigns"] == "https://www.coupang.com/np/campaigns/82", saved2["moreLinks"])
        check("moreLinks.goldbox 폴백 = 원래 주소",
              saved2["moreLinks"]["goldbox"] == "https://www.coupang.com/np/goldbox", saved2["moreLinks"])
        check("딥링크 실패 시 상품 링크는 원래 링크 유지",
              any(i["url"].startswith("https://www.coupang.com/vp/products/") for i in saved2["items"]))
        check("딥링크 실패에도 반려동물 4개 이상", fg.count_pet_items(saved2["items"]) >= 4)

        # 3) 딥링크가 일부 URL 만 돌려줘도 나머지는 원래 링크 유지
        partial_rows = [{"originalUrl": "https://www.coupang.com/np/campaigns/82",
                         "shortenUrl": "https://link.coupang.com/a/only-campaigns"}]
        fake_partial, calls3 = build_fake_api(deeplink_rows=partial_rows)
        fg.call_api = fake_partial
        fg.OUT_PATH = os.path.join(temp_dir, "partial.json")
        check("부분 응답이어도 실행 코드 0", fg.run() == 0)
        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved3 = json.load(handle)
        check("부분 응답: campaigns 만 단축 링크",
              saved3["moreLinks"]["campaigns"] == "https://link.coupang.com/a/only-campaigns" and
              saved3["moreLinks"]["goldbox"] == "https://www.coupang.com/np/goldbox", saved3["moreLinks"])
        check("부분 응답: items 50개", saved3["count"] == 50)
    finally:
        fg.call_api = original_call
        fg.OUT_PATH = original_out
        fg.RETRIES = original_retries
        os.environ.pop("COUPANG_SUB_ID", None)


def test_payload_pet_quota():
    print("[11] build_payload 반려동물 최소 개수 쿼터")
    now = fg.now_kst()
    gold = [fg.normalize_product(make_product(1000 + i, price=9000 + i * 10, rate=30, cat="식품"), i)
            for i in range(50)]
    pets = [fg.normalize_product(make_product(2000 + i, price=4000 + i * 10, rate=0, cat="반려동물용품"), i)
            for i in range(5)]
    payload = fg.build_payload(gold + pets, now, limit=50)
    check("50개 유지", payload["count"] == 50, payload["count"])
    check("반려동물 4개 쿼터로 포함", fg.count_pet_items(payload["items"]) == 4,
          fg.count_pet_items(payload["items"]))
    check("할인율 0인 반려동물도 끌어올림", all(i["discountRate"] == 0 for i in payload["items"] if fg.is_pet_item(i)))
    check("반려동물이 아니면 우선순위 낮은 것부터 4개 빠짐",
          len([i for i in payload["items"] if not fg.is_pet_item(i)]) == 46)
    check("할인율 순 정렬 유지", [i["discountRate"] for i in payload["items"]] ==
          sorted([i["discountRate"] for i in payload["items"]], reverse=True))

    # 반려동물이 2개뿐이면 있는 만큼만
    payload2 = fg.build_payload(gold + pets[:2], now, limit=50)
    check("반려동물이 부족하면 있는 만큼(2개)만", fg.count_pet_items(payload2["items"]) == 2 and
          payload2["count"] == 50, (fg.count_pet_items(payload2["items"]), payload2["count"]))

    # limit 이 쿼터보다 작으면 쿼터를 억지로 채우지 않음
    payload3 = fg.build_payload(gold[:10] + pets, now, limit=2)
    check("limit 이 작으면 개수 제한 우선", payload3["count"] == 2, payload3["count"])

    # 이미 들어 있는 반려동물은 그대로 두고 모자란 만큼만 보충
    gold_with_pet = gold[:49] + [pets[0]]
    payload4 = fg.build_payload(gold_with_pet + pets[1:], now, limit=50)
    check("이미 1개 있으면 3개만 보충해 총 4개", fg.count_pet_items(payload4["items"]) == 4 and
          payload4["count"] == 50, (fg.count_pet_items(payload4["items"]), payload4["count"]))


def test_call_budget():
    print("[12] 1회 실행 API 호출 예산 (시간당 30회 한도)")
    fake_call, calls = build_fake_api()
    original_call = fg.call_api
    original_out = fg.OUT_PATH
    original_retries = fg.RETRIES
    temp_dir = tempfile.mkdtemp()
    try:
        fg.call_api = fake_call
        fg.RETRIES = 1
        fg.OUT_PATH = os.path.join(temp_dir, "budget.json")
        os.environ["COUPANG_ACCESS_KEY"] = "test-access"
        os.environ["COUPANG_SECRET_KEY"] = "test-secret"
        os.environ.pop("COUPANG_SUB_ID", None)
        check("실행 성공", fg.run() == 0)
        g = sum(1 for c in calls if c["method"] == "GET")
        p = sum(1 for c in calls if c["method"] == "POST")
        check("정상 1회 = GET 13 + POST 1 = 14회 이하", g == 13 and p == 1 and g + p <= 14, (g, p))
        check("하루 2회(07:10, 07:40) 합쳐도 28회로 30회 미만", (g + p) * 2 < 30, (g + p) * 2)

        # 상수 확인: 카테고리 6개(1029 포함), 기획전 6개
        check("BESTSELLER_CATEGORIES 6개 + 1029 포함",
              len(fg.BESTSELLER_CATEGORIES) == 6 and "1029" in [c[0] for c in fg.BESTSELLER_CATEGORIES])
        check("MAX_BESTSELLER_CALLS = 6", fg.MAX_BESTSELLER_CALLS == 6)
        check("THEMES 6개", len(fg.THEMES) == 6 and [t["id"] for t in fg.THEMES] ==
              ["xmas", "gift", "heating", "drycare", "newyear", "fruit"])
        check("PET_MIN_ITEMS = 4", fg.PET_MIN_ITEMS == 4)
        check("MORE_LINKS 두 URL", fg.MORE_LINKS == {
            "campaigns": "https://www.coupang.com/np/campaigns/82",
            "goldbox": "https://www.coupang.com/np/goldbox",
        }, fg.MORE_LINKS)
    finally:
        fg.call_api = original_call
        fg.OUT_PATH = original_out
        fg.RETRIES = original_retries


if __name__ == "__main__":
    for suite in (test_signature, test_normalize, test_payload, test_end_to_end, test_sample_data,
                  test_bestseller_fill, test_bestseller_pet_category_blank, test_bestseller_failure_and_skip,
                  test_bestseller_call_count_rules, test_themes, test_more_links_and_fallback,
                  test_payload_pet_quota, test_call_budget):
        suite()
    print("")
    print("결과: {}개 통과, {}개 실패".format(passed, failed))
    sys.exit(1 if failed else 0)
