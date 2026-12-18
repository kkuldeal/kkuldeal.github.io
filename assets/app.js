/* =========================================================
   꿀딜 · 오늘의 특가
   data/deals.json 을 읽어 목록을 그립니다.
   ========================================================= */
(function () {
  'use strict';

  var DATA_URL = 'data/deals.json';
  var ALL = '__all__';

  var state = {
    items: [],
    category: ALL,
    sort: 'discount',
    query: '',
    updatedAt: null,
    maxRate: 0,
    hasDiscount: true,
    busy: true
  };

  var el = {
    dateBadge: document.getElementById('dateBadgeText'),
    timer: document.getElementById('timerClock'),
    statMax: document.getElementById('statMax'),
    statAvg: document.getElementById('statAvg'),
    statCount: document.getElementById('statCount'),
    labelMax: document.getElementById('labelMax'),
    labelAvg: document.getElementById('labelAvg'),
    unitMax: document.getElementById('unitMax'),
    unitAvg: document.getElementById('unitAvg'),
    heroDesc: document.getElementById('heroDesc'),
    grid: document.getElementById('dealsGrid'),
    tabs: document.getElementById('categoryTabs'),
    search: document.getElementById('searchInput'),
    searchClear: document.getElementById('searchClear'),
    sort: document.getElementById('sortSelect'),
    resultLine: document.getElementById('resultLine'),
    updated: document.getElementById('updatedLine'),
    copyYear: document.getElementById('copyYear')
  };

  var fmtNum = new Intl.NumberFormat('ko-KR');
  var DAYS = ['일', '월', '화', '수', '목', '금', '토'];

  /* ---------------- 한국 시간 기준 도우미 ---------------- */

  // 한국 시간(UTC+9)의 연/월/일/시/분/초를 숫자로 돌려준다.
  function kstParts(date) {
    var d = date || new Date();
    var t = new Date(d.getTime() + 9 * 60 * 60 * 1000); // UTC 기준 값에 9시간을 더해 KST 벽시계로 읽는다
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

  function startCountdown() {
    function tick() {
      var p = kstParts();
      var left = 24 * 3600 - (p.hour * 3600 + p.minute * 60 + p.second);
      if (left < 0) { left = 0; }
      var h = Math.floor(left / 3600);
      var m = Math.floor((left % 3600) / 60);
      var s = left % 60;
      el.timer.textContent = pad2(h) + ':' + pad2(m) + ':' + pad2(s);
      if (left >= 0) {
        var wait = 1000 - (new Date().getMilliseconds());
        window.setTimeout(tick, wait);
      }
    }
    tick();
  }

  function paintToday() {
    var p = kstParts();
    var label = p.month + '월 ' + p.day + '일 (' + DAYS[p.weekday] + ') 기준';
    el.dateBadge.textContent = label;
    if (el.copyYear) { el.copyYear.textContent = String(p.year); }
    var badge = document.getElementById('dateBadge');
    if (badge) { badge.setAttribute('title', '한국시간 ' + label); }
  }

  function formatUpdated(iso) {
    if (!iso) { return ''; }
    var d = new Date(iso);
    if (isNaN(d.getTime())) { return ''; }
    var p = kstParts(d);
    return p.year + '년 ' + p.month + '월 ' + p.day + '일 ' + pad2(p.hour) + ':' + pad2(p.minute);
  }

  /* ---------------- 데이터 정리 ---------------- */

  function toInt(value, fallback) {
    var n = Number(value);
    return isFinite(n) ? Math.round(n) : (fallback || 0);
  }

  function normalize(raw) {
    var items = [];
    var list = Array.isArray(raw) ? raw : (raw && raw.items);
    if (!Array.isArray(list)) { return items; }

    for (var i = 0; i < list.length; i++) {
      var it = list[i] || {};
      var price = toInt(it.price != null ? it.price : it.productPrice, 0);
      var was = toInt(it.originalPrice != null ? it.originalPrice : it.original_price, 0);
      var rate = toInt(it.discountRate != null ? it.discountRate : it.discount_rate, 0);

      if (price <= 0) { continue; }
      if (rate <= 0 && was > price) {
        rate = Math.round((1 - price / was) * 100);
      }
      if (was <= price && rate > 0) {
        was = Math.round(price / (1 - rate / 100));
      }

      items.push({
        id: String(it.id != null ? it.id : (it.productId != null ? it.productId : 'item-' + i)),
        order: i,
        name: String(it.name || it.productName || '상품명 없음').trim(),
        price: price,
        originalPrice: was,
        discountRate: Math.max(0, Math.min(99, rate)),
        image: String(it.image || it.productImage || ''),
        category: String(it.category || it.categoryName || '기타').trim() || '기타',
        rocket: !!(it.isRocket || it.rocket),
        freeShipping: !!(it.isFreeShipping || it.freeShipping),
        url: String(it.url || it.productUrl || '')
      });
    }
    return items;
  }

  function pickCategoryCounts(items) {
    var map = {};
    var order = [];
    for (var i = 0; i < items.length; i++) {
      var c = items[i].category;
      if (!map[c]) { map[c] = 0; order.push(c); }
      map[c] += 1;
    }
    order.sort(function (a, b) {
      return (map[b] - map[a]) || a.localeCompare(b, 'ko');
    });
    return order.map(function (name) {
      return { name: name, count: map[name] };
    });
  }

  /* ---------------- 화면 그리기 ---------------- */

  function paintStats(items) {
    if (!items.length) {
      el.statMax.textContent = '-';
      el.statAvg.textContent = '-';
      el.statCount.textContent = '0';
      return;
    }

    var max = 0;
    var sum = 0;
    var minPrice = items[0].price;
    var sumPrice = 0;
    for (var i = 0; i < items.length; i++) {
      var r = items[i].discountRate;
      if (r > max) { max = r; }
      sum += r;
      if (items[i].price < minPrice) { minPrice = items[i].price; }
      sumPrice += items[i].price;
    }

    el.statCount.textContent = String(items.length);

    if (max > 0) {
      /* 할인율 정보가 있는 경우 */
      el.labelMax.textContent = '최대 할인율';
      el.labelAvg.textContent = '평균 할인율';
      el.unitMax.textContent = '%';
      el.unitAvg.textContent = '%';
      el.statMax.textContent = String(max);
      el.statAvg.textContent = String(Math.round(sum / items.length));
    } else {
      /* 할인율 정보가 없으면 가격으로 보여 준다 */
      el.labelMax.textContent = '최저가';
      el.labelAvg.textContent = '평균가';
      el.unitMax.textContent = '원';
      el.unitAvg.textContent = '원';
      el.statMax.textContent = fmtNum.format(minPrice);
      el.statAvg.textContent = fmtNum.format(Math.round(sumPrice / items.length));
    }
  }

  function paintTabs(items) {
    var cats = pickCategoryCounts(items);
    var frag = document.createDocumentFragment();

    var allBtn = makeTab('전체', ALL, items.length);
    frag.appendChild(allBtn);

    for (var i = 0; i < cats.length; i++) {
      frag.appendChild(makeTab(cats[i].name, cats[i].name, cats[i].count));
    }

    el.tabs.innerHTML = '';
    el.tabs.appendChild(frag);
  }

  function makeTab(label, value, count) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'tab' + (state.category === value ? ' is-active' : '');
    b.setAttribute('role', 'tab');
    b.setAttribute('aria-selected', state.category === value ? 'true' : 'false');
    b.setAttribute('data-category', value);
    b.appendChild(document.createTextNode(label));
    if (typeof count === 'number') {
      var n = document.createElement('span');
      n.className = 'tab-num';
      n.textContent = String(count);
      b.appendChild(n);
    }
    return b;
  }

  function visibleItems() {
    var q = state.query.trim().toLowerCase();
    var out = state.items.filter(function (it) {
      if (state.category !== ALL && it.category !== state.category) { return false; }
      if (q) {
        var hay = (it.name + ' ' + it.category).toLowerCase();
        if (hay.indexOf(q) === -1) { return false; }
      }
      return true;
    });

    out.sort(function (a, b) {
      if (state.sort === 'price') {
        return (a.price - b.price) || (a.order - b.order);
      }
      if (state.sort === 'discount') {
        if (!state.hasDiscount) { return a.order - b.order; }
        return (b.discountRate - a.discountRate) || (a.price - b.price);
      }
      return a.order - b.order;
    });
    return out;
  }

  function won(n) {
    return fmtNum.format(n) + '원';
  }

  function makeCard(item, index) {
    var card = document.createElement('article');
    card.className = 'card';

    /* 이미지 */
    var thumb = document.createElement('div');
    thumb.className = 'thumb';

    var rank = document.createElement('span');
    rank.className = 'rank';
    rank.textContent = String(index + 1);
    thumb.appendChild(rank);

    if (item.discountRate > 0) {
      var off = document.createElement('span');
      off.className = 'badge-off';
      off.appendChild(document.createTextNode(String(item.discountRate)));
      var pct = document.createElement('span');
      pct.className = 'pct';
      pct.textContent = '%';
      off.appendChild(pct);
      thumb.appendChild(off);
    } else {
      var deal = document.createElement('span');
      deal.className = 'badge-off badge-deal';
      deal.textContent = '특가';
      thumb.appendChild(deal);
    }

    var fallback = document.createElement('div');
    fallback.className = 'thumb-fallback';
    fallback.textContent = '이미지 준비 중';
    thumb.appendChild(fallback);

    if (item.image) {
      var img = document.createElement('img');
      img.loading = index < 4 ? 'eager' : 'lazy';
      img.decoding = 'async';
      img.alt = item.name;
      img.referrerPolicy = 'no-referrer';
      img.addEventListener('load', function () { fallback.style.display = 'none'; });
      img.addEventListener('error', function () { img.remove(); });
      img.src = item.image;
      thumb.appendChild(img);
    }

    /* 본문 */
    var body = document.createElement('div');
    body.className = 'card-body';

    var cat = document.createElement('p');
    cat.className = 'card-cat';
    cat.textContent = item.category;
    body.appendChild(cat);

    var name = document.createElement('h3');
    name.className = 'card-name';
    name.textContent = item.name;
    body.appendChild(name);

    var priceRow = document.createElement('p');
    priceRow.className = 'price-row';
    var now = document.createElement('span');
    now.className = 'price-now';
    now.textContent = won(item.price);
    priceRow.appendChild(now);
    if (item.originalPrice > item.price) {
      var was = document.createElement('span');
      was.className = 'price-was';
      was.textContent = won(item.originalPrice);
      priceRow.appendChild(was);
    }
    body.appendChild(priceRow);

    var chips = document.createElement('p');
    chips.className = 'chips';
    if (item.rocket) {
      chips.appendChild(makeChip('로켓배송', 'chip-rocket'));
    }
    if (item.freeShipping) {
      chips.appendChild(makeChip('무료배송', 'chip-free'));
    }
    body.appendChild(chips);

    var cta = document.createElement('div');
    cta.className = 'card-cta';
    var a = document.createElement('a');
    a.href = item.url || ('https://www.coupang.com/np/search?q=' + encodeURIComponent(item.name));
    a.target = '_blank';
    a.rel = 'noopener noreferrer sponsored nofollow';
    a.appendChild(document.createTextNode('쿠팡에서 보기'));
    var arrow = document.createElement('span');
    arrow.className = 'arrow';
    arrow.setAttribute('aria-hidden', 'true');
    arrow.textContent = '↗';
    a.appendChild(arrow);
    a.setAttribute('aria-label', item.name + ' 쿠팡에서 보기 (새 창)');
    cta.appendChild(a);
    body.appendChild(cta);

    card.appendChild(thumb);
    card.appendChild(body);
    return card;
  }

  function makeChip(label, cls) {
    var s = document.createElement('span');
    s.className = 'chip ' + cls;
    s.textContent = label;
    return s;
  }

  function paintList() {
    var list = visibleItems();
    el.grid.setAttribute('aria-busy', 'false');

    if (!list.length) {
      el.grid.innerHTML = '';
      var box = document.createElement('div');
      box.className = 'state';
      if (!state.items.length) {
        box.innerHTML = '<strong>아직 특가 목록이 비어 있어요</strong>조금 뒤에 다시 열어 봐 주세요.';
      } else {
        box.innerHTML = '<strong>조건에 맞는 상품이 없어요</strong>검색어나 카테고리를 바꿔 보세요.';
        var reset = document.createElement('button');
        reset.type = 'button';
        reset.className = 'retry';
        reset.textContent = '필터 초기화';
        reset.addEventListener('click', resetFilters);
        box.appendChild(reset);
      }
      el.grid.appendChild(box);
      el.resultLine.hidden = true;
      return;
    }

    var frag = document.createDocumentFragment();
    for (var i = 0; i < list.length; i++) {
      frag.appendChild(makeCard(list[i], i));
    }
    el.grid.innerHTML = '';
    el.grid.appendChild(frag);

    var label = '총 ' + list.length + '개';
    if (state.category !== ALL) { label += ' · ' + state.category; }
    if (state.query.trim()) { label += ' · "' + state.query.trim() + '" 검색'; }
    el.resultLine.textContent = label;
    el.resultLine.hidden = false;
  }

  function resetFilters() {
    state.query = '';
    state.category = ALL;
    el.search.value = '';
    el.searchClear.hidden = true;
    paintTabs(state.items);
    paintList();
  }

  function paintSkeleton() {
    var frag = document.createDocumentFragment();
    for (var i = 0; i < 6; i++) {
      var sk = document.createElement('div');
      sk.className = 'skeleton';
      sk.innerHTML = '<div class="sk-img"></div><div class="sk-line"></div><div class="sk-line short"></div>';
      frag.appendChild(sk);
    }
    el.grid.innerHTML = '';
    el.grid.appendChild(frag);
  }

  function paintError() {
    el.grid.setAttribute('aria-busy', 'false');
    el.grid.innerHTML = '';
    var box = document.createElement('div');
    box.className = 'state';
    box.innerHTML = '<strong>특가 목록을 불러오지 못했어요</strong>인터넷 연결을 확인하고 다시 시도해 주세요.';
    var retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'retry';
    retry.textContent = '다시 불러오기';
    retry.addEventListener('click', load);
    box.appendChild(retry);
    el.grid.appendChild(box);
  }

  /* ---------------- 이벤트 ---------------- */

  function bindEvents() {
    el.tabs.addEventListener('click', function (e) {
      var btn = e.target.closest ? e.target.closest('.tab') : null;
      if (!btn) { return; }
      state.category = btn.getAttribute('data-category') || ALL;
      paintTabs(state.items);
      paintList();
      var active = el.tabs.querySelector('.tab.is-active');
      if (active && active.scrollIntoView) {
        active.scrollIntoView({ block: 'nearest', inline: 'center' });
      }
    });

    el.sort.addEventListener('change', function () {
      state.sort = el.sort.value === 'price' ? 'price' : 'discount';
      paintList();
    });

    var timer = null;
    el.search.addEventListener('input', function () {
      var v = el.search.value;
      el.searchClear.hidden = v.length === 0;
      if (timer) { window.clearTimeout(timer); }
      timer = window.setTimeout(function () {
        state.query = v;
        paintList();
      }, 180);
    });

    el.search.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); }
    });

    el.searchClear.addEventListener('click', function () {
      el.search.value = '';
      el.searchClear.hidden = true;
      state.query = '';
      paintList();
      el.search.focus();
    });
  }

  /* ---------------- 시작 ---------------- */

  /*
    쿠팡 파트너스 응답에 할인율(discountRate)이 없는 경우가 있어,
    그때는 화면 문구와 정렬을 가격 중심으로 바꿔 준다.
  */
  function adaptToData() {
    var firstOption = el.sort.querySelector('option[value="discount"]');
    if (state.hasDiscount) {
      if (firstOption) { firstOption.textContent = '할인율 높은 순'; }
      if (el.heroDesc) { el.heroDesc.textContent = '할인율 높은 순으로 정리했어요. 마음에 드는 건 오늘 안에 담으세요.'; }
      return;
    }
    if (firstOption) { firstOption.textContent = '추천 순'; }
    if (el.heroDesc) { el.heroDesc.textContent = '오늘 골드박스에 올라온 특가를 한자리에 모았어요. 마음에 드는 건 오늘 안에 담으세요.'; }
  }

  function load() {
    state.busy = true;
    el.grid.setAttribute('aria-busy', 'true');
    paintSkeleton();

    fetch(DATA_URL + '?t=' + Date.now(), { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) { throw new Error('HTTP ' + res.status); }
        return res.json();
      })
      .then(function (raw) {
        var items = normalize(raw);
        state.items = items;
        state.updatedAt = raw && (raw.updatedAt || raw.updated_at) ? (raw.updatedAt || raw.updated_at) : null;
        state.busy = false;

        state.maxRate = 0;
        for (var i = 0; i < items.length; i++) {
          if (items[i].discountRate > state.maxRate) { state.maxRate = items[i].discountRate; }
        }
        state.hasDiscount = state.maxRate > 0;
        adaptToData();

        paintStats(items);
        paintTabs(items);
        paintList();

        var when = formatUpdated(state.updatedAt);
        el.updated.textContent = when ? '마지막 갱신: ' + when + ' (한국시간)' : '';
      })
      .catch(function (err) {
        state.busy = false;
        if (window.console && console.warn) { console.warn('[kkuldeal] 불러오기 실패', err); }
        paintError();
      });
  }

  paintToday();
  startCountdown();
  bindEvents();
  window.setInterval(paintToday, 60 * 1000);
  load();
})();
