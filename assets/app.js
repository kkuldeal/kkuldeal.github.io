/* =========================================================
   꿀딜 · 오늘의 특가
   data/deals.json 을 읽어 딱딜과 같은 레이아웃으로 그립니다.
   - discountRate > 0  : 할인율 / 정가 / 절약금액 표시
   - discountRate == 0 : 0% 를 노출하지 않고 현재 판매가만 표시(빨간 배지 없음)
   - 데이터에 themes 가 있으면 '진행 중인 기획전' 버튼과 펼침 패널을 그린다
   - 미리보기 미니앱에서는 window.__PREVIEW_DEALS__ 를 그대로 사용
   ========================================================= */
(function () {
  'use strict';

  var DATA_URL = 'data/deals.json';
  var ALL = '__all__';
  var FALLBACK_URL = 'https://www.coupang.com/np/goldbox';
  var PAGE = 50;

  /* 카테고리 그룹 매핑: 실제 deals.json 의 category 값을 화면용 그룹으로 묶는다.
     여기 없는 카테고리는 자동으로 '기타'로 묶여, 빈 탭이 생기지 않는다. */
  var GROUP_RULES = [
    { id: 'food',    label: '식품',        keys: ['식품', '로켓프레시', '신선', '농산', '수산', '축산', '정육', '과일', '채소', '음료', '커피', '간식', '가공'] },
    { id: 'living',  label: '생활·주방',   keys: ['생활용품', '주방용품', '생활', '주방', '세제', '청소', '욕실', '세탁'] },
    { id: 'digital', label: '가전·디지털', keys: ['가전디지털', '가전', '디지털', '컴퓨터', '모바일', '전자'] },
    { id: 'home',    label: '홈·패션',     keys: ['가구/홈인테리어', '홈인테리어', '가구', '인테리어', '패션', '의류', '잡화', '스포츠'] },
    { id: 'beauty',  label: '뷰티',        keys: ['뷰티', '화장품', '미용', '코스메틱'] },
    { id: 'tour',    label: '여행·레저',   keys: ['국내투어', '여행', '레저', '투어', '티켓', '체험', '숙박'] },
    { id: 'pet',     label: '반려동물',    keys: ['반려/애완용품', '반려동물', '반려', '애완'] },
    { id: 'baby',    label: '유아동',      keys: ['출산·유아동', '출산', '유아', '아동', '키즈', '완구', '장난감'] }
  ];
  var GROUP_OTHER = { id: 'other', label: '기타' };

  /* 정렬은 '인기순'(기본) / '할인율순' / '낮은가격순' 3가지를 항상 노출한다.
     - popular  : 실제 인기순(popularRank 오름차순, 없으면 배열 순서), 이미 노출된 상품(오늘의 꿀딜!·TOP 5)은 뒤로
     - discount : 할인율 내림차순, 동률이면 가격 내림차순, 그래도 같으면 인기순
     - price    : 가격 오름차순, 동률이면 인기순 */
  var SORTS = [
    { id: 'popular',   label: '인기순' },
    { id: 'discount',  label: '할인율순' },
    { id: 'price',     label: '낮은가격순' }
  ];

  var state = {
    items: [],
    themes: [],
    category: ALL,
    sort: 'popular',
    limit: PAGE,
    updatedAt: null,
    updatedLabel: '',
    moreLinks: {},
    hasDiscount: false
  };

  var el = {
    bar: document.getElementById('bar'),
    barTitle: document.getElementById('barTitle'),
    shareBtn: document.getElementById('shareBtn'),
    dateChip: document.getElementById('dateChip'),
    timer: document.getElementById('timer'),
    heroDesc: document.getElementById('heroDesc'),
    todaySec: document.getElementById('todaySec'),
    todayTag: document.getElementById('todayTag'),
    todayPick: document.getElementById('todayPick'),
    top3Sec: document.getElementById('top3Sec'),
    top3List: document.getElementById('top3List'),
    eventsSec: document.getElementById('eventsSec'),
    eventsMore: document.getElementById('eventsMore'),
    evBtns: document.getElementById('evBtns'),
    evWrap: document.getElementById('evWrap'),
    chips: document.getElementById('chips'),
    resultCount: document.getElementById('resultCount'),
    sort: document.getElementById('sort'),
    todayMore: document.getElementById('todayMore'),
    dealsList: document.getElementById('dealsList'),
    more: document.getElementById('more'),
    copyYear: document.getElementById('copyYear'),
    toTop: document.getElementById('toTop'),
    toast: document.getElementById('toast')
  };

  var fmtNum = new Intl.NumberFormat('ko-KR');
  var toastTimer = null;

  /* ---------------- 한국 시간 기준 도우미 ---------------- */

  function kstParts(date) {
    var d = date || new Date();
    var t = new Date(d.getTime() + 9 * 60 * 60 * 1000); // UTC 값에 9시간을 더해 KST 벽시계로 읽는다
    return {
      year: t.getUTCFullYear(),
      month: t.getUTCMonth() + 1,
      day: t.getUTCDate(),
      hour: t.getUTCHours(),
      minute: t.getUTCMinutes(),
      second: t.getUTCSeconds(),
      weekday: t.getUTCDay()
    };
  }

  function pad2(n) {
    return n < 10 ? '0' + n : String(n);
  }

  /* 크리스마스 D-day: 한국 시간 날짜 기준으로 2026년 12월 25일까지 남은 일수(자정 기준 계산) */
  var XMAS_YEAR = 2026;
  var XMAS_MONTH = 12;
  var XMAS_DAY = 25;

  function xmasDdayText(date) {
    var p = kstParts(date);
    var today = Date.UTC(p.year, p.month - 1, p.day);
    var target = Date.UTC(XMAS_YEAR, XMAS_MONTH - 1, XMAS_DAY);
    var diff = Math.round((target - today) / (24 * 60 * 60 * 1000));
    if (diff > 0) { return 'D-' + diff; }
    if (diff === 0) { return 'D-DAY'; }
    return '12월 한정';
  }

  function startClock() {
    function tick() {
      var p = kstParts();
      var elapsed = p.hour * 3600 + p.minute * 60 + p.second;
      var left = 24 * 3600 - elapsed;
      if (left < 0) { left = 0; }
      var hh = Math.floor(left / 3600);
      var mm = Math.floor((left % 3600) / 60);
      var ss = left % 60;
      if (el.timer) {
        el.timer.textContent = '자정까지 ' + pad2(hh) + ':' + pad2(mm) + ':' + pad2(ss) + ' 남음';
      }
      if (el.barTitle) {
        el.barTitle.innerHTML = '오늘의 특가 · <b>' + hh + '시간 ' + pad2(mm) + '분 남음</b>';
      }
      var wait = 1000 - (new Date().getMilliseconds());
      window.setTimeout(tick, wait > 0 ? wait : 1000);
    }
    tick();
  }

  function paintDateChip() {
    var d = state.updatedAt ? new Date(state.updatedAt) : null;
    if (!d || isNaN(d.getTime())) { d = new Date(); }
    var p = kstParts(d);
    var now = kstParts();

    if (el.dateChip) {
      el.dateChip.textContent = p.month + '월 ' + p.day + '일 기준';
      el.dateChip.title = state.updatedLabel ? state.updatedLabel : '';
    }
    if (el.copyYear) { el.copyYear.textContent = String(now.year); }
  }

  /* 자정을 넘겨 날짜가 바뀌었을 때도 크리스마스 D-day 표시를 최신으로 유지 */
  function refreshXmasDday() {
    var text = xmasDdayText();
    var changed = false;
    for (var i = 0; i < state.themes.length; i++) {
      if (state.themes[i].id === 'xmas' && state.themes[i].subtitle !== text) {
        state.themes[i].subtitle = text;
        changed = true;
      }
    }
    if (!changed) { return; }
    var smalls = document.querySelectorAll('#evBtns .evbtn[data-theme="xmas"] small');
    for (var j = 0; j < smalls.length; j++) { smalls[j].textContent = text; }
    var badges = document.querySelectorAll('#evWrap .evpanel[data-theme="xmas"] .evdday');
    for (var k = 0; k < badges.length; k++) { badges[k].textContent = text; }
  }

  /* ---------------- 데이터 정리 ---------------- */

  function toInt(value, fallback) {
    var n = Number(value);
    return isFinite(n) ? Math.round(n) : (fallback || 0);
  }

  function resolveGroup(category) {
    var cat = String(category || '').trim();
    if (cat) {
      for (var i = 0; i < GROUP_RULES.length; i++) {
        var rule = GROUP_RULES[i];
        for (var j = 0; j < rule.keys.length; j++) {
          if (cat.indexOf(rule.keys[j]) !== -1) {
            return { id: rule.id, label: rule.label };
          }
        }
      }
    }
    return { id: GROUP_OTHER.id, label: GROUP_OTHER.label };
  }

  function normalize(raw) {
    var items = [];
    var list = Array.isArray(raw) ? raw : (raw && raw.items);
    if (!Array.isArray(list)) { return items; }

    for (var i = 0; i < list.length; i++) {
      var it = list[i] || {};
      var price = toInt(it.price != null ? it.price : it.productPrice, 0);
      if (price <= 0) { continue; }

      var was = toInt(it.originalPrice != null ? it.originalPrice : it.original_price, 0);
      var rate = toInt(it.discountRate != null ? it.discountRate : it.discount_rate, 0);

      if (rate <= 0 && was > price) {
        rate = Math.round((1 - price / was) * 100);
      }
      if (rate > 0) {
        rate = Math.max(0, Math.min(99, rate));
        if (was <= price) {
          was = Math.round(price / (1 - rate / 100));
        }
      } else {
        /* 할인율 정보가 없으면(쿠팡 API가 0으로 내려주는 경우 포함)
           정가·절약금액을 만들지 않고 현재 판매가만 보여 준다. */
        rate = 0;
        was = price;
      }

      var name = String(it.name || it.productName || '상품명 없음').trim() || '상품명 없음';
      var category = String(it.category || it.categoryName || '기타').trim() || '기타';
      var group = resolveGroup(category);
      var image = String(it.image || it.productImage || '').trim();
      var url = String(it.url || it.productUrl || '').trim();
      if (image.indexOf('http://') === 0) { image = 'https://' + image.slice(7); }
      if (url.indexOf('http://') === 0) { url = 'https://' + url.slice(7); }

      /* 쿠팡 노출 순서 기준 인기 순위(작을수록 인기 높음). 없으면 0으로 두고 배열 인덱스로 판정한다. */
      var popularRank = toInt(it.popularRank != null ? it.popularRank : it.popular_rank, 0);

      items.push({
        id: String(it.id != null ? it.id : (it.productId != null ? it.productId : 'item-' + i)),
        order: i,
        name: name,
        price: price,
        originalPrice: was,
        discountRate: rate,
        image: image,
        category: category,
        groupId: group.id,
        groupLabel: group.label,
        rocket: !!(it.isRocket || it.rocket),
        freeShipping: !!(it.isFreeShipping || it.freeShipping),
        popularRank: popularRank > 0 ? popularRank : 0,
        url: url
      });
    }
    return items;
  }

  /* 인기 점수: popularRank 가 있으면 그 값(작을수록 인기 높음), 없으면 배열 원래 인덱스.
     popularRank 가 없는 예전 데이터도 배열 순서를 인기 순서로 보고 동일하게 동작한다. */
  function popularScore(item, idx) {
    if (item && typeof item.popularRank === 'number' && isFinite(item.popularRank) && item.popularRank > 0) {
      return item.popularRank;
    }
    if (typeof idx === 'number' && isFinite(idx)) { return idx; }
    if (item && typeof item.order === 'number') { return item.order; }
    return 0;
  }

  /* 인기순 비교: popularScore 오름차순 → 같으면 원래 순서 */
  function comparePopular(a, b) {
    return (popularScore(a, a.order) - popularScore(b, b.order)) || (a.order - b.order);
  }

  /* 10,000~50,000원 · 로켓배송 · 이미지 있는 상품인지 (오늘의 꿀딜!·TOP 5 공통 기준) */
  function isDealCandidate(item) {
    return !!item && !!item.image && item.rocket === true &&
      item.price >= 10000 && item.price <= 50000;
  }

  function won(n) {
    return fmtNum.format(n) + '원';
  }

  /* ---------------- 공통 조각 ---------------- */

  function make(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text != null) { n.textContent = text; }
    return n;
  }

  function makeFallback() {
    var fb = document.createElement('div');
    fb.className = 'thumb-fallback';
    fb.setAttribute('aria-hidden', 'true');
    fb.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5Zm2 10.5 3.2-3.2a1 1 0 0 1 1.4 0l2.1 2.1 1.6-1.6a1 1 0 0 1 1.4 0L18 15.1V5H6v10.5Zm0 1.4V19h12v-1.1l-2.1-2.1-1.6 1.6a1 1 0 0 1-1.4 0l-2.1-2.1-2.8 2.8ZM8 8.5A1.5 1.5 0 1 1 8 5.5a1.5 1.5 0 0 1 0 3Z"/></svg><span>이미지 준비 중</span>';
    return fb;
  }

  function appendImage(container, item, eager) {
    var fallback = makeFallback();
    container.appendChild(fallback);
    if (!item.image) { return; }

    var img = document.createElement('img');
    img.loading = eager ? 'eager' : 'lazy';
    img.decoding = 'async';
    img.alt = item.name;
    img.setAttribute('referrerpolicy', 'no-referrer');
    img.addEventListener('load', function () {
      fallback.style.display = 'none';
    });
    img.addEventListener('error', function () {
      if (img.parentNode) { img.parentNode.removeChild(img); }
      fallback.style.display = '';
    });
    img.src = item.image;
    container.appendChild(img);
  }

  function dealHref(item) {
    return item.url || FALLBACK_URL;
  }

  function priceRow(item, withRate) {
    var row = make('div', 'price-row');
    if (withRate && item.discountRate > 0) {
      row.appendChild(make('span', 'rate', item.discountRate + '%'));
    }
    row.appendChild(make('span', 'price', won(item.price)));
    if (item.rocket) {
      row.appendChild(make('span', 'wow', '로켓배송'));
    }
    return row;
  }

  /* ---------------- 히어로 ---------------- */

  function paintHero() {
    if (el.heroDesc) {
      el.heroDesc.textContent = '쿠팡에서 지금 가장 인기 있는 특가 50개만 쏙 골라 모았어요!';
    }
  }

  /* ---------------- 오늘의 꿀딜! ---------------- */

  function pickToday(items) {
    if (!items || !items.length) { return null; }
    var i;
    /* 1) 10,000~50,000원 · 로켓배송 · 이미지 있는 상품 중 가장 인기 있는(popularScore 최소) 상품 1개 */
    var bestRocket = null;
    var bestRocketScore = Infinity;
    for (i = 0; i < items.length; i++) {
      var it = items[i];
      if (!isDealCandidate(it)) { continue; }
      var score = popularScore(it, it.order);
      if (!bestRocket || score < bestRocketScore) {
        bestRocket = it;
        bestRocketScore = score;
      }
    }
    if (bestRocket) { return bestRocket; }

    /* 2) 없으면 10,000~50,000원대 이미지 있는 상품 중 가장 인기 있는 상품 */
    var bestMid = null;
    var bestMidScore = Infinity;
    for (i = 0; i < items.length; i++) {
      var mid = items[i];
      if (!mid.image || mid.price < 10000 || mid.price > 50000) { continue; }
      var midScore = popularScore(mid, mid.order);
      if (!bestMid || midScore < bestMidScore) {
        bestMid = mid;
        bestMidScore = midScore;
      }
    }
    if (bestMid) { return bestMid; }

    /* 3) 그래도 없으면 전체 인기 1위 */
    var top = items[0];
    var topScore = popularScore(top, top.order);
    for (i = 1; i < items.length; i++) {
      var cand = items[i];
      var candScore = popularScore(cand, cand.order);
      if (candScore < topScore) {
        top = cand;
        topScore = candScore;
      }
    }
    return top;
  }

  function buildTodayCard(item) {
    var a = make('a', 'tday');
    a.href = dealHref(item);
    a.target = '_blank';
    a.rel = 'sponsored nofollow noopener';
    a.setAttribute('aria-label', item.name + ' 특가 확인하기 (새 창)');

    var timg = make('div', 'timg');
    appendImage(timg, item, true);
    if (item.discountRate > 0) {
      timg.appendChild(make('span', 'tbadge', item.discountRate + '% 할인'));
    }
    a.appendChild(timg);

    var body = make('div', 'tbody');

    body.appendChild(make('div', 'tname', item.name));
    body.appendChild(priceRow(item, true));

    if (item.discountRate > 0) {
      var sub = make('div', 'tsub');
      sub.appendChild(make('s', '', won(item.originalPrice)));
      var saved = item.originalPrice - item.price;
      if (saved > 0) {
        sub.appendChild(document.createTextNode(' · ' + fmtNum.format(saved) + '원 아껴요'));
      }
      body.appendChild(sub);
    }

    body.appendChild(make('span', 'tcta', '특가 확인하기'));
    a.appendChild(body);
    return a;
  }

  function paintToday() {
    if (!el.todayPick || !el.todaySec) { return; }
    el.todayPick.innerHTML = '';
    if (!state.items.length) {
      el.todaySec.hidden = true;
      return;
    }
    el.todaySec.hidden = false;
    var item = pickToday(state.items);
    if (el.todayTag) {
      el.todayTag.textContent = isDealCandidate(item) ? '인기 1위' : '먼저 볼 특가';
    }
    el.todayPick.appendChild(buildTodayCard(item));
  }

  /* ---------------- 가성비 최고! TOP 5 ---------------- */

  function sameItem(a, b) {
    if (!a || !b) { return false; }
    if (a.id && b.id && a.id === b.id) { return true; }
    if (a.url && b.url && a.url === b.url) { return true; }
    return false;
  }

  /* 가성비 최고! TOP 5: 오늘의 꿀딜! 상품은 id 또는 url 로 반드시 제외하고,
     10,000~50,000원 · 로켓배송 · 이미지 있는 상품 중 가장 인기 있는 5개를 고른다.
     그런 상품이 5개 미만인 예외 데이터면 부족한 만큼만 나머지 상품 중 인기순으로 채운다. */
  function topCheapest(items, count, exclude) {
    var pool = items.filter(function (it) {
      return !sameItem(it, exclude);
    });
    var qualified = [];
    var rest = [];
    for (var i = 0; i < pool.length; i++) {
      if (isDealCandidate(pool[i])) { qualified.push(pool[i]); }
      else { rest.push(pool[i]); }
    }
    qualified.sort(comparePopular);
    rest.sort(comparePopular);
    return qualified.concat(rest).slice(0, count);
  }

  function buildCard(item, rank) {
    var a = make('a', 'tcard');
    a.href = dealHref(item);
    a.target = '_blank';
    a.rel = 'sponsored nofollow noopener';
    a.setAttribute('role', 'listitem');
    a.setAttribute('aria-label', (rank ? rank + '위 ' : '') + item.name + ' ' + won(item.price) + ' 쿠팡에서 보기 (새 창)');

    if (rank) { a.appendChild(make('span', 'rank', rank + '위')); }

    var imgBox = make('div', 'img');
    appendImage(imgBox, item, rank === 1);
    a.appendChild(imgBox);

    var body = make('div', 'body');
    body.appendChild(make('div', 'name', item.name));
    body.appendChild(priceRow(item, true));

    if (item.discountRate > 0) {
      var sub = make('div', 'sub');
      sub.appendChild(make('s', '', won(item.originalPrice)));
      var saved = item.originalPrice - item.price;
      if (saved > 0) {
        sub.appendChild(make('span', 'save', fmtNum.format(saved) + '원 아껴요'));
      }
      body.appendChild(sub);
    }

    a.appendChild(body);
    return a;
  }

  function paintTop3() {
    if (!el.top3List || !el.top3Sec) { return; }
    el.top3List.innerHTML = '';
    if (!state.items.length) {
      el.top3Sec.hidden = true;
      return;
    }
    el.top3Sec.hidden = false;
    var today = pickToday(state.items);
    var top = topCheapest(state.items, 5, today);
    var frag = document.createDocumentFragment();
    for (var i = 0; i < top.length; i++) {
      frag.appendChild(buildCard(top[i], i + 1));
    }
    el.top3List.appendChild(frag);
  }

  /* ---------------- 진행 중인 기획전 ---------------- */

  function normalizeThemes(rawThemes) {
    var out = [];
    if (!Array.isArray(rawThemes)) { return out; }
    for (var i = 0; i < rawThemes.length; i++) {
      var raw = rawThemes[i] || {};
      var items = normalize(Array.isArray(raw.items) ? raw.items : raw.products);
      if (!items.length) { continue; }
      var title = String(raw.title || raw.name || '기획전').trim() || '기획전';
      var id = String(raw.id != null && raw.id !== '' ? raw.id : 'theme-' + i);
      var subtitle = String(raw.subtitle != null ? raw.subtitle : (raw.dday != null ? raw.dday : raw.badge || '')).trim();
      /* 크리스마스 기획전은 고정 문구 대신 한국 시간 기준 오늘 날짜로 D-day를 자동 계산 */
      if (id === 'xmas') { subtitle = xmasDdayText(); }
      out.push({
        id: id,
        title: title,
        subtitle: subtitle,
        keyword: String(raw.keyword || '').trim(),
        items: items
      });
    }
    return out;
  }

  function paintEvents() {
    if (!el.eventsSec || !el.evBtns || !el.evWrap) { return; }
    el.evBtns.innerHTML = '';
    el.evWrap.innerHTML = '';
    if (!state.themes.length) {
      el.eventsSec.hidden = true;
      return;
    }
    el.eventsSec.hidden = false;

    var btnFrag = document.createDocumentFragment();
    var panelFrag = document.createDocumentFragment();
    for (var i = 0; i < state.themes.length; i++) {
      var theme = state.themes[i];
      var panelId = 'ev-' + theme.id;
      var btnId = panelId + '-btn';

      var btn = make('button', 'evbtn');
      btn.type = 'button';
      btn.id = btnId;
      btn.setAttribute('aria-expanded', 'false');
      btn.setAttribute('aria-controls', panelId);
      btn.setAttribute('data-open', panelId);
      btn.setAttribute('data-theme', theme.id);
      btn.appendChild(document.createTextNode(theme.title));
      if (theme.subtitle) { btn.appendChild(make('small', '', theme.subtitle)); }
      btnFrag.appendChild(btn);

      var panel = make('div', 'evpanel');
      panel.id = panelId;
      panel.hidden = true;
      panel.setAttribute('data-theme', theme.id);
      panel.setAttribute('role', 'region');
      panel.setAttribute('aria-labelledby', btnId);

      var head = make('div', 'evpanel-head');
      head.appendChild(make('h3', '', theme.title));
      if (theme.subtitle) { head.appendChild(make('span', 'evdday', theme.subtitle)); }
      panel.appendChild(head);

      var list = make('div', 'top3 evlist');
      list.setAttribute('role', 'list');
      list.setAttribute('aria-label', theme.title + ' 상품');
      var themeItems = theme.items.slice(0, 10);
      for (var j = 0; j < themeItems.length; j++) {
        list.appendChild(buildCard(themeItems[j]));
      }
      panel.appendChild(list);
      panelFrag.appendChild(panel);
    }
    el.evBtns.appendChild(btnFrag);
    el.evWrap.appendChild(panelFrag);
  }

  function toggleEvent(panelId, scroll) {
    if (!el.evBtns || !el.evWrap) { return; }
    var target = null;
    var panels = el.evWrap.querySelectorAll('.evpanel');
    for (var i = 0; i < panels.length; i++) {
      if (panels[i].id === panelId) { target = panels[i]; }
    }
    if (!target) { return; }

    var willOpen = target.hidden;
    for (var j = 0; j < panels.length; j++) {
      panels[j].hidden = !(willOpen && panels[j] === target);
    }
    var btns = el.evBtns.querySelectorAll('.evbtn');
    for (var k = 0; k < btns.length; k++) {
      var open = willOpen && btns[k].getAttribute('data-open') === panelId;
      btns[k].setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    if (willOpen && scroll && typeof target.scrollIntoView === 'function') {
      try { target.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); } catch (e) { /* 무시 */ }
    }
  }

  /* ---------------- 더보기 링크 ---------------- */

  function paintMoreLinks() {
    if (el.eventsMore) {
      el.eventsMore.href = (state.moreLinks && state.moreLinks.campaigns) || 'https://www.coupang.com/np/campaigns/82';
    }
    if (el.todayMore) {
      el.todayMore.href = (state.moreLinks && state.moreLinks.goldbox) || 'https://www.coupang.com/np/goldbox';
    }
  }

  /* ---------------- 카테고리 칩 / 정렬 ---------------- */

  function chipEntries() {
    var counts = {};
    for (var i = 0; i < state.items.length; i++) {
      var id = state.items[i].groupId;
      counts[id] = (counts[id] || 0) + 1;
    }
    var entries = [{ id: ALL, label: '전체' }];
    for (var r = 0; r < GROUP_RULES.length; r++) {
      if (counts[GROUP_RULES[r].id]) {
        entries.push({ id: GROUP_RULES[r].id, label: GROUP_RULES[r].label });
      }
    }
    if (counts.other) {
      entries.push({ id: GROUP_OTHER.id, label: GROUP_OTHER.label });
    }
    return entries;
  }

  function paintChips() {
    if (!el.chips) { return; }
    var entries = chipEntries();
    var valid = false;
    for (var i = 0; i < entries.length; i++) {
      if (entries[i].id === state.category) { valid = true; }
    }
    if (!valid) { state.category = ALL; }

    var frag = document.createDocumentFragment();
    for (var k = 0; k < entries.length; k++) {
      var b = make('button', 'chip', entries[k].label);
      b.type = 'button';
      b.setAttribute('data-cat', entries[k].id);
      b.setAttribute('aria-pressed', state.category === entries[k].id ? 'true' : 'false');
      frag.appendChild(b);
    }
    el.chips.innerHTML = '';
    el.chips.appendChild(frag);
  }

  function paintSort() {
    if (!el.sort) { return; }
    var currentLabel = SORTS[0].label;
    var valid = false;
    for (var i = 0; i < SORTS.length; i++) {
      if (SORTS[i].id === state.sort) { currentLabel = SORTS[i].label; valid = true; }
    }
    if (!valid) { state.sort = SORTS[0].id; currentLabel = SORTS[0].label; }

    var btn = make('button', 'sort-btn');
    btn.type = 'button';
    btn.setAttribute('aria-haspopup', 'listbox');
    btn.setAttribute('aria-expanded', 'false');
    btn.setAttribute('aria-controls', 'sortMenu');
    btn.appendChild(make('span', 'sort-label', currentLabel));
    btn.insertAdjacentHTML('beforeend', '<svg class="sort-caret" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>');

    var menu = make('ul', 'sort-menu');
    menu.id = 'sortMenu';
    menu.setAttribute('role', 'listbox');
    menu.setAttribute('aria-label', '정렬 기준');
    menu.hidden = true;
    for (var k = 0; k < SORTS.length; k++) {
      var s = SORTS[k];
      var li = make('li');
      var opt = make('button', 'sort-opt', s.label);
      opt.type = 'button';
      opt.setAttribute('role', 'option');
      opt.setAttribute('data-sort', s.id);
      opt.setAttribute('aria-selected', state.sort === s.id ? 'true' : 'false');
      li.appendChild(opt);
      menu.appendChild(li);
    }

    el.sort.innerHTML = '';
    el.sort.appendChild(btn);
    el.sort.appendChild(menu);
  }

  function setSortMenu(open) {
    if (!el.sort) { return; }
    var btn = el.sort.querySelector('.sort-btn');
    var menu = el.sort.querySelector('.sort-menu');
    if (!btn || !menu) { return; }
    menu.hidden = !open;
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  /* ---------------- 오늘의 특가 목록 ---------------- */

  /* 오늘의 꿀딜! + 가성비 최고! TOP 5 에 이미 노출된 상품 키(id·url) */
  function featuredKeys(items) {
    var keys = Object.create(null);
    function add(item) {
      if (!item) { return; }
      if (item.id) { keys['id:' + item.id] = true; }
      if (item.url) { keys['url:' + item.url] = true; }
    }
    var today = pickToday(items);
    add(today);
    var top = topCheapest(items, 5, today);
    for (var i = 0; i < top.length; i++) { add(top[i]); }
    return keys;
  }

  function isFeatured(keys, item) {
    if (!item) { return false; }
    if (item.id && keys['id:' + item.id]) { return true; }
    if (item.url && keys['url:' + item.url]) { return true; }
    return false;
  }

  function visibleItems() {
    var out = state.items.filter(function (it) {
      return state.category === ALL || it.groupId === state.category;
    });

    if (state.sort === 'price') {
      /* 낮은가격순: 가격 오름차순 → 동률이면 인기순(popularScore 오름차순) */
      return out.sort(function (a, b) {
        return (a.price - b.price) || comparePopular(a, b);
      });
    }

    if (state.sort === 'discount') {
      /* 할인율순: 할인율 내림차순 → 동률이면 가격 내림차순 → 그래도 같으면 인기순 */
      return out.sort(function (a, b) {
        return (b.discountRate - a.discountRate) || (b.price - a.price) || comparePopular(a, b);
      });
    }

    /* 기본값 인기순: 실제 인기순(popularScore 오름차순)을 기본으로 하되,
       오늘의 꿀딜!/TOP 5 에 이미 노출된 상품은 목록 맨 뒤로 보내
       전체 탭 1~6번째에는 위 섹션과 겹치지 않게 한다. */
    var keys = featuredKeys(state.items);
    var front = [];
    var back = [];
    for (var i = 0; i < out.length; i++) {
      if (isFeatured(keys, out[i])) { back.push(out[i]); }
      else { front.push(out[i]); }
    }
    front.sort(comparePopular);
    back.sort(comparePopular);
    return front.concat(back);
  }

  function badgeFor(item) {
    if (item.discountRate <= 0) { return null; }
    return make('span', 'badge', item.discountRate + '%');
  }

  function buildRow(item, index) {
    var li = make('li');
    var a = make('a', 'row');
    a.href = dealHref(item);
    a.target = '_blank';
    a.rel = 'sponsored nofollow noopener';
    a.setAttribute('aria-label', item.name + ' ' + won(item.price) + ' 쿠팡에서 보기 (새 창)');

    var thumb = make('div', 'thumb');
    appendImage(thumb, item, index < 6);
    var badge = badgeFor(item);
    if (badge) { thumb.appendChild(badge); }
    a.appendChild(thumb);

    var info = make('div', 'info');
    info.appendChild(make('div', 'name', item.name));
    info.appendChild(priceRow(item, true));

    if (item.discountRate > 0) {
      var sub = make('div', 'sub');
      sub.appendChild(make('s', '', won(item.originalPrice)));
      var saved = item.originalPrice - item.price;
      if (saved > 0) {
        sub.appendChild(make('span', 'save', fmtNum.format(saved) + '원 아껴요'));
      }
      info.appendChild(sub);
    }

    a.appendChild(info);
    li.appendChild(a);
    return li;
  }

  function resetFilters() {
    state.category = ALL;
    state.limit = PAGE;
    paintChips();
    paintList();
  }

  function paintList() {
    if (!el.dealsList) { return; }
    var all = visibleItems();
    if (el.resultCount) { el.resultCount.textContent = all.length + '개'; }
    el.dealsList.setAttribute('aria-busy', 'false');

    var rest = all.length - state.limit;
    if (el.more) {
      el.more.hidden = rest <= 0;
      el.more.textContent = '더 보기 (' + Math.min(PAGE, rest) + '개 더 · 남은 ' + rest + '개)';
    }
    var list = all.slice(0, state.limit);

    el.dealsList.innerHTML = '';
    if (!list.length) {
      var li = make('li', 'empty');
      if (!state.items.length) {
        li.textContent = '오늘 올라온 특가가 아직 없어요. 조금 뒤에 다시 확인해 주세요.';
      } else {
        li.innerHTML = '조건에 맞는 상품이 없어요<br><button type="button" data-reset>오늘의 특가 보기</button>';
      }
      el.dealsList.appendChild(li);
      return;
    }

    var frag = document.createDocumentFragment();
    for (var i = 0; i < list.length; i++) {
      frag.appendChild(buildRow(list[i], i));
    }
    el.dealsList.appendChild(frag);
  }

  /* ---------------- 로딩 / 오류 상태 ---------------- */

  function skeletonLine(cls) {
    return '<div class="sk-line' + (cls ? ' ' + cls : '') + '"></div>';
  }

  function paintSkeleton() {
    if (el.todayPick) {
      el.todayPick.innerHTML = '<div class="tday sk" aria-hidden="true"><div class="timg sk-img"></div><div class="tbody">' +
        skeletonLine('short') + skeletonLine('') + skeletonLine('') + skeletonLine('short') + '</div></div>';
    }
    if (el.top3List) {
      var t = '';
      for (var i = 0; i < 5; i++) {
        t += '<div class="tcard sk" aria-hidden="true"><div class="img sk-img"></div><div class="body">' +
          skeletonLine('') + skeletonLine('short') + '</div></div>';
      }
      el.top3List.innerHTML = t;
    }
    if (el.dealsList) {
      var s = '';
      for (var j = 0; j < 6; j++) {
        s += '<li><div class="row sk" aria-hidden="true"><div class="thumb sk-img"></div><div class="info">' +
          skeletonLine('short') + skeletonLine('') + skeletonLine('short') + '</div></div></li>';
      }
      el.dealsList.innerHTML = s;
    }
    if (el.resultCount) { el.resultCount.textContent = ''; }
    if (el.more) { el.more.hidden = true; }
    if (el.todaySec) { el.todaySec.hidden = false; }
    if (el.top3Sec) { el.top3Sec.hidden = false; }
  }

  function paintError() {
    if (el.dealsList) {
      el.dealsList.setAttribute('aria-busy', 'false');
      el.dealsList.innerHTML = '<li class="empty">특가 목록을 불러오지 못했어요. 인터넷 연결을 확인하고 다시 시도해 주세요.<br>' +
        '<button type="button" data-retry>다시 불러오기</button></li>';
    }
    if (el.todayPick) { el.todayPick.innerHTML = ''; }
    if (el.top3List) { el.top3List.innerHTML = ''; }
    if (el.evBtns) { el.evBtns.innerHTML = ''; }
    if (el.evWrap) { el.evWrap.innerHTML = ''; }
    if (el.todaySec) { el.todaySec.hidden = true; }
    if (el.top3Sec) { el.top3Sec.hidden = true; }
    if (el.eventsSec) { el.eventsSec.hidden = true; }
    if (el.resultCount) { el.resultCount.textContent = ''; }
    if (el.more) { el.more.hidden = true; }
  }

  /* ---------------- 공유 / 토스트 / 맨 위로 ---------------- */

  function showToast(message) {
    if (!el.toast) { return; }
    el.toast.textContent = message;
    el.toast.classList.add('show');
    if (toastTimer) { window.clearTimeout(toastTimer); }
    toastTimer = window.setTimeout(function () {
      el.toast.classList.remove('show');
    }, 2000);
  }

  function legacyCopy(text) {
    var area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.top = '-1000px';
    area.style.opacity = '0';
    document.body.appendChild(area);
    var ok = false;
    try {
      area.select();
      ok = document.execCommand('copy');
    } catch (e) {
      ok = false;
    }
    document.body.removeChild(area);
    return ok;
  }

  function copyShareUrl(url) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        navigator.clipboard.writeText(url).then(function () {
          showToast('링크를 복사했어요');
        }, function () {
          showToast(legacyCopy(url) ? '링크를 복사했어요' : '주소창의 링크를 복사해 주세요');
        });
      } catch (e) {
        showToast(legacyCopy(url) ? '링크를 복사했어요' : '주소창의 링크를 복사해 주세요');
      }
      return;
    }
    showToast(legacyCopy(url) ? '링크를 복사했어요' : '주소창의 링크를 복사해 주세요');
  }

  function sharePage() {
    var url = window.location.href;
    var data = {
      title: document.title,
      text: '오늘의 쿠팡 골드박스 특가 모음 · 꿀딜',
      url: url
    };

    if (navigator.share) {
      var result;
      try {
        result = navigator.share(data);
      } catch (e) {
        copyShareUrl(url);
        return;
      }
      if (result && typeof result.then === 'function') {
        result.then(function () {
          /* 공유 시트에서 처리됨 */
        }, function (err) {
          if (err && err.name === 'AbortError') { return; }
          copyShareUrl(url);
        });
      }
      return;
    }
    copyShareUrl(url);
  }

  function bindScrollUi() {
    var raf = window.requestAnimationFrame || function (fn) { return window.setTimeout(fn, 16); };
    var ticking = false;
    var lastY = window.pageYOffset || document.documentElement.scrollTop || 0;

    function update() {
      ticking = false;
      var y = window.pageYOffset || document.documentElement.scrollTop || 0;
      if (el.bar) { el.bar.classList.toggle('scrolled', y > 80); }
      /* 위로 스크롤할 때만 '맨 위로' 버튼 노출 → 읽는 동안 가격을 가리지 않음 */
      if (el.toTop && Math.abs(y - lastY) > 6) {
        el.toTop.classList.toggle('show', y > 900 && y < lastY);
        lastY = y;
      }
    }

    window.addEventListener('scroll', function () {
      if (!ticking) {
        ticking = true;
        raf(update);
      }
    }, { passive: true });

    update();
  }

  /* ---------------- 이벤트 ---------------- */

  function bindEvents() {
    if (el.chips) {
      el.chips.addEventListener('click', function (e) {
        var btn = e.target.closest ? e.target.closest('.chip') : null;
        if (!btn) { return; }
        state.category = btn.getAttribute('data-cat') || ALL;
        state.limit = PAGE;
        var all = el.chips.querySelectorAll('.chip');
        for (var i = 0; i < all.length; i++) {
          all[i].setAttribute('aria-pressed', all[i] === btn ? 'true' : 'false');
        }
        if (typeof btn.scrollIntoView === 'function') {
          try { btn.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' }); } catch (err) { /* 무시 */ }
        }
        paintList();
      });
    }

    if (el.sort) {
      el.sort.addEventListener('click', function (e) {
        if (!e.target.closest) { return; }
        var btn = e.target.closest('.sort-btn');
        if (btn) {
          var menu = el.sort.querySelector('.sort-menu');
          setSortMenu(menu ? menu.hidden : false);
          return;
        }
        var opt = e.target.closest('.sort-opt');
        if (!opt) { return; }
        state.sort = opt.getAttribute('data-sort') || 'popular';
        state.limit = PAGE;
        paintSort();
        paintList();
      });

      /* 바깥을 누르면 드롭다운 닫기 */
      document.addEventListener('click', function (e) {
        var menu = el.sort.querySelector('.sort-menu');
        if (!menu || menu.hidden) { return; }
        if (el.sort.contains(e.target)) { return; }
        setSortMenu(false);
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' || e.key === 'Esc') { setSortMenu(false); }
      });
    }

    if (el.evBtns) {
      el.evBtns.addEventListener('click', function (e) {
        var btn = e.target.closest ? e.target.closest('.evbtn') : null;
        if (!btn) { return; }
        toggleEvent(btn.getAttribute('data-open'), true);
      });
    }

    if (el.more) {
      el.more.addEventListener('click', function () {
        state.limit += PAGE;
        paintList();
      });
    }

    if (el.dealsList) {
      el.dealsList.addEventListener('click', function (e) {
        if (!e.target.closest) { return; }
        if (e.target.closest('[data-reset]')) {
          resetFilters();
          return;
        }
        if (e.target.closest('[data-retry]')) {
          load();
        }
      });
    }

    if (el.shareBtn) {
      el.shareBtn.addEventListener('click', sharePage);
    }

    if (el.toTop) {
      el.toTop.addEventListener('click', function () {
        try {
          window.scrollTo({ top: 0, behavior: 'smooth' });
        } catch (e) {
          window.scrollTo(0, 0);
        }
      });
    }
  }

  /* ---------------- 데이터 불러오기 ---------------- */

  function applyData(raw) {
    var items = normalize(raw);
    state.items = items;
    state.themes = normalizeThemes(raw && raw.themes);
    state.updatedAt = raw && (raw.updatedAt || raw.updated_at) ? (raw.updatedAt || raw.updated_at) : null;
    state.updatedLabel = raw && raw.updatedLabel ? String(raw.updatedLabel) : '';
    state.moreLinks = (raw && raw.moreLinks) ? raw.moreLinks : {};
    state.category = ALL;
    state.sort = 'popular';
    state.limit = PAGE;

    var maxRate = 0;
    for (var i = 0; i < items.length; i++) {
      if (items[i].discountRate > maxRate) { maxRate = items[i].discountRate; }
    }
    state.hasDiscount = maxRate > 0;

    paintDateChip();
    paintHero();
    paintMoreLinks();
    paintChips();
    paintSort();
    paintToday();
    paintTop3();
    paintEvents();
    paintList();
  }

  function load() {
    if (el.dealsList) { el.dealsList.setAttribute('aria-busy', 'true'); }
    paintSkeleton();

    /* 미리보기 미니앱: 네트워크 없이 내장된 데이터(preview-data.js)를 그대로 쓴다 */
    if (window.__PREVIEW_DEALS__) {
      applyData(window.__PREVIEW_DEALS__);
      return;
    }

    fetch(DATA_URL + '?t=' + Date.now(), { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) { throw new Error('HTTP ' + res.status); }
        return res.json();
      })
      .then(function (raw) {
        applyData(raw);
      })
      .catch(function (err) {
        if (window.console && console.warn) { console.warn('[kkuldeal] 불러오기 실패', err); }
        paintError();
      });
  }

  paintDateChip();
  startClock();
  bindEvents();
  bindScrollUi();
  window.setInterval(function () { paintDateChip(); refreshXmasDday(); }, 60 * 1000);
  load();
})();
