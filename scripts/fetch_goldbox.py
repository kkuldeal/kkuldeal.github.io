#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡 파트너스 골드박스 특가를 받아 data/deals.json 으로 저장합니다.

- 외부 패키지 없이 파이썬 표준 라이브러리만 사용합니다.
- 인증: 쿠팡 파트너스 Open API 의 HMAC-SHA256 (CEA) 서명
- 골드박스 상품이 50개(TARGET_COUNT)에 모자라면 카테고리별 베스트셀러 API 를
  카테고리당 1회(최대 6회)만 호출해 라운드 로빈으로 50개까지 보충합니다.
  반려동물용품(1029) 카테고리는 반드시 호출하고 최소 PET_MIN_ITEMS(4)개를 보장합니다.
- 각 상품에는 쿠팡 노출 순서 기준의 인기 순위 popularRank(1, 2, 3...)를 부여합니다.
  골드박스 API 응답 순서(slot/노출 순) → 카테고리별 베스트셀러 API 응답 순서
  (각 카테고리 1위→2위→3위…를 라운드 로빈으로 인터리빙) 순입니다.
  할인율(discountRate)이 모두 같으면(예: 전부 0%) 저장 순서를 popularRank
  오름차순(인기순)으로 유지하고, 할인율이 섞여 있으면 할인율 내림차순으로 정렬하되
  같은 할인율끼리는 popularRank 순을 유지합니다.
- 6개 기획전(themes)은 키워드 검색 API(/products/search)를 기획전당 1회
  (limit=6, imageSize=512x512, subId) 호출해 deals.json 의 themes 배열에 저장합니다.
- '더보기 >' 링크와 상품 링크는 Deeplink API 한 번의 호출로 제휴 단축 링크
  (shortenUrl)로 바꿔 moreLinks / url 에 저장합니다. 실패하면 원래 링크를 유지합니다.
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
BESTSELLER_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/bestcategories/{categoryId}"
SEARCH_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/products/search"
DEEPLINK_PATH = "/v2/providers/affiliate_open_api/apis/openapi/v1/deeplink"

# 골드박스만으로 모자랄 때 채워 넣을 목표 개수와 베스트셀러 설정
TARGET_COUNT = 50
BESTSELLER_LIMIT = 20
BESTSELLER_IMAGE_SIZE = "512x512"
MAX_BESTSELLER_CALLS = 6
GOLDBOX_FALLBACK_URL = "https://www.coupang.com/np/goldbox"
BESTSELLER_FALLBACK_URL = "https://www.coupang.com/"
# 주요 카테고리 (카테고리당 1회, 최대 6회 호출)
BESTSELLER_CATEGORIES = [
    ("1012", "식품"),
    ("1014", "생활용품"),
    ("1013", "주방용품"),
    ("1010", "뷰티"),
    ("1016", "가전디지털"),
    ("1029", "반려동물용품"),
]
# 반려동물용품(1029)은 골드박스에 없어도 '반려동물' 탭이 비지 않도록 최소 개수를 보장한다
PET_CATEGORY_ID = "1029"
PET_CATEGORY_LABEL = "반려동물용품"
PET_MIN_ITEMS = 4
PET_KEYWORDS = ("반려", "애완")

# 6개 기획전(테마): id, 버튼 제목, 부제, 키워드 검색어
# (xmas 의 부제 D-day 는 프론트엔드가 한국 시간 기준으로 덮어쓴다)
THEMES = [
    {"id": "xmas", "title": "설레는 크리스마스 준비", "subtitle": "D-7", "keyword": "크리스마스 트리 장식"},
    {"id": "gift", "title": "연말 선물 페스타", "subtitle": "송년 선물", "keyword": "연말 선물세트"},
    {"id": "heating", "title": "겨울 난방비 절약", "subtitle": "겨울 내내", "keyword": "전기요 온풍기 난방"},
    {"id": "drycare", "title": "촉촉하게 겨울 건조 케어", "subtitle": "겨울 보습", "keyword": "가습기 핸드크림 보습"},
    {"id": "newyear", "title": "2027년 새해 준비", "subtitle": "새해 맞이", "keyword": "2027 다이어리 달력"},
    {"id": "fruit", "title": "달콤한 제철 과일", "subtitle": "지금 제철", "keyword": "제철 과일 귤 딸기"},
]
THEME_LIMIT = 6
THEME_IMAGE_SIZE = "512x512"

