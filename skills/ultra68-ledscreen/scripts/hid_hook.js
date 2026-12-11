// Ultra68 UniHub WebHID 抓包钩子：在 UniHub 页面里执行。
// 记录写入 window.__hidlog；window.__hidmark('标签') 用来插入操作标记。
(() => {
  if (window.__hidHooked) return 'already hooked, ' + window.__hidlog.length + ' entries';
  window.__hidHooked = true;
  const log = (window.__hidlog = []);
  const hex = (buf) => {
    const u = buf instanceof ArrayBuffer ? new Uint8Array(buf)
      : new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
    return Array.from(u, (b) => b.toString(16).padStart(2, '0')).join('');
  };
  const dev = (d) => d && `${d.vendorId.toString(16).padStart(4, '0')}:${d.productId.toString(16).padStart(4, '0')}`;
  const push = (e) => log.push({ t: Math.round(performance.now()), ...e });
  window.__hidmark = (label) => push({ dir: 'mark', label });
  // 保存抓包记录到下载文件夹
  window.__hidsave = (name = 'ultra68_hidlog.json') => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(log)], { type: 'application/json' }));
    a.download = name;
    a.click();
    return log.length + ' entries saved';
  };

  const P = HIDDevice.prototype;
  const wrap = (name, dir) => {
    const orig = P[name];
    P[name] = function (reportId, data) {
      push({ dir, dev: dev(this), id: reportId, data: data ? hex(data) : undefined });
      const r = orig.apply(this, arguments);
      if (name === 'receiveFeatureReport') {
        return r.then((dv) => { push({ dir: 'featIn', dev: dev(this), id: reportId, data: hex(dv) }); return dv; });
      }
      return r;
    };
  };
  wrap('sendReport', 'out');
  wrap('sendFeatureReport', 'featOut');
  wrap('receiveFeatureReport', 'featReq');

  const seen = new WeakSet();
  const attach = (d) => {
    if (seen.has(d)) return;
    seen.add(d);
    d.addEventListener('inputreport', (ev) => push({ dir: 'in', dev: dev(d), id: ev.reportId, data: hex(ev.data) }));
  };
  const origOpen = P.open;
  P.open = function () {
    attach(this);
    push({ dir: 'open', dev: dev(this), name: this.productName,
      collections: this.collections.map((c) => ({ up: c.usagePage, u: c.usage,
        out: c.outputReports.map((r) => r.reportId), feat: c.featureReports.map((r) => r.reportId),
        inp: c.inputReports.map((r) => r.reportId) })) });
    return origOpen.apply(this, arguments);
  };
  navigator.hid.getDevices().then((ds) => ds.forEach(attach));
  return 'hooked';
})();
