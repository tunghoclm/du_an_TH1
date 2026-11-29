const { test } = require('node:test');
const assert = require('node:assert/strict');
const alerts = require('../static/js/alerts.js');

test('diffPlateChars highlights differing characters between plates', () => {
    const res = alerts.diffPlateChars('51F-12345', '51F-12845');
    assert.equal(res.left.length, 9);
    assert.equal(res.right.length, 9);
    assert.equal(res.left[6].char, '3');
    assert.equal(res.left[6].changed, true);
    assert.equal(res.right[6].char, '8');
    assert.equal(res.right[6].changed, true);
    assert.equal(res.left[0].changed, false);
});

test('sortAlerts orders critical before warning and info', () => {
    const list = [
        { id: '1', severity: 'info', type: 'plate_mismatch' },
        { id: '2', severity: 'warning', type: 'long_stay' },
        { id: '3', severity: 'critical', type: 'capacity' },
    ];
    const sorted = alerts.sortAlerts(list);
    assert.deepEqual(sorted.map((x) => x.id), ['3', '2', '1']);
});

test('filterAlerts filters by type and severity', () => {
    const list = [
        { id: 'a', type: 'capacity', severity: 'critical' },
        { id: 'b', type: 'long_stay', severity: 'warning' },
        { id: 'c', type: 'plate_mismatch', severity: 'warning' },
    ];
    assert.deepEqual(
        alerts.filterAlerts(list, { type: 'long_stay', severity: 'all' }).map((x) => x.id),
        ['b']
    );
    assert.deepEqual(
        alerts.filterAlerts(list, { type: 'all', severity: 'warning' }).map((x) => x.id),
        ['b', 'c']
    );
    assert.deepEqual(
        alerts.filterAlerts(list, { type: 'capacity', severity: 'warning' }),
        []
    );
});

test('formatRelativeTime returns Vietnamese relative labels', () => {
    const base = Date.parse('2026-11-27T10:00:00');
    assert.equal(alerts.formatRelativeTime('2026-11-27T09:59:30', base), 'Vừa xong');
    assert.equal(alerts.formatRelativeTime('2026-11-27T09:45:00', base), '15 phút trước');
    assert.equal(alerts.formatRelativeTime('2026-11-27T07:00:00', base), '3 giờ trước');
    assert.equal(alerts.formatRelativeTime('2026-11-25T10:00:00', base), '2 ngày trước');
});

test('validateAlertSettings checks integer bounds and returns payload', () => {
    const limits = { long_stay_hours: [1, 720], capacity_percent: [50, 100] };
    assert.equal(alerts.validateAlertSettings({ long_stay_hours: '0', capacity_percent: '85' }, limits).ok, false);
    assert.equal(alerts.validateAlertSettings({ long_stay_hours: '24', capacity_percent: '49' }, limits).ok, false);
    assert.equal(alerts.validateAlertSettings({ long_stay_hours: '1.5', capacity_percent: '85' }, limits).ok, false);
    const valid = alerts.validateAlertSettings(
        { long_stay_hours: '12', capacity_percent: '90', plate_mismatch_enabled: true },
        limits
    );
    assert.equal(valid.ok, true);
    assert.deepEqual(valid.payload, {
        long_stay_hours: 12,
        capacity_percent: 90,
        plate_mismatch_enabled: true,
    });
});

test('getAlertTargetUrl routes long_stay, capacity, and slot mismatch to /parking', () => {
    assert.equal(alerts.getAlertTargetUrl({ type: 'long_stay', slot: 'A01', plate: '51F-86688' }), '/parking?slot=A01');
    assert.equal(alerts.getAlertTargetUrl({ type: 'capacity', area: 'B' }), '/parking?area=B');
    assert.equal(alerts.getAlertTargetUrl({ type: 'capacity', area: null }), '/parking');
    assert.equal(alerts.getAlertTargetUrl({ type: 'plate_mismatch', kind: 'slot_record_mismatch', slot: 'C01' }), '/parking?slot=C01');
    assert.equal(alerts.getAlertTargetUrl({ type: 'plate_mismatch', kind: 'plate_ocr_corrected', plate: '51F-12345' }), '/history?plate=51F-12345');
});