# '더보기 >' 두 곳(기획전 / 실시간 인기 특가)의 수익 링크를 Deeplink API 로 단축 제휴 링크로 바꾼다
MORE_LINKS = {
    "campaigns": "https://www.coupang.com/np/campaigns/82",
    "goldbox": "https://www.coupang.com/np/goldbox",
}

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


def is_pet_item(item):
    """카테고리가 반려동물(반려/애완)인지 확인합니다."""
    category = str(item.get("category") or "")
    return any(keyword in category for keyword in PET_KEYWORDS)


def count_pet_items(items):
    """목록에서 반려동물 카테고리 상품 수를 셉니다."""
    return sum(1 for item in items if is_pet_item(item))


def is_valid_popular_rank(value):
    """popularRank 로 쓸 수 있는 1 이상의 정수인지 확인합니다."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def assign_popular_ranks(items, start=1):
    """목록 순서를 그대로 인기 순위(popularRank)로 매깁니다. (1, 2, 3...)

    골드박스 API 응답 순서(slot/노출 순)처럼 이미 인기 순서대로 들어온 목록에
    사용합니다. 반환값은 다음에 매길 순위(마지막 순위 + 1)입니다.
    """
    rank = start
    for item in items:
        item["popularRank"] = rank
        rank += 1
    return rank


def assign_bestseller_popular_ranks(collected, start_rank, seen_ids=None):
    """카테고리별 베스트셀러를 1위→2위→3위… 라운드 로빈으로 엮어 popularRank 를 매깁니다.

    - collected: [(category_id, bucket), ...] (카테고리를 호출한 순서)
    - start_rank: 이미 매겨진 마지막 인기 순위(골드박스 상품 수)
    - seen_ids: 이미 순위가 있는 상품 id(골드박스 상품, 카테고리 간 중복)
      에는 다시 순위를 매기지 않고 건너뜁니다.
    반환값: 마지막으로 매긴 popularRank
    """
    buckets = [bucket for _, bucket in collected]
    pos = [0] * len(buckets)
    taken = set(seen_ids or ())
    rank = start_rank
    while True:
        progressed = False
        for bi, bucket in enumerate(buckets):
            while pos[bi] < len(bucket):
                candidate = bucket[pos[bi]]
                pos[bi] += 1
                if candidate["id"] in taken:
                    continue
                taken.add(candidate["id"])
                rank += 1
                candidate["popularRank"] = rank
                progressed = True
                break
        if not progressed:
            break
    return rank


def _popular_sort_value(item, fallback_index):
    """정렬에 쓸 인기 값. popularRank 가 없으면 원래 목록 인덱스 + 1 을 씁니다."""
    rank = item.get("popularRank")
    if is_valid_popular_rank(rank):
        return rank
    return fallback_index + 1


def _sort_by_popularity(items):
    """인기순(popularRank 오름차순) → 원래 순서."""
    indexed = list(enumerate(items))
    indexed.sort(key=lambda pair: (_popular_sort_value(pair[1], pair[0]), pair[0]))
    return [item for _, item in indexed]


def _sort_by_discount(items):
    """할인율 내림차순 → 같은 할인율이면 인기순(popularRank 오름차순) → 원래 순서."""
    indexed = list(enumerate(items))
    indexed.sort(key=lambda pair: (
        -pair[1]["discountRate"],
        _popular_sort_value(pair[1], pair[0]),
        pair[0],
    ))
    return [item for _, item in indexed]


def sort_items_for_storage(items):
    """저장 순서를 정합니다.

    - 할인율이 모두 같으면(예: 전부 0%) 가격순이 아니라 인기순
      (popularRank 오름차순)을 그대로 유지합니다.
    - 할인율이 서로 다르면 기존처럼 할인율 내림차순으로 정렬하되,
      같은 할인율끼리는 popularRank(인기순) 순서를 유지합니다.
    """
    rates = set(item["discountRate"] for item in items)
    if len(rates) <= 1:
        return _sort_by_popularity(items)
    return _sort_by_discount(items)


def fetch_deeplink_mapping(urls, access_key, secret_key, sub_id="", max_urls=100):
    """Deeplink API 로 제휴 단축 링크를 받아 {원본 URL: shortenUrl} 사전을 돌려줍니다.

    한 번의 POST 로 최대 100개 URL 을 바꿀 수 있습니다. 실패하면 경고만 남기고
    빈 사전을 돌려줘 호출한 쪽이 원래 링크를 그대로 쓸 수 있게 합니다.
    """
    pending = [url for url in urls if url and not is_partner_link(url)]
    pending = list(dict.fromkeys(pending))[:max_urls]  # 중복 제거, 한 번에 최대 100개
    if not pending:
        return {}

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
        return {}

    mapping = {}
    for row in _extract_items(payload):
        if not isinstance(row, dict):
            continue
        origin = row.get("originalUrl") or row.get("original_url")
        short = row.get("shortenUrl") or row.get("shorten_url") or row.get("landingUrl")
        if origin and short:
            mapping[origin] = short
    return mapping


def apply_deeplink_mapping(items, mapping):
    """상품 목록의 url 을 매핑대로 바꾸고 바뀐 개수를 돌려줍니다."""
    changed = 0
    for item in items:
        if item.get("url") in mapping:
            item["url"] = mapping[item["url"]]
            changed += 1
    return changed


def convert_to_deeplinks(items, access_key, secret_key, sub_id=""):
    """제휴 링크가 아닌 상품 URL 을 파트너스 딥링크로 바꿉니다(실패해도 계속 진행)."""
    mapping = fetch_deeplink_mapping([item["url"] for item in items],
                                     access_key, secret_key, sub_id)
    return apply_deeplink_mapping(items, mapping)


def search_products(keyword, access_key, secret_key, sub_id="", limit=THEME_LIMIT,
                    image_size=THEME_IMAGE_SIZE):
    """키워드 검색 API 로 기획전 상품을 받아 원본 목록을 돌려줍니다."""
    params = {"keyword": keyword, "limit": limit}
    if image_size:
        params["imageSize"] = image_size
    if sub_id:
        params["subId"] = sub_id
    payload = call_api_with_retry(
        "GET", SEARCH_PATH, params=params,
        access_key=access_key, secret_key=secret_key,
    )
    code = str(payload.get("rCode", payload.get("code", "0")))
    if code not in ("0", "", "None"):
        message = payload.get("rMessage") or payload.get("message") or ""
        raise RuntimeError("키워드 검색 API 오류 (rCode={}): {}".format(code, str(message)[:200]))
    return _extract_items(payload)


def fetch_theme_items(theme, access_key, secret_key, sub_id="", limit=THEME_LIMIT,
                      image_size=THEME_IMAGE_SIZE):
    """기획전 하나(키워드 하나)의 상품을 정리해서 돌려줍니다. 실패하면 RuntimeError."""
    raw_items = search_products(
        theme["keyword"], access_key, secret_key, sub_id=sub_id,
        limit=limit, image_size=image_size,
    )
    fallback_url = "https://www.coupang.com/np/search?q=" + urllib.parse.quote(theme["keyword"])
    seen = set()
    items = []
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            continue
        item = normalize_product(raw, index)
        if item["price"] <= 0:
            continue
        if item["id"] in seen:
            continue
        if not item["url"]:
            item["url"] = fallback_url
        seen.add(item["id"])
        items.append(item)
        if len(items) >= limit:
            break
    return items


def fetch_themes(access_key, secret_key, sub_id="", themes=None,
                 limit=THEME_LIMIT, image_size=THEME_IMAGE_SIZE):
    """6개 기획전의 상품을 키워드 검색 API 로 모읍니다.

    일부 기획전이 실패하거나 상품이 없어도 멈추지 않고 나머지만 담아 돌려줍니다.
    모든 호출이 실패하면 빈 목록이 되고, 화면은 기획전 섹션을 자동으로 숨깁니다.
    """
    if themes is None:
        themes = THEMES
    result = []
    for theme in themes:
        try:
            items = fetch_theme_items(
                theme, access_key, secret_key, sub_id=sub_id,
                limit=limit, image_size=image_size,
            )
        except RuntimeError as error:
            warn("기획전 '{}' ({}) 검색을 건너뜁니다: {}".format(
                theme.get("title", ""), theme.get("keyword", ""), str(error)[:200]))
            continue
        if not items:
            warn("기획전 '{}' ({}) 검색 결과가 없어 건너뜁니다.".format(
                theme.get("title", ""), theme.get("keyword", "")))
            continue
        result.append({
            "id": theme["id"],
            "title": theme["title"],
            "subtitle": theme.get("subtitle", ""),
            "keyword": theme.get("keyword", ""),
            "items": items,
        })
    log("기획전 수집: {}/{}개".format(len(result), len(themes)))
    return result


def fetch_bestseller(category_id, access_key, secret_key, sub_id="",
                     image_size=BESTSELLER_IMAGE_SIZE, limit=BESTSELLER_LIMIT):
    """카테고리별 베스트셀러 한 번 호출해서 원본 상품 목록을 돌려준다."""
    params = {"limit": limit}
    if image_size:
        params["imageSize"] = image_size
    if sub_id:
        params["subId"] = sub_id
    path = BESTSELLER_PATH.format(categoryId=category_id)
    payload = call_api_with_retry(
        "GET", path, params=params,
        access_key=access_key, secret_key=secret_key,
    )
    code = str(payload.get("rCode", payload.get("code", "0")))
    if code not in ("0", "", "None"):
        message = payload.get("rMessage") or payload.get("message") or ""
        raise RuntimeError("베스트셀러 API 오류 (rCode={}): {}".format(code, str(message)[:200]))
    return _extract_items(payload)


def fill_with_bestsellers(items, access_key, secret_key, sub_id="", target=TARGET_COUNT,
                          categories=None, image_size=None, pet_min=PET_MIN_ITEMS):
    """골드박스 상품이 target 개에 모자라면 카테고리 베스트셀러로 보충한다.

    - 카테고리당 1회, 최대 MAX_BESTSELLER_CALLS(6)회까지만 호출한다.
    - productId 중복을 제거하고, 카테고리 목록을 라운드 로빈으로 번갈아 담는다.
    - 반려동물용품(1029) 은 target 이 이미 채워졌어도 pet_min 개에 못 미치면
      호출하고, pet_min 개를 먼저 채워 넣어 '반려동물' 탭이 비지 않게 보장한다.
    - 일부 카테고리가 실패해도 이미 모인 상품은 그대로 살린다.
    반환값: 새로 보충한 상품 수
    """
    if categories is None:
        categories = BESTSELLER_CATEGORIES
    categories = list(categories)[:MAX_BESTSELLER_CALLS]
    if image_size is None:
        image_size = BESTSELLER_IMAGE_SIZE

    # 골드박스 상품(또는 먼저 들어온 상품)에 아직 popularRank 가 없으면 들어온 순서대로 매긴다.
    if items and not all(is_valid_popular_rank(item.get("popularRank")) for item in items):
        assign_popular_ranks(items)

    seen = set(item["id"] for item in items)
    available = set(seen)
    collected = []  # (category_id, bucket)
    calls = 0
    pet_available = count_pet_items(items)
    pet_goal = min(pet_min, target)

    for category_id, category_label in categories:
        is_pet_category = category_id == PET_CATEGORY_ID
        need_items = len(available) < target
        need_pet = is_pet_category and pet_available < pet_goal
        if not need_items and not need_pet:
            continue
        calls += 1
        try:
            raw_items = fetch_bestseller(
                category_id, access_key, secret_key, sub_id=sub_id, image_size=image_size,
            )
        except RuntimeError as error:
            warn("베스트셀러 카테고리 {} ({}) 조회를 건너뜁니다: {}".format(
                category_id, category_label, str(error)[:200]))
            continue

        bucket = []
        for index, raw in enumerate(raw_items):
            if not isinstance(raw, dict):
                continue
            item = normalize_product(raw, index)
            if item["price"] <= 0:
                continue
            if is_pet_category and not is_pet_item(item):
                # 카테고리 1029 에서 받은 상품은 카테고리명이 비어도 반려동물로 표시
                item["category"] = PET_CATEGORY_LABEL
            if not item["url"]:
                item["url"] = BESTSELLER_FALLBACK_URL
            bucket.append(item)
            available.add(item["id"])
        if bucket:
            collected.append((category_id, bucket))
        pet_available = count_pet_items(items)
        for _, bucket_items in collected:
            pet_available += count_pet_items(bucket_items)

    # 베스트셀러 인기 순위: 각 카테고리 1위→2위→3위…를 라운드 로빈으로 인터리빙.
    # 반려동물 최소 개수 보장으로 먼저 담기는 상품도 자기 인기 순위는 그대로 유지한다.
    if collected:
        base_rank = max(
            [item.get("popularRank", 0) for item in items
             if is_valid_popular_rank(item.get("popularRank"))] or [0]
        )
        assign_bestseller_popular_ranks(collected, base_rank, seen)

    # 1) 반려동물용품 최소 개수를 먼저 채운다 (target 을 넘더라도 여기서는 담아 둔다)
    added = 0
    pet_have = count_pet_items(items)
    for category_id, bucket in collected:
        if category_id != PET_CATEGORY_ID or pet_have >= pet_goal:
            continue
        for candidate in bucket:
            if pet_have >= pet_goal:
                break
            if candidate["id"] in seen:
                continue
            seen.add(candidate["id"])
            items.append(candidate)
            added += 1
            pet_have += 1

    # 2) 남은 자리는 모든 카테고리를 라운드 로빈으로 번갈아 담는다
    buckets = [bucket for _, bucket in collected]
    pos = [0] * len(buckets)
    while len(items) < target:
        progressed = False
        for bi, bucket in enumerate(buckets):
            if len(items) >= target:
                break
            while pos[bi] < len(bucket):
                candidate = bucket[pos[bi]]
                pos[bi] += 1
                if candidate["id"] in seen:
                    continue
                seen.add(candidate["id"])
                items.append(candidate)
                added += 1
                progressed = True
                break
        if not progressed:
            break

    log("베스트셀러 보충: 카테고리 {}회 호출, {}개 추가 (총 {}개, 반려동물 {}개)".format(
        calls, added, len(items), count_pet_items(items)))
    return added


def build_payload(items, now, limit=MAX_ITEMS, themes=None, more_links=None,
                  pet_min=PET_MIN_ITEMS):
    """저장용 데이터를 만듭니다.

    할인율이 모두 같으면(예: 전부 0%) 인기순(popularRank 오름차순)으로, 할인율이
    섞여 있으면 할인율 높은 순(동률이면 인기순)으로 정렬해 limit 개를 고르되,
    반려동물용품이 pet_min 개에 모자라면 뒤쪽에서 반려동물 상품을 끌어올리고
    그만큼 우선순위가 낮은 비(非) 반려동물 상품을 뺍니다.
    """
    limit = max(1, limit)
    items = list(items)

    # popularRank 가 없는 상품은 들어온 순서대로 이어서 매긴다(예전 데이터 호환).
    if not all(is_valid_popular_rank(item.get("popularRank")) for item in items):
        next_rank = max(
            [item.get("popularRank", 0) for item in items
             if is_valid_popular_rank(item.get("popularRank"))] or [0]
        )
        for item in items:
            if not is_valid_popular_rank(item.get("popularRank")):
                next_rank += 1
                item["popularRank"] = next_rank

    items = sort_items_for_storage(items)

    chosen = items[:limit]
    pet_goal = min(pet_min, limit)
    if pet_goal > 0:
        pet_chosen = count_pet_items(chosen)
        if pet_chosen < pet_goal:
            extra_pets = [item for item in items[limit:] if is_pet_item(item)]
            take = extra_pets[:pet_goal - pet_chosen]
            if take:
                drop = [item for item in reversed(chosen) if not is_pet_item(item)][:len(take)]
                drop_ids = set(id(item) for item in drop)
                chosen = [item for item in chosen if id(item) not in drop_ids] + take
                chosen = sort_items_for_storage(chosen)
    items = chosen

    # 최종 저장 상품 기준으로 popularRank 를 1..N 으로 다듬는다(인기 순서는 그대로 유지).
    by_popular = sorted(
        enumerate(items), key=lambda pair: (_popular_sort_value(pair[1], pair[0]), pair[0])
    )
    for new_rank, (_, item) in enumerate(by_popular, 1):
        item["popularRank"] = new_rank

    rates = [item["discountRate"] for item in items]
    max_rate = max(rates) if rates else 0
    summary = {
        "maxDiscount": max_rate,
        "avgDiscount": round_half_up(sum(rates) / len(rates)) if rates else 0,
        "productCount": len(items),
        "discountAvailable": max_rate > 0,
    }

    if more_links is None:
        more_links = dict(MORE_LINKS)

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
        "themes": list(themes) if themes else [],
        "moreLinks": dict(more_links),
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
            item["url"] = GOLDBOX_FALLBACK_URL
        items.append(item)

    if not items:
        fail("쓸 수 있는 상품이 없습니다(가격 정보 없음). 기존 파일은 그대로 둡니다.")
        return 1

    # 골드박스 API 응답 순서(slot/노출 순)를 인기 순위 popularRank 로 보존한다.
    assign_popular_ranks(items)

    # 골드박스만으로 TARGET_COUNT 에 모자라거나 반려동물용품이 최소 개수에 못 미치면
    # 카테고리 베스트셀러로 보충한다(반려동물용품 1029 포함).
    fill_target = min(limit, TARGET_COUNT)
    pet_goal = min(PET_MIN_ITEMS, fill_target)
    if len(items) < fill_target or count_pet_items(items) < pet_goal:
        log("골드박스 {}개 / 반려동물 {}개 → 카테고리 베스트셀러로 {}개까지 보충합니다…".format(
            len(items), count_pet_items(items), fill_target))
        fill_with_bestsellers(
            items, access_key, secret_key, sub_id=sub_id, target=fill_target,
        )

    before = len(items)

    # 6개 기획전 상품을 키워드 검색 API 로 모은다(일부 실패해도 나머지는 저장)
    log("기획전 {}개 상품을 키워드 검색 API 로 모읍니다…".format(len(THEMES)))
    themes = fetch_themes(access_key, secret_key, sub_id=sub_id)

    now = now_kst()
    result = build_payload(items, now, limit=limit, themes=themes)

    # 상품·기획전 링크와 '더보기 >' 링크를 Deeplink API 한 번의 호출로 단축 제휴 링크로 바꾼다.
    # 일부/전체 호출이 실패해도 원래 링크를 그대로 두고 items 저장은 계속 진행한다.
    urls = [item["url"] for item in result["items"]]
    for theme in result["themes"]:
        urls.extend(item["url"] for item in theme["items"])
    urls.extend(MORE_LINKS.values())
    mapping = fetch_deeplink_mapping(urls, access_key, secret_key, sub_id)
    converted = apply_deeplink_mapping(result["items"], mapping)
    for theme in result["themes"]:
        converted += apply_deeplink_mapping(theme["items"], mapping)
    more_links = {}
    for key, url in MORE_LINKS.items():
        more_links[key] = mapping.get(url) or url
    result["moreLinks"] = more_links

    if converted:
        log("딥링크로 바꾼 상품: {}개".format(converted))
    log("더보기 링크: 기획전={} / 실시간 인기 특가={}".format(
        more_links["campaigns"], more_links["goldbox"]))

    old_count = read_existing_count()
    log("정리 결과: {}개 → 상위 {}개 저장 예정 · 기획전 {}개 (이전 파일: {})".format(
        before, result["count"], len(result["themes"]),
        (str(old_count) + "개") if old_count >= 0 else "없음"))
    log("요약: 최대 할인 {}% · 평균 {}% · 반려동물 {}개".format(
        result["summary"]["maxDiscount"], result["summary"]["avgDiscount"],
        count_pet_items(result["items"])))
    if not result["summary"]["discountAvailable"]:
        warn(
            "쿠팡 응답에 할인율(discountRate)이 없어 쿠팡 노출 순서(popularRank 인기순)를 그대로 유지해 저장했습니다. "
            "사이트는 할인율 없이 현재 판매가만 표시합니다."
        )

    if dry_run:
        log("--dry-run 이므로 파일을 쓰지 않습니다. 결과 일부:")
        preview = dict(result)
        preview["items"] = result["items"][:3]
        preview["themes"] = [dict(theme, items=theme["items"][:1]) for theme in result["themes"]]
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
