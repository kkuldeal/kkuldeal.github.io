#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡 파트너스 골드박스 특가를 받아 data/deals.json 으로 저장합니다.

- 외부 패키지 없이 파이썬 표준 라이브러리만 사용합니다.
- 인증: 쿠팡 파트너스 Open API 의 HMAC-SHA256 (CEA) 서명
- 실행: python scripts/fetch_goldbox.py
- 필요한 환경변수: COUPANG_ACCESS_KEY, COUPANG_SECRET_KEY
  (선택) COUPANG_SUB_ID    : 파트너스 링크에 붙일 추적용 subId (등록된 채널만)
  (선택) COUPANG_IMAGE_SIZE : 상품 이미지 크기, 기본 300x300 (예: 512x512)
  (선택) GOLDBOX_LIMIT     : 저장할 최대 상품 수, 기본 50

사용 예:
  python scripts/fetch_goldbox.py            # 실제 호출 후 data/deals.json 갱신
  python scripts/fetch_goldbox.py --dry-run  # 파일을 쓰지 않고 결과만 화면에 출력
"""

import gzip
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API_HOST = "https://api-gateway.coupang.com"
GOLDBOX_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/goldbox"
DEEPLINK_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/deeplink"

KST = timezone(timedelta(hours=9))

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(BASE_DIR, "data", "deals.json")

MAX_ITEMS = 50
TIMEOUT = 20
RETRIES = 3


# ---------------------------------------------------------------------------
# 작은 도우미
# ---------------------------------------------------------------------------

def log(message):
    """사람이 읽기 좋은 로그. GitHub Actions 에서는 그대로 출력창에 보입니다."""
    print(message, flush=True)


def warn(message):
    """GitHub Actions 화면에 노란 경고로 표시됩니다(일반 환경에서는 그냥 글자)."""
    print("::warning::" + message, flush=True)


def fail(message):
    """GitHub Actions 화면에 빨간 오류로 표시됩니다."""
    print("::error::" + message, flush=True)
    log("실패: " + message)


def to_int(value, default=0):
    """'12,900' 같은 문자열도 숫자로 바꿔 줍니다."""
    if value is None:
        return default
    if isinstance(value, bool):
        return default
    try:
        if isinstance(value, str):
            value = value.replace(",", "").strip()
        return int(round_half_up(float(value)))
    except (TypeError, ValueError):
        return default


def round_half_up(number):
    """자바스크립트 Math.round 와 같은 반올림(0.5 는 올림)."""
    return int(number + 0.5) if number >= 0 else -int(-number + 0.5)


def to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("y", "yes", "true", "1")
    return bool(value)


def now_kst():
    return datetime.now(KST)


def iso_kst(moment):
    return moment.isoformat(timespec="seconds")


def label_kst(moment):
    return "{}년 {}월 {}일 {:02d}:{:02d} 갱신".format(
        moment.year, moment.month, moment.day, moment.hour, moment.minute
    )


# ---------------------------------------------------------------------------
# 서명과 요청
# ---------------------------------------------------------------------------

def build_authorization(method, url_path, query, access_key, secret_key, signed_date=None):
    """쿠팡 파트너스 Open API 의 CEA(HmacSHA256) Authorization 헤더 값을 만듭니다.

    서명 대상 문자열 = signed-date + method + path + query
    (query 에는 '?' 를 붙이지 않습니다. 공식 예제와 같은 규칙입니다.)
    """
    if signed_date is None:
        signed_date = time.strftime("%y%m%dT%H%M%SZ", time.gmtime())

    message = signed_date + method + url_path + (query or "")
    digest = hmac.new(
        secret_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    return "CEA algorithm=HmacSHA256, access-key={}, signed-date={}, signature={}".format(
        access_key, signed_date, digest
    )


def _decode_body(raw, headers):
    if headers and headers.get("Content-Encoding", "").lower() == "gzip":
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
    return raw.decode("utf-8", errors="replace")


def call_api(method, url_path, params=None, body=None, access_key="", secret_key=""):
    """서명해서 API 를 호출하고 JSON(dict) 을 돌려줍니다. 실패하면 예외를 던집니다."""
    query = urllib.parse.urlencode(params or {}, safe="")
    url = API_HOST + url_path + (("?" + query) if query else "")

    data = None
    headers = {
        "Authorization": build_authorization(method, url_path, query, access_key, secret_key),
        "Accept": "application/json",
        "User-Agent": "kkuldeal/1.0 (github actions)",
    }
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json;charset=UTF-8"

    request = urllib.request.Request(url, data=data, headers=headers, method=method)

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read()
            text = _decode_body(raw, response.headers)
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            detail = _decode_body(error.read(), error.headers)
        except Exception:  # noqa: BLE001  (본문을 못 읽어도 아래 메시지로 안내)
            detail = ""
        raise RuntimeError(
            "HTTP {} {} / {} {}".format(error.code, error.reason, url, detail[:400])
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError("연결 실패 {} / {}".format(url, error.reason)) from error

    try:
        return json.loads(text)
    except ValueError as error:
        raise RuntimeError("응답을 해석할 수 없습니다: " + text[:300]) from error


def call_api_with_retry(method, url_path, params=None, body=None,
                        access_key="", secret_key=""):
    last_error = None
    for attempt in range(1, RETRIES + 1):
        try:
            return call_api(method, url_path, params=params, body=body,
                            access_key=access_key, secret_key=secret_key)
        except RuntimeError as error:
            last_error = error
            message = str(error)
            log("  · {}번째 시도 실패: {}".format(attempt, message[:200]))
            # 서명/키 문제는 다시 시도해도 같으므로 바로 멈춥니다.
            if message.startswith("HTTP 401") or message.startswith("HTTP 403"):
                break
            if attempt < RETRIES:
                time.sleep(3 * attempt)
    raise RuntimeError(str(last_error))


# ---------------------------------------------------------------------------
# 응답 정리
# ---------------------------------------------------------------------------

def _extract_items(payload):
    """응답에서 상품 목록만 꺼냅니다(형식이 조금씩 달라도 견디게).

    골드박스는 data 가 배열로 오고, 상품 검색은 data.productData 로 옵니다.
    """
    data = payload.get("data")
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("productData", "products", "content", "items", "list"):
            if isinstance(data.get(key), list):
                return data[key]
    for key in ("productData", "products", "content", "items", "list"):
        if isinstance(payload.get(key), list):
            return payload[key]
    return []


def normalize_product(raw, index=0):
    """쿠팡 응답 한 건을 사이트가 쓰는 형태로 바꿉니다."""
    price = to_int(raw.get("productPrice", raw.get("price")), 0)
    original = to_int(raw.get("basePrice", raw.get("originalPrice")), 0)
    rate = to_int(raw.get("discountRate", raw.get("discount_rate")), 0)

    if rate <= 0 and original > price > 0:
        rate = round_half_up((1 - price / float(original)) * 100)
    if rate > 0 and (original <= price) and price > 0:
        original = round_half_up(price / (1 - rate / 100.0))
    if rate < 0:
        rate = 0
    if rate > 99:
        rate = 99

    name = (raw.get("productName") or raw.get("name") or "").strip()
    category = (raw.get("categoryName") or raw.get("category") or "").strip()
    if not category:
        category = "기타"

    url = (raw.get("productUrl") or raw.get("url") or "").strip()
    image = (raw.get("productImage") or raw.get("image") or "").strip()

    # https 사이트에서 http 이미지는 차단(혼합 콘텐츠)되므로 주소를 올려 준다.
    if image.startswith("http://"):
        image = "https://" + image[len("http://"):]
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]

    product_id = raw.get("productId", raw.get("id", index))
    if product_id in (None, ""):
        product_id = index

    return {
        "id": str(product_id),
        "name": name[:180] if name else "상품명 없음",
        "price": price,
        "originalPrice": original if original > price else price,
        "discountRate": rate,
        "image": image,
        "category": category[:40],
        "isRocket": to_bool(raw.get("isRocket")),
        "isFreeShipping": to_bool(raw.get("isFreeShipping")),
        "url": url,
    }


def is_partner_link(url):
    """이미 파트너스(제휴) 링크인지 확인합니다."""
    if not url:
        return False
    host = urllib.parse.urlparse(url).netloc.lower()
    return host.endswith("link.coupang.com") or "coupa.ng" in host


def convert_to_deeplinks(items, access_key, secret_key, sub_id=""):
    """제휴 링크가 아닌 상품 URL 을 파트너스 딥링크로 바꿉니다(실패해도 계속 진행)."""
    pending = [item["url"] for item in items if item["url"] and not is_partner_link(item["url"])]
    pending = list(dict.fromkeys(pending))[:100]  # 중복 제거, 한 번에 최대 100개
    if not pending:
        return 0

    body = {"coupangUrls": pending}
    if sub_id:
        body["subId"] = sub_id

    try:
        payload = call_api_with_retry(
            "POST", DEEPLINK_PATH, body=body,
            access_key=access_key, secret_key=secret_key,
        )
    except RuntimeError as error:
        warn("딥링크 변환을 건너뜁니다(원래 링크를 그대로 사용): " + str(error)[:200])
        return 0

    mapping = {}
    for row in _extract_items(payload):
        if not isinstance(row, dict):
            continue
        origin = row.get("originalUrl") or row.get("original_url")
        short = row.get("shortenUrl") or row.get("shorten_url") or row.get("landingUrl")
        if origin and short:
            mapping[origin] = short

    changed = 0
    for item in items:
        if item["url"] in mapping:
            item["url"] = mapping[item["url"]]
            changed += 1
    return changed


def build_payload(items, now, limit=MAX_ITEMS):
    items.sort(key=lambda item: (-item["discountRate"], item["price"]))
    items = items[:max(1, limit)]

    rates = [item["discountRate"] for item in items]
    max_rate = max(rates) if rates else 0
    summary = {
        "maxDiscount": max_rate,
        "avgDiscount": round_half_up(sum(rates) / len(rates)) if rates else 0,
        "productCount": len(items),
        "discountAvailable": max_rate > 0,
    }

    return {
        "site": "꿀딜 · 오늘의 특가",
        "source": "coupang_partners_goldbox",
        "sourceLabel": "쿠팡 골드박스",
        "updatedAt": iso_kst(now),
        "updatedLabel": label_kst(now),
        "isSample": False,
        "count": len(items),
        "summary": summary,
        "items": items,
    }


# ---------------------------------------------------------------------------
# 저장
# ---------------------------------------------------------------------------

def save_payload(payload):
    directory = os.path.dirname(OUT_PATH)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory, exist_ok=True)

    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    temp_path = OUT_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(temp_path, OUT_PATH)
    log("저장 완료: {} ({}개 상품)".format(OUT_PATH, payload["count"]))


def read_existing_count():
    try:
        with open(OUT_PATH, "r", encoding="utf-8") as handle:
            existing = json.load(handle)
        return to_int(existing.get("count"), 0)
    except (OSError, ValueError):
        return -1


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def run(dry_run=False, limit=MAX_ITEMS):
    access_key = os.environ.get("COUPANG_ACCESS_KEY", "").strip()
    secret_key = os.environ.get("COUPANG_SECRET_KEY", "").strip()
    sub_id = os.environ.get("COUPANG_SUB_ID", "").strip()

    if not access_key or not secret_key:
        fail(
            "COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 가 설정되지 않았습니다. "
            "GitHub 저장소 Settings → Secrets and variables → Actions 에 두 값을 등록해 주세요."
        )
        return 2

    log("쿠팡 파트너스 골드박스 API 를 호출합니다…")
    params = {}
    if sub_id:
        params["subId"] = sub_id
    image_size = os.environ.get("COUPANG_IMAGE_SIZE", "300x300").strip()
    if image_size:
        params["imageSize"] = image_size

    try:
        payload = call_api_with_retry(
            "GET", GOLDBOX_PATH, params=params,
            access_key=access_key, secret_key=secret_key,
        )
    except RuntimeError as error:
        message = str(error)
        if message.startswith("HTTP 401") or message.startswith("HTTP 403"):
            fail(
                "인증에 실패했습니다. Access Key / Secret Key 값이 정확한지, "
                "쿠팡 파트너스에서 발급한 키인지 확인해 주세요. 기존 data/deals.json 은 그대로 둡니다. / "
                + message[:300]
            )
        else:
            fail("골드박스 API 호출에 실패했습니다. 기존 data/deals.json 은 그대로 둡니다. / " + message[:300])
        return 1

    code = str(payload.get("rCode", payload.get("code", "0")))
    if code not in ("0", "", "None"):
        message = payload.get("rMessage") or payload.get("message") or ""
        fail("API 가 오류를 돌려줬습니다 (rCode={}): {}".format(code, str(message)[:300]))
        return 1

    raw_items = _extract_items(payload)
    log("응답 상품 수: {}개".format(len(raw_items)))
    if not raw_items:
        fail(
            "골드박스 응답에 상품이 없습니다. 잠시 뒤 다시 실행해 보세요. "
            "기존 data/deals.json 은 그대로 둡니다."
        )
        return 1

    items = []
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            continue
        item = normalize_product(raw, index)
        if item["price"] <= 0:
            continue
        if not item["url"]:
            item["url"] = "https://www.coupang.com/np/goldbox"
        items.append(item)

    if not items:
        fail("쓸 수 있는 상품이 없습니다(가격 정보 없음). 기존 파일은 그대로 둡니다.")
        return 1

    before = len(items)
    converted = convert_to_deeplinks(items, access_key, secret_key, sub_id)
    if converted:
        log("딥링크로 바꾼 상품: {}개".format(converted))

    now = now_kst()
    result = build_payload(items, now, limit=limit)

    old_count = read_existing_count()
    log("정리 결과: {}개 → 상위 {}개 저장 예정 (이전 파일: {})".format(
        before, result["count"], (str(old_count) + "개") if old_count >= 0 else "없음"))
    log("요약: 최대 할인 {}% · 평균 {}%".format(
        result["summary"]["maxDiscount"], result["summary"]["avgDiscount"]))
    if not result["summary"]["discountAvailable"]:
        warn(
            "쿠팡 응답에 할인율(discountRate)이 없어 가격 중심으로 저장했습니다. "
            "사이트는 자동으로 '최저가·평균가' 표시와 '추천 순' 정렬로 바꿔서 보여 줍니다."
        )

    if dry_run:
        log("--dry-run 이므로 파일을 쓰지 않습니다. 결과 일부:")
        preview = dict(result)
        preview["items"] = result["items"][:3]
        print(json.dumps(preview, ensure_ascii=False, indent=2), flush=True)
        return 0

    save_payload(result)
    return 0


def main(argv):
    dry_run = "--dry-run" in argv
    limit = to_int(os.environ.get("GOLDBOX_LIMIT"), MAX_ITEMS) or MAX_ITEMS
    for arg in argv:
        if arg.startswith("--limit="):
            limit = to_int(arg.split("=", 1)[1], MAX_ITEMS) or MAX_ITEMS
    limit = max(1, min(limit, MAX_ITEMS))
    return run(dry_run=dry_run, limit=limit)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
