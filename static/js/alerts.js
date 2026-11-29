(() => {
  'use strict';

  const POLL_INTERVAL_MS = 60000;
  const SEVERITY_ORDER = { critical: 0, warning: 1, info: 2 };
  const SEVERITY_LABELS = {
    critical: 'Nghiêm trọng',
    warning: 'Cảnh báo',
    info: 'Thông tin',
  };

  /* ------------------------------------------------------------------
   * Pure helpers (exported for Node unit tests)
   * ------------------------------------------------------------------ */
  function diffPlateChars(sourcePlate, targetPlate) {
    const src = String(sourcePlate || '');
    const tgt = String(targetPlate || '');
    const maxLen = Math.max(src.length, tgt.length);
    const left = [];
    const right = [];
    for (let i = 0; i < maxLen; i += 1) {
      const a = src[i] || '';
      const b = tgt[i] || '';
      const diff = a.toUpperCase() !== b.toUpperCase();
      if (a) left.push({ char: a, changed: diff });
      if (b) right.push({ char: b, changed: diff });
    }
    return { left, right };
  }

  function sortAlerts(alerts) {
    if (!Array.isArray(alerts)) return [];
    return alerts.slice().sort((a, b) => {
      const sa = SEVERITY_ORDER[a && a.severity] ?? 9;
      const sb = SEVERITY_ORDER[b && b.severity] ?? 9;
      if (sa !== sb) return sa - sb;
      return String((a && a.type) || '').localeCompare(String((b && b.type) || ''));
    });
  }

  function filterAlerts(alerts, filters) {
    if (!Array.isArray(alerts)) return [];
    const f = filters || {};
    const typeFilter = f.type || 'all';
    const sevFilter = f.severity || 'all';
    return alerts.filter((item) => {
      if (!item) return false;
      if (typeFilter !== 'all' && item.type !== typeFilter) return false;
      if (sevFilter !== 'all' && item.severity !== sevFilter) return false;
      return true;
    });
  }

  function formatRelativeTime(isoString, nowMs) {
    if (!isoString) return '';
    const t = Date.parse(isoString);
    if (Number.isNaN(t)) return '';
    const ref = typeof nowMs === 'number' ? nowMs : Date.now();
    const diffSec = Math.max(0, Math.floor((ref - t) / 1000));
    if (diffSec < 60) return 'Vừa xong';
    const diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) return diffMin + ' phút trước';
    const diffHours = Math.floor(diffMin / 60);
    if (diffHours < 24) return diffHours + ' giờ trước';
    const diffDays = Math.floor(diffHours / 24);
    return diffDays + ' ngày trước';
  }

  function validateAlertSettings(values, limits) {
    const lim = limits || {};
    const hRange = Array.isArray(lim.long_stay_hours) ? lim.long_stay_hours : [1, 720];
    const cRange = Array.isArray(lim.capacity_percent) ? lim.capacity_percent : [50, 100];
    const hours = Number(values.long_stay_hours);
    const cap = Number(values.capacity_percent);
    if (!Number.isInteger(hours) || hours < hRange[0] || hours > hRange[1]) {
      return {
        ok: false,
        error: `Số giờ lưu bãi phải là số nguyên từ ${hRange[0]} đến ${hRange[1]}.`,
      };
    }
    if (!Number.isInteger(cap) || cap < cRange[0] || cap > cRange[1]) {
      return {
        ok: false,
        error: `Ngưỡng gần đầy phải là số nguyên từ ${cRange[0]} đến ${cRange[1]} (%).`,
      };
    }
    return {
      ok: true,
      payload: {
        long_stay_hours: hours,
        capacity_percent: cap,
        plate_mismatch_enabled: Boolean(values.plate_mismatch_enabled),
      },
    };
  }

  function getAlertTargetUrl(item) {
    if (!item) return null;
    if (item.type === 'long_stay' || item.kind === 'slot_record_mismatch') {
      if (item.slot) return `/parking?slot=${encodeURIComponent(item.slot)}`;
      if (item.plate) return `/parking?q=${encodeURIComponent(item.plate)}`;
      return '/parking';
    }
    if (item.type === 'capacity') {
      return item.area ? `/parking?area=${encodeURIComponent(item.area)}` : '/parking';
    }
    if (item.type === 'plate_mismatch') {
      return item.plate ? `/history?plate=${encodeURIComponent(item.plate)}` : '/history';
    }
    return null;
  }

  function getAlertActionLabel(item) {
    if (!item) return '';
    if (item.type === 'long_stay' || item.type === 'capacity' || item.kind === 'slot_record_mismatch') {
      return 'Xử lý tại Bãi đỗ →';
    }
    if (item.type === 'plate_mismatch') {
      return 'Xem lịch sử →';
    }
    return '';
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
      diffPlateChars,
      sortAlerts,
      filterAlerts,
      formatRelativeTime,
      validateAlertSettings,
      getAlertTargetUrl,
    };
  }

  if (typeof document === 'undefined' || typeof window === 'undefined') {
    return;
  }

  /* ------------------------------------------------------------------
   * DOM Helpers (no innerHTML with raw API strings)
   * ------------------------------------------------------------------ */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clearNode(node) {
    while (node && node.firstChild) node.removeChild(node.firstChild);
  }

  function makeTypeSvg(type) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('width', '16');
    svg.setAttribute('height', '16');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');

    if (type === 'long_stay') {
      const c = document.createElementNS(ns, 'circle');
      c.setAttribute('cx', '12'); c.setAttribute('cy', '12'); c.setAttribute('r', '9');
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', 'M12 7v5l3 2');
      svg.appendChild(c); svg.appendChild(p);
    } else if (type === 'capacity') {
      const p1 = document.createElementNS(ns, 'path');
      p1.setAttribute('d', 'M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z');
      const p2 = document.createElementNS(ns, 'path');
      p2.setAttribute('d', 'M12 9v4M12 17h.01');
      svg.appendChild(p1); svg.appendChild(p2);
    } else {
      const r = document.createElementNS(ns, 'rect');
      r.setAttribute('x', '3'); r.setAttribute('y', '6'); r.setAttribute('width', '18'); r.setAttribute('height', '12'); r.setAttribute('rx', '2');
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', 'M7 12h10');
      svg.appendChild(r); svg.appendChild(p);
    }
    return svg;
  }

  function renderPlateChips(srcPlate, tgtPlate) {
    const wrap = el('span', 'op-plate-compare');
    const diff = diffPlateChars(srcPlate, tgtPlate);

    const chipA = el('span', 'op-plate-chip');
    diff.left.forEach((item) => {
      chipA.appendChild(item.changed ? el('span', 'op-char-diff', item.char) : document.createTextNode(item.char));
    });

    const arrow = el('span', '', '→');

    const chipB = el('span', 'op-plate-chip');
    diff.right.forEach((item) => {
      chipB.appendChild(item.changed ? el('span', 'op-char-diff', item.char) : document.createTextNode(item.char));
    });

    wrap.appendChild(chipA);
    wrap.appendChild(arrow);
    wrap.appendChild(chipB);
    return wrap;
  }

  /* ------------------------------------------------------------------
   * Shared State & Single Poller
   * ------------------------------------------------------------------ */
  const state = {
    data: null,
    disconnected: false,
    activeTab: 'open', // 'open' | 'acknowledged'
    filterType: 'all',
    filterSeverity: 'all',
    ackEvents: [],
    ackEventsLoading: false,
    limits: { long_stay_hours: [1, 720], capacity_percent: [50, 100] },
    timerId: null,
  };

  async function postJson(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify(body || {}),
    });
    let json = null;
    try { json = await res.json(); } catch (_) {}
    return { status: res.status, ok: res.ok, json };
  }

  async function acknowledgeEvent(eventId, note, onDone) {
    try {
      const { ok, json } = await postJson(`/api/alerts/${eventId}/ack`, { note: note || '' });
      if (!ok || !json || !json.ok) {
        return { ok: false, error: (json && json.error) || 'Không thể đánh dấu đã xử lý.' };
      }
      if (state.data && Array.isArray(state.data.alerts)) {
        state.data.alerts = state.data.alerts.filter((a) => a.event_id !== eventId);
        recomputeCounts();
      }
      renderAll();
      await fetchAlerts();
      if (state.activeTab === 'acknowledged') {
        await fetchAcknowledgedEvents();
      }
      if (onDone) onDone();
      return { ok: true };
    } catch (_) {
      return { ok: false, error: 'Lỗi kết nối máy chủ.' };
    }
  }

  function recomputeCounts() {
    if (!state.data || !Array.isArray(state.data.alerts)) return;
    const c = { total: 0, critical: 0, warning: 0, info: 0, long_stay: 0, capacity: 0, plate_mismatch: 0 };
    state.data.alerts.forEach((a) => {
      c.total += 1;
      if (a.severity in c) c[a.severity] += 1;
      if (a.type in c) c[a.type] += 1;
    });
    state.data.counts = c;
  }

  function buildAckControl(alertItem) {
    const wrap = el('div', 'op-notif-actions');
    const btn = el('button', 'op-ack-btn', 'Đã xử lý');
    btn.type = 'button';

    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      if (wrap.querySelector('.op-ack-inline')) return;

      const formBox = el('div', 'op-ack-inline');
      const input = el('input');
      input.type = 'text';
      input.maxLength = 500;
      input.placeholder = 'Ghi chú xử lý (tùy chọn)...';
      input.setAttribute('aria-label', 'Ghi chú xử lý cảnh báo');

      const submit = el('button', 'op-ack-submit', 'Xác nhận');
      submit.type = 'button';
      const cancel = el('button', 'op-ack-cancel', 'Hủy');
      cancel.type = 'button';
      const errNode = el('small', 'op-ack-err');
      errNode.style.color = '#d13b47';
      errNode.style.width = '100%';
      errNode.hidden = true;

      cancel.addEventListener('click', (ev) => {
        ev.stopPropagation();
        formBox.remove();
        btn.hidden = false;
      });

      submit.addEventListener('click', async (ev) => {
        ev.stopPropagation();
        submit.disabled = true;
        errNode.hidden = true;
        const result = await acknowledgeEvent(alertItem.event_id, input.value.trim());
        if (!result.ok) {
          errNode.textContent = result.error;
          errNode.hidden = false;
          submit.disabled = false;
        }
      });

      btn.hidden = true;
      formBox.appendChild(input);
      formBox.appendChild(submit);
      formBox.appendChild(cancel);
      formBox.appendChild(errNode);
      wrap.appendChild(formBox);
      input.focus();
    });

    wrap.appendChild(btn);
    return wrap;
  }

  /* ------------------------------------------------------------------
   * 3.1 Bell & Popover
   * ------------------------------------------------------------------ */
  function renderBell() {
    const badge = document.getElementById('alert-bell-badge');
    const list = document.getElementById('op-notif-list');
    const connBadge = document.getElementById('op-notif-conn');
    const totalPill = document.getElementById('op-notif-count-pill');

    if (connBadge) connBadge.hidden = !state.disconnected;

    const counts = (state.data && state.data.counts) || { total: 0, critical: 0, warning: 0 };
    const alerts = sortAlerts((state.data && state.data.alerts) || []);

    if (badge) {
      if (counts.total > 0) {
        badge.hidden = false;
        badge.textContent = counts.total > 99 ? '99+' : String(counts.total);
        badge.classList.remove('is-critical', 'is-warning', 'is-info');
        if (counts.critical > 0) badge.classList.add('is-critical');
        else if (counts.warning > 0) badge.classList.add('is-warning');
        else badge.classList.add('is-info');
      } else {
        badge.hidden = true;
        badge.textContent = '';
      }
    }

    if (totalPill) {
      totalPill.textContent = String(counts.total || 0);
    }

    if (!list) return;
    clearNode(list);
    if (!alerts.length) {
      list.appendChild(el('div', 'op-empty-state', 'Không có cảnh báo vận hành nào đang mở.'));
      return;
    }

    alerts.slice(0, 10).forEach((item) => {
      const row = el('div', 'op-notif-item');
      const iconBox = el('span', `op-notif-icon is-${item.severity || 'info'}`);
      iconBox.appendChild(makeTypeSvg(item.type));

      const body = el('div', 'op-notif-body');
      const targetUrl = getAlertTargetUrl(item);
      const actionLabel = getAlertActionLabel(item);
      const contentWrap = targetUrl ? el('a', 'op-notif-link') : el('div', '');
      if (targetUrl) contentWrap.href = targetUrl;

      const titleRow = el('div', 'op-notif-title-row');
      titleRow.appendChild(el('span', 'op-notif-title', item.title || 'Cảnh báo'));
      if (item.since) {
        titleRow.appendChild(el('span', 'op-notif-time', formatRelativeTime(item.since)));
      }
      contentWrap.appendChild(titleRow);
      contentWrap.appendChild(el('div', 'op-notif-msg', item.message || ''));
      if (targetUrl && actionLabel) {
        contentWrap.appendChild(el('div', 'op-notif-go', actionLabel));
      }
      body.appendChild(contentWrap);

      if (item.acknowledgeable && item.event_id) {
        body.appendChild(buildAckControl(item));
      }

      row.appendChild(iconBox);
      row.appendChild(body);
      list.appendChild(row);
    });
  }

  /* ------------------------------------------------------------------
   * 3.2 Dashboard Section
   * ------------------------------------------------------------------ */
  function renderDashboardSection() {
    const section = document.getElementById('op-alerts-section');
    if (!section) return;

    const connEl = document.getElementById('op-alerts-conn-status');
    if (connEl) connEl.hidden = !state.disconnected;

    const gearBtn = document.getElementById('op-alerts-settings-btn');
    if (gearBtn) {
      gearBtn.hidden = !(state.data && state.data.can_configure === true);
    }

    const counts = (state.data && state.data.counts) || { long_stay: 0, capacity: 0, plate_mismatch: 0 };
    const mapCount = {
      long_stay: document.getElementById('op-count-long-stay'),
      capacity: document.getElementById('op-count-capacity'),
      plate_mismatch: document.getElementById('op-count-plate'),
    };
    Object.keys(mapCount).forEach((k) => {
      if (mapCount[k]) mapCount[k].textContent = String(counts[k] || 0);
    });

    section.querySelectorAll('.op-summary-card[data-alert-type]').forEach((card) => {
      card.classList.toggle('is-selected', card.dataset.alertType === state.filterType);
    });

    const filtersBar = document.getElementById('op-alerts-filters');
    if (filtersBar) filtersBar.hidden = state.activeTab !== 'open';

    const listEl = document.getElementById('op-alerts-list');
    if (!listEl) return;
    clearNode(listEl);

    if (state.activeTab === 'acknowledged') {
      if (state.ackEventsLoading) {
        listEl.appendChild(el('div', 'op-empty-state', 'Đang tải danh sách đã xử lý...'));
        return;
      }
      if (!state.ackEvents.length) {
        listEl.appendChild(el('div', 'op-empty-state', 'Chưa có sự kiện biển số nào được đánh dấu đã xử lý.'));
        return;
      }
      state.ackEvents.forEach((ev) => {
        const row = el('div', 'op-alert-row is-info');
        const top = el('div', 'op-alert-top');
        const main = el('div', 'op-alert-main');
        main.appendChild(el('span', 'op-severity-badge is-info', 'Đã xử lý'));
        main.appendChild(el('span', 'op-alert-title', ev.title || 'Biển số không khớp'));
        top.appendChild(main);

        const meta = el('div', 'op-alert-meta');
        if (ev.acknowledged_by) meta.appendChild(el('span', '', `Người xử lý: ${ev.acknowledged_by}`));
        if (ev.acknowledged_at) meta.appendChild(el('span', '', formatRelativeTime(ev.acknowledged_at) || ev.acknowledged_at));
        top.appendChild(meta);
        row.appendChild(top);

        row.appendChild(el('div', 'op-alert-msg', ev.message || ''));

        const details = el('div', 'op-alert-details');
        if (ev.detected_plate && ev.plate) {
          details.appendChild(renderPlateChips(ev.detected_plate, ev.plate));
        } else if (ev.plate && ev.expected_plate) {
          details.appendChild(renderPlateChips(ev.plate, ev.expected_plate));
        }
        if (ev.gate) details.appendChild(el('span', '', `Cổng: ${ev.gate}`));
        if (ev.ack_note) details.appendChild(el('span', '', `Ghi chú: ${ev.ack_note}`));
        if (details.childNodes.length) row.appendChild(details);

        listEl.appendChild(row);
      });
      return;
    }

    const alerts = filterAlerts(sortAlerts((state.data && state.data.alerts) || []), {
      type: state.filterType,
      severity: state.filterSeverity,
    });

    if (!alerts.length) {
      listEl.appendChild(el('div', 'op-empty-state', 'Không có cảnh báo phù hợp với bộ lọc hiện tại.'));
      return;
    }

    alerts.forEach((item) => {
      const sev = item.severity || 'info';
      const row = el('div', `op-alert-row is-${sev}`);
      const top = el('div', 'op-alert-top');

      const main = el('div', 'op-alert-main');
      main.appendChild(el('span', `op-severity-badge is-${sev}`, SEVERITY_LABELS[sev] || sev));
      main.appendChild(el('span', 'op-alert-title', item.title || 'Cảnh báo'));
      top.appendChild(main);

      const meta = el('div', 'op-alert-meta');
      if (item.gate) meta.appendChild(el('span', '', `Cổng: ${item.gate}`));
      if (item.since) meta.appendChild(el('span', '', formatRelativeTime(item.since)));
      top.appendChild(meta);
      row.appendChild(top);

      row.appendChild(el('div', 'op-alert-msg', item.message || ''));

      const details = el('div', 'op-alert-details');
      if (item.type === 'long_stay') {
        if (item.plate) details.appendChild(el('strong', '', item.plate));
        if (item.slot || item.area) {
          details.appendChild(el('span', '', `Vị trí: ${item.slot || '?'} (Khu ${item.area || '?'})`));
        }
        if (item.since) details.appendChild(el('span', '', `Giờ vào: ${item.since.replace('T', ' ')}`));
        if (item.duration_hours != null) details.appendChild(el('span', '', `Thời lượng: ${item.duration_hours} giờ`));
        if (item.plate) {
          const parkingLink = el('a', 'op-history-link', 'Xử lý tại Bãi đỗ →');
          parkingLink.href = getAlertTargetUrl(item);
          details.appendChild(parkingLink);
          const link = el('a', 'op-history-link', 'Xem lịch sử →');
          link.href = `/history?plate=${encodeURIComponent(item.plate)}`;
          details.appendChild(link);
        }
      } else if (item.type === 'capacity') {
        const progWrap = el('div', 'op-cap-progress-wrap');
        const track = el('div', 'op-cap-track');
        const fill = el('div', `op-cap-fill${sev === 'critical' ? ' is-critical' : ''}`);
        const pct = Math.min(100, Math.max(0, Number(item.percent) || 0));
        fill.style.width = pct + '%';
        track.appendChild(fill);
        if (item.threshold != null) {
          const mark = el('div', 'op-cap-threshold-mark');
          mark.style.left = Math.min(100, Math.max(0, Number(item.threshold))) + '%';
          mark.title = `Ngưỡng cảnh báo: ${item.threshold}%`;
          track.appendChild(mark);
        }
        progWrap.appendChild(track);
        progWrap.appendChild(el('strong', '', `${pct}%`));
        details.appendChild(progWrap);
        details.appendChild(el('span', '', `${item.occupied}/${item.usable} ô có xe · ${item.free} trống · ${item.maintenance || 0} bảo trì`));
        const capLink = el('a', 'op-history-link', 'Xem bãi đỗ →');
        capLink.href = getAlertTargetUrl(item);
        details.appendChild(capLink);
      } else if (item.type === 'plate_mismatch') {
        if (item.detected_plate && item.plate) {
          details.appendChild(renderPlateChips(item.detected_plate, item.plate));
        } else if (item.plate && item.expected_plate) {
          details.appendChild(renderPlateChips(item.plate, item.expected_plate));
        } else if (item.plate) {
          details.appendChild(el('strong', '', item.plate));
        }
        if (item.direction) {
          details.appendChild(el('span', '', item.direction === 'entry' ? 'Chiều: Xe vào' : 'Chiều: Xe ra'));
        }
        const targetUrl = getAlertTargetUrl(item);
        if (targetUrl) {
          const pLink = el('a', 'op-history-link', getAlertActionLabel(item));
          pLink.href = targetUrl;
          details.appendChild(pLink);
        }
      }

      if (details.childNodes.length) row.appendChild(details);
      if (item.acknowledgeable && item.event_id) {
        row.appendChild(buildAckControl(item));
      }
      listEl.appendChild(row);
    });
  }

  /* ------------------------------------------------------------------
   * 3.4 Gate Capacity Strip
   * ------------------------------------------------------------------ */
  function renderGateCapacityStrip() {
    const strip = document.getElementById('gate-capacity-strip');
    if (!strip) return;
    clearNode(strip);

    const alerts = sortAlerts((state.data && state.data.alerts) || []).filter((a) => a.type === 'capacity');
    if (!alerts.length) {
      strip.hidden = true;
      return;
    }
    strip.hidden = false;
    alerts.forEach((item) => {
      const div = el('div', `gate-capacity-item${item.severity === 'critical' ? ' is-critical' : ''}`);
      div.appendChild(makeTypeSvg('capacity'));
      div.appendChild(el('span', '', item.message || item.title || 'Khu vực sắp đầy'));
      strip.appendChild(div);
    });
  }

  function renderAll() {
    renderBell();
    renderDashboardSection();
    renderGateCapacityStrip();
  }

  /* ------------------------------------------------------------------
   * Network Calls
   * ------------------------------------------------------------------ */
  async function fetchAlerts() {
    try {
      const res = await fetch('/api/alerts', {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
      });
      if (!res.ok) {
        state.disconnected = true;
        renderAll();
        return;
      }
      const json = await res.json();
      if (json && json.ok) {
        state.data = json;
        state.disconnected = false;
      } else {
        state.disconnected = true;
      }
    } catch (_) {
      state.disconnected = true;
    }
    renderAll();
  }

  async function fetchAcknowledgedEvents() {
    state.ackEventsLoading = true;
    renderDashboardSection();
    try {
      const res = await fetch('/api/alerts/plate-events?status=acknowledged&limit=50', {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
      });
      if (res.ok) {
        const json = await res.json();
        if (json && json.ok && Array.isArray(json.events)) {
          state.ackEvents = json.events;
        }
      }
    } catch (_) {}
    state.ackEventsLoading = false;
    renderDashboardSection();
  }

  /* ------------------------------------------------------------------
   * Settings Dialog
   * ------------------------------------------------------------------ */
  function bindSettingsDialog() {
    const gearBtn = document.getElementById('op-alerts-settings-btn');
    const dialog = document.getElementById('op-alerts-settings-dialog');
    if (!gearBtn || !dialog) return;

    const closeBtn = document.getElementById('op-settings-close');
    const cancelBtn = document.getElementById('op-settings-cancel');
    const form = document.getElementById('op-settings-form');
    const hoursInput = document.getElementById('op-cfg-hours');
    const capInput = document.getElementById('op-cfg-capacity');
    const plateCheck = document.getElementById('op-cfg-plate-enabled');
    const errBox = document.getElementById('op-settings-error');

    function closeDialog() {
      if (typeof dialog.close === 'function' && dialog.open) dialog.close();
      else dialog.hidden = true;
    }

    gearBtn.addEventListener('click', async () => {
      errBox.hidden = true;
      try {
        const res = await fetch('/api/alerts/settings', { credentials: 'same-origin' });
        if (res.ok) {
          const json = await res.json();
          if (json && json.ok) {
            if (json.limits) state.limits = json.limits;
            const s = json.settings || {};
            hoursInput.value = s.long_stay_hours ?? 24;
            capInput.value = s.capacity_percent ?? 85;
            plateCheck.checked = s.plate_mismatch_enabled !== false;
            if (state.limits.long_stay_hours) {
              hoursInput.min = state.limits.long_stay_hours[0];
              hoursInput.max = state.limits.long_stay_hours[1];
            }
            if (state.limits.capacity_percent) {
              capInput.min = state.limits.capacity_percent[0];
              capInput.max = state.limits.capacity_percent[1];
            }
          }
        }
      } catch (_) {}

      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.hidden = false;
    });

    if (closeBtn) closeBtn.addEventListener('click', closeDialog);
    if (cancelBtn) cancelBtn.addEventListener('click', closeDialog);

    if (form) {
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        errBox.hidden = true;
        const check = validateAlertSettings(
          {
            long_stay_hours: hoursInput.value,
            capacity_percent: capInput.value,
            plate_mismatch_enabled: plateCheck.checked,
          },
          state.limits
        );
        if (!check.ok) {
          errBox.textContent = check.error;
          errBox.hidden = false;
          return;
        }
        const { ok, json } = await postJson('/api/alerts/settings', check.payload);
        if (!ok || !json || !json.ok) {
          errBox.textContent = (json && json.error) || 'Không thể lưu cấu hình.';
          errBox.hidden = false;
          return;
        }
        closeDialog();
        await fetchAlerts();
      });
    }
  }

  /* ------------------------------------------------------------------
   * Dashboard Filter & Tab Events
   * ------------------------------------------------------------------ */
  function bindDashboardControls() {
    const section = document.getElementById('op-alerts-section');
    if (!section) return;

    const typeSelect = document.getElementById('op-filter-type');
    const sevSelect = document.getElementById('op-filter-severity');

    section.querySelectorAll('.op-tab-btn[data-alert-tab]').forEach((tabBtn) => {
      tabBtn.addEventListener('click', () => {
        const nextTab = tabBtn.dataset.alertTab;
        if (nextTab === state.activeTab) return;
        state.activeTab = nextTab;
        section.querySelectorAll('.op-tab-btn[data-alert-tab]').forEach((b) => {
          const active = b.dataset.alertTab === state.activeTab;
          b.classList.toggle('is-active', active);
          b.setAttribute('aria-selected', String(active));
        });
        if (state.activeTab === 'acknowledged') {
          fetchAcknowledgedEvents();
        } else {
          renderDashboardSection();
        }
      });
    });

    section.querySelectorAll('.op-summary-card[data-alert-type]').forEach((card) => {
      card.addEventListener('click', () => {
        const t = card.dataset.alertType;
        state.filterType = state.filterType === t ? 'all' : t;
        if (typeSelect) typeSelect.value = state.filterType;
        if (state.activeTab !== 'open') {
          state.activeTab = 'open';
          section.querySelectorAll('.op-tab-btn[data-alert-tab]').forEach((b) => {
            const active = b.dataset.alertTab === 'open';
            b.classList.toggle('is-active', active);
            b.setAttribute('aria-selected', String(active));
          });
        }
        renderDashboardSection();
      });
    });

    if (typeSelect) {
      typeSelect.addEventListener('change', () => {
        state.filterType = typeSelect.value || 'all';
        renderDashboardSection();
      });
    }
    if (sevSelect) {
      sevSelect.addEventListener('change', () => {
        state.filterSeverity = sevSelect.value || 'all';
        renderDashboardSection();
      });
    }
  }

  /* ------------------------------------------------------------------
   * Polling Lifecycle
   * ------------------------------------------------------------------ */
  function startPolling() {
    stopPolling();
    if (document.visibilityState === 'hidden') return;
    state.timerId = window.setInterval(fetchAlerts, POLL_INTERVAL_MS);
  }

  function stopPolling() {
    if (state.timerId !== null) {
      window.clearInterval(state.timerId);
      state.timerId = null;
    }
  }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      stopPolling();
    } else {
      fetchAlerts();
      startPolling();
    }
  });

  function init() {
    const hasBell = Boolean(document.getElementById('notif-btn'));
    const hasDash = Boolean(document.getElementById('op-alerts-section'));
    const hasGate = Boolean(document.getElementById('gate-capacity-strip'));
    if (!hasBell && !hasDash && !hasGate) return;

    bindDashboardControls();
    bindSettingsDialog();
    fetchAlerts();
    startPolling();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
