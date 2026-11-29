(() => {
  'use strict';

  function initTimeFilter(root) {
    var form = root.closest('form');
    if (!form) return;

    var range = root.querySelector('[data-tf-range]');
    var dates = root.querySelector('[data-tf-dates]');
    var quickRadio = root.querySelector('[data-tf-quick-radio]');
    var hmsRow = root.querySelector('[data-tf-hms-row]');
    var hmsCheckbox = root.querySelector('[data-tf-hms-checkbox]');
    var customRadio = root.querySelector('[data-tf-custom-radio]');
    var quickButton = root.querySelector('[data-tf-quick-btn]');
    var hmsButton = root.querySelector('[data-tf-hms-btn]');
    var customButton = root.querySelector('[data-tf-custom-btn]');
    var periodPopover = root.querySelector('[data-tf-popover]');
    var hmsFields = root.querySelector('[data-tf-hms-fields]');
    if (!range || !dates || !quickRadio || !customRadio || !quickButton || !customButton || !periodPopover) return;

    var defaultQuick = root.dataset.defaultQuick || 'today';
    var quickRange = range.value === 'custom' ? defaultQuick : range.value;

    function syncHms(isCustom) {
      var active = !isCustom && Boolean(hmsCheckbox && hmsCheckbox.checked);
      if (hmsRow) hmsRow.hidden = isCustom;
      if (hmsCheckbox) hmsCheckbox.disabled = isCustom;
      if (hmsFields) {
        hmsFields.hidden = !active;
        hmsFields.querySelectorAll('input').forEach(function (input) {
          input.disabled = !active;
        });
      }
      if (hmsButton) {
        hmsButton.classList.toggle('is-selected', active);
        hmsButton.setAttribute('aria-expanded', String(active));
      }
    }

    function setTimeMode(mode) {
      var isCustom = mode === true || mode === 'custom';
      var isQuick = !isCustom;

      quickRadio.checked = isQuick;
      customRadio.checked = isCustom;

      range.value = isCustom ? 'custom' : quickRange;

      dates.hidden = !isCustom;
      dates.querySelectorAll('input').forEach(function (input) {
        input.required = isCustom;
        input.disabled = !isCustom;
      });

      quickButton.classList.toggle('is-selected', isQuick);
      customButton.classList.toggle('is-selected', isCustom);
      customButton.setAttribute('aria-expanded', String(isCustom));
      syncHms(isCustom);
    }

    function closePeriods() {
      if (periodPopover.matches(':popover-open')) periodPopover.hidePopover();
    }

    function positionPeriods() {
      if (!periodPopover.matches(':popover-open')) return;
      var anchor = quickButton.getBoundingClientRect();
      var box = periodPopover.getBoundingClientRect();
      var left = window.innerWidth > 800 ? anchor.right + 14 : (window.innerWidth - box.width) / 2;
      left = Math.max(12, Math.min(left, window.innerWidth - box.width - 12));
      var top = Math.max(12, Math.min(anchor.top + anchor.height / 2 - box.height / 2, window.innerHeight - box.height - 12));
      periodPopover.style.left = left + 'px';
      periodPopover.style.top = top + 'px';
      periodPopover.style.setProperty('--period-anchor-y', Math.max(18, Math.min(anchor.top + anchor.height / 2 - top, box.height - 18)) + 'px');
    }

    quickButton.addEventListener('click', function (event) {
      event.preventDefault();
      setTimeMode('quick');
      if (periodPopover.matches(':popover-open')) {
        closePeriods();
      } else {
        periodPopover.showPopover();
        positionPeriods();
        var selected = periodPopover.querySelector('[aria-pressed="true"]') || periodPopover.querySelector('[data-tf-period]');
        if (selected) selected.focus({ preventScroll: true });
      }
    });

    periodPopover.addEventListener('toggle', function () {
      quickButton.setAttribute('aria-expanded', String(periodPopover.matches(':popover-open')));
    });

    quickRadio.addEventListener('change', function () {
      setTimeMode('quick');
      closePeriods();
      form.requestSubmit();
    });

    function toggleHms(fromButton) {
      if (!hmsCheckbox) return;
      if (fromButton) hmsCheckbox.checked = !hmsCheckbox.checked;
      setTimeMode('quick');
      closePeriods();
      if (hmsCheckbox.checked && hmsFields) {
        var firstTime = hmsFields.querySelector('input');
        if (firstTime) firstTime.focus();
      }
    }

    if (hmsCheckbox) hmsCheckbox.addEventListener('change', function () { toggleHms(false); });
    if (hmsButton) hmsButton.addEventListener('click', function () { toggleHms(true); });

    function chooseCustom() {
      setTimeMode('custom');
      closePeriods();
      var firstInput = dates.querySelector('input');
      if (firstInput) firstInput.focus();
    }

    customRadio.addEventListener('change', chooseCustom);
    customButton.addEventListener('click', chooseCustom);

    periodPopover.querySelectorAll('[data-tf-period]').forEach(function (button) {
      button.addEventListener('click', function (event) {
        event.preventDefault();
        quickRange = button.dataset.tfPeriod;
        setTimeMode('quick');
        closePeriods();
        form.requestSubmit();
      });
    });

    var initialMode = customRadio.checked ? 'custom' : 'quick';
    setTimeMode(initialMode);
    window.addEventListener('resize', positionPeriods);
    window.addEventListener('scroll', positionPeriods, true);
  }

  document.querySelectorAll('[data-kv-time-filter]').forEach(initTimeFilter);
})();
