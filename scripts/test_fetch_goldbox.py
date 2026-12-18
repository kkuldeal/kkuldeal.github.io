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
    json.dumps(payload, ensure_ascii=False)  # 직렬화 가능한지


def test_end_to_end():
    print("[4] 전체 실행 (가짜 API)")
    calls = {"get": 0, "post": 0}

    def fake_call_api(method, url_path, params=None, body=None, access_key="", secret_key=""):
        if method == "GET":
            calls["get"] += 1
            return FAKE_RESPONSE
        calls["post"] += 1
        return FAKE_DEEPLINK

    original_call = fg.call_api
    original_out = fg.OUT_PATH
    temp_dir = tempfile.mkdtemp()
    try:
        fg.call_api = fake_call_api
        fg.OUT_PATH = os.path.join(temp_dir, "deals.json")
        os.environ["COUPANG_ACCESS_KEY"] = "test-access"
        os.environ["COUPANG_SECRET_KEY"] = "test-secret"

        code = fg.run()
        check("정상 종료 코드 0", code == 0, code)
        check("파일 생성", os.path.isfile(fg.OUT_PATH))
        check("딥링크 변환 호출됨", calls["post"] == 1, calls)

        with open(fg.OUT_PATH, encoding="utf-8") as handle:
            saved = json.load(handle)

        check("저장된 상품 3개", saved["count"] == 3, saved["count"])
        check("딥링크로 바뀐 링크 저장", any(i["url"] == "https://link.coupang.com/a/converted1" for i in saved["items"]),
              [i["url"] for i in saved["items"]])
        check("링크 없던 상품은 골드박스 주소", any(i["url"] == "https://www.coupang.com/np/goldbox" for i in saved["items"]))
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


if __name__ == "__main__":
    for suite in (test_signature, test_normalize, test_payload, test_end_to_end, test_sample_data):
        suite()
    print("")
    print("결과: {}개 통과, {}개 실패".format(passed, failed))
    sys.exit(1 if failed else 0)
