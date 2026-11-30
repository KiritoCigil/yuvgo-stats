/* Мини-рантайм для автономной версии дашборда: грузит CSV из /data, считает calc'и, перерисовывает drawings. */
(function () {
  var SRC = { daily: 'data/daily.csv', plan_sales: 'data/plan_sales.csv', providers_daily: 'data/providers_daily.csv', partners_daily: 'data/partners_daily.csv' };
  var rows = {}, status = {}, calcs = [], calcMap = {}, cache = {}, draws = {}, made = new WeakMap(), onDataFns = [], params = {};
  var q = new URLSearchParams(location.search);
  if (/^\d{4}-\d{2}-\d{2}$/.test(q.get('from') || '')) params.from = q.get('from');
  if (/^\d{4}-\d{2}-\d{2}$/.test(q.get('to') || '')) params.to = q.get('to');

  function computeAll() {
    cache = {};
    calcs.forEach(function (c) {
      try {
        var ins = c.inputs.map(function (i) { return window.dash.data(i); });
        if (ins.some(function (x) { return x.status === 'error'; })) { cache[c.id] = { status: 'error', data: null }; return; }
        if (!ins.every(function (x) { return x.status === 'ok'; })) { cache[c.id] = { status: 'loading', data: null }; return; }
        cache[c.id] = { status: 'ok', data: c.fn.apply(null, ins.map(function (x) { return x.data; })) };
      } catch (e) { console.error(c.id, e); cache[c.id] = { status: 'error', data: null }; }
    });
  }
  function runDraw(name) {
    var fn = draws[name]; if (!fn) return;
    document.querySelectorAll('[data-draw="' + name + '"]').forEach(function (el) {
      try {
        if (typeof fn === 'function') fn(el);
        else {
          var m = made.get(el);
          if (!m) { el.replaceChildren(); m = { v: fn.mount ? fn.mount(el) : null }; made.set(el, m); }
          if (fn.update) fn.update(el, m.v);
        }
      } catch (e) { console.error('draw ' + name, e); }
    });
  }
  function drawAll() { onDataFns.forEach(function (f) { try { f(); } catch (e) { console.error(e); } }); Object.keys(draws).forEach(runDraw); }
  function render() { computeAll(); drawAll(); }

  window.dash = {
    data: function (id) {
      if (calcMap[id]) return cache[id] || { status: 'loading', data: null };
      return { status: status[id] || 'loading', data: rows[id] || [], columns: rows[id] && rows[id].columns };
    },
    calc: function (id, o) { o.id = id; calcs.push(o); calcMap[id] = o; },
    loader: function () {},
    params: function () { return Object.assign({}, params); },
    setParams: function (p) {
      Object.assign(params, p);
      try { var u = new URL(location.href); u.searchParams.set('from', params.from); u.searchParams.set('to', params.to); history.replaceState(null, '', u); } catch (e) {}
      render();
    },
    resetParams: function () { params = {}; render(); },
    draw: function (name, fn) { if (fn === undefined) { runDraw(name); return; } draws[name] = fn; },
    onData: function (f) { onDataFns.push(f); },
    refresh: function () {},
    setLink: function () {},
    colors: ['var(--yg-c1)', 'var(--yg-c2)', 'var(--yg-c3)', '#14B8A6', '#F59E0B'],
    _boot: function () {
      Object.keys(SRC).forEach(function (id) {
        d3.csv(SRC[id] + '?v=' + Date.now()).then(function (r) {
          rows[id] = r; status[id] = 'ok';
          if (id === 'daily' && r.length && !(params.from && params.to)) {
            var mx = r[r.length - 1].date; params.from = mx.slice(0, 8) + '01'; params.to = mx;
          }
          render();
        }).catch(function (e) { console.error(id, e); status[id] = 'error'; render(); });
      });
      fetch('data/meta.json?v=' + Date.now()).then(function (r) { return r.json(); }).then(function (m) {
        var el = document.getElementById('upd'); if (!el || !m.updated_at) return;
        var t = new Date(m.updated_at);
        el.textContent = 'Данные обновлены: ' + t.toLocaleString('ru-RU', { timeZone: 'Asia/Tashkent', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' }) + ' (Ташкент) · обновляются автоматически раз в день';
      }).catch(function () {});
      var t; window.addEventListener('resize', function () { clearTimeout(t); t = setTimeout(drawAll, 150); });
      render();
    }
  };
})();
