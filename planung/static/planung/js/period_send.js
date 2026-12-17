/* Calendar weeks: check, send and export the day plans of a period.
 *
 * "Check" asks the server what sending each day would do (nothing is sent).
 * "Send" then posts the days one after the other to the server, which uses
 * the day plan's own services for each; one request per day keeps every
 * request as short as the day plan's buttons and shows the progress. A day
 * that fails is reported and the next one is sent anyway.
 */
(function () {
  'use strict';

  var checkedDays = [];   // result of the last check
  var running = false;

  function $(id) { return document.getElementById(id); }

  function iso(day) {
    var m = String(day.getMonth() + 1).padStart(2, '0');
    var d = String(day.getDate()).padStart(2, '0');
    return day.getFullYear() + '-' + m + '-' + d;
  }

  function addDays(day, count) {
    var next = new Date(day.getFullYear(), day.getMonth(), day.getDate());
    next.setDate(next.getDate() + count);
    return next;
  }

  function monday(day) {
    return addDays(day, -((day.getDay() + 6) % 7));
  }

  function setRange(from, to) {
    $('periodFrom').value = iso(from);
    $('periodTo').value = iso(to);
    reset();
  }

  function actions() {
    return Array.prototype.map.call(
      document.querySelectorAll('.period-action:checked'), function (box) { return box.value; });
  }

  function status(text, isError) {
    var box = $('periodSendStatus');
    box.textContent = text || '';
    box.classList.toggle('period-send-status--error', Boolean(isError));
  }

  function reset() {
    checkedDays = [];
    $('periodSendTable').hidden = true;
    $('periodSendTable').querySelector('tbody').textContent = '';
    $('periodSendBtn').disabled = true;
    status('');
  }

  function query() {
    return 'from=' + encodeURIComponent($('periodFrom').value) +
      '&to=' + encodeURIComponent($('periodTo').value);
  }

  function lines(cell, texts, className) {
    texts.forEach(function (text) {
      var div = document.createElement('div');
      if (className) { div.className = className; }
      div.textContent = text;
      cell.appendChild(div);
    });
  }

  function renderDays(days) {
    var body = $('periodSendTable').querySelector('tbody');
    body.textContent = '';
    days.forEach(function (day) {
      var row = document.createElement('tr');
      row.dataset.date = day.date;
      row.className = 'period-day period-day--' + day.status;
      var cells = [];
      for (var i = 0; i < 5; i++) { cells.push(row.insertCell()); }
      cells[0].textContent = day.label;
      cells[1].textContent = day.items;
      cells[2].textContent = (day.blocks || []).map(function (block) {
        return block.name + ' (' + block.items + ')';
      }).join(', ');
      lines(cells[3], [day.status_label]);
      lines(cells[3], day.messages || [], 'period-send-message');
      lines(cells[3], day.duration_changes || [], 'period-send-duration');
      cells[4].className = 'period-send-result';
      body.appendChild(row);
    });
    $('periodSendTable').hidden = false;
  }

  function check() {
    reset();
    status(gettext('Checking…'));
    return fetch('/api/planning/period/check/?' + query(), { credentials: 'same-origin' })
      .then(function (response) {
        return response.json().then(function (data) { return { ok: response.ok, data: data }; });
      })
      .then(function (answer) {
        if (!answer.ok) {
          status(answer.data.error || gettext('The check failed.'), true);
          return;
        }
        checkedDays = answer.data.days || [];
        renderDays(checkedDays);
        var toSend = checkedDays.filter(function (day) { return day.status !== 'skipped'; }).length;
        var overlaps = checkedDays.filter(function (day) { return day.status === 'overlap'; }).length;
        status(interpolate(
          gettext('%(days)s days: %(send)s with a plan, %(skipped)s skipped, %(overlaps)s with overlaps. Nothing has been sent.'),
          { days: checkedDays.length, send: toSend, skipped: checkedDays.length - toSend, overlaps: overlaps }, true));
        $('periodSendBtn').disabled = !(toSend > 0 || actions().indexOf('export') !== -1);
      })
      .catch(function () { status(gettext('The check failed.'), true); });
  }

  function scheduleSummary(result) {
    var texts = [];
    if (!result) { return texts; }
    if (result.error) {
      texts.push(gettext('Schedule not sent: ') + result.error);
      return texts.concat(result.overlaps || []);
    }
    var counts = {};
    var rejected = [];
    (result.blocks || []).forEach(function (block) {
      if (block.action === 'rejected') {
        rejected.push((block.external_id || '') + ': ' + (block.action_label || block.action));
      } else if (block.action_label) {
        counts[block.action_label] = (counts[block.action_label] || 0) + 1;
      }
    });
    var parts = Object.keys(counts).map(function (label) { return label + ' ×' + counts[label]; });
    if (result.created !== null && result.created !== undefined) {
      parts.push(gettext('Created: ') + result.created);
    }
    if (Number(result.rejected || 0) > 0) {
      parts.push(gettext('Not taken: ') + result.rejected);
    }
    texts.push(gettext('Schedule sent.') + (parts.length ? ' ' + parts.join(' · ') : ''));
    texts = texts.concat(rejected);
    (result.issues || []).forEach(function (issue) {
      texts.push((issue.start ? issue.start.substring(0, 5) + ' · ' : '') +
        (issue.title || issue.media_id || '') + ': ' + (issue.reason_label || issue.reason || '') +
        (issue.detail ? ' (' + issue.detail + ')' : ''));
    });
    return texts;
  }

  function metadataSummary(result) {
    if (!result) { return []; }
    if (result.error) { return [gettext('Metadata not sent: ') + result.error]; }
    return [interpolate(gettext('Metadata sent: %(sent)s, matched: %(matched)s'),
      { sent: result.sent || 0, matched: result.matched === null ? '–' : result.matched }, true)];
  }

  function showResult(date, result, failed) {
    var row = document.querySelector('#periodSendTable tr[data-date="' + date + '"]');
    if (!row) { return; }
    var cell = row.querySelector('.period-send-result');
    cell.textContent = '';
    var bad = failed || result.status === 'failed' ||
      Boolean(result.schedule && (Number(result.schedule.rejected || 0) > 0 ||
        (result.schedule.blocks || []).some(function (block) { return block.action === 'rejected'; })));
    row.classList.toggle('period-day--failed', bad);
    row.classList.toggle('period-day--sent', !bad && result.status === 'sent');
    if (failed) {
      lines(cell, [result.error || gettext('Request failed.')]);
      return;
    }
    if (result.status === 'skipped') {
      lines(cell, [result.status_label]);
      return;
    }
    lines(cell, metadataSummary(result.metadata));
    lines(cell, scheduleSummary(result.schedule));
  }

  function sendDay(date, chosen) {
    return fetch('/api/planning/period/send-day/', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': PLANNING_CSRF_TOKEN },
      body: JSON.stringify({ date: date, actions: chosen })
    }).then(function (response) {
      return response.json().then(function (data) {
        showResult(date, data, !response.ok);
        return response.ok && data.status !== 'failed';
      });
    }).catch(function () {
      showResult(date, { error: gettext('Request failed.') }, true);
      return false;
    });
  }

  function send() {
    if (running || !checkedDays.length) { return; }
    var chosen = actions();
    var sendActions = chosen.filter(function (action) { return action !== 'export'; });
    if (!chosen.length) {
      status(gettext('Choose what to send or export.'), true);
      return;
    }
    if (chosen.indexOf('export') !== -1) {
      window.location.href = '/api/planning/period/export/?' + query();
    }
    var days = checkedDays.filter(function (day) { return day.status !== 'skipped'; });
    if (!sendActions.length || !days.length) {
      status(gettext('JSON export started.'));
      return;
    }
    running = true;
    $('periodSendBtn').disabled = true;
    $('periodCheckBtn').disabled = true;
    var failures = 0;
    var index = 0;
    function next() {
      if (index >= days.length) {
        running = false;
        $('periodCheckBtn').disabled = false;
        status(interpolate(gettext('Done: %(done)s days sent, %(failed)s with problems.'),
          { done: days.length - failures, failed: failures }, true), failures > 0);
        return Promise.resolve();
      }
      var day = days[index];
      index += 1;
      status(interpolate(gettext('Sending day %(n)s of %(total)s (%(day)s)…'),
        { n: index, total: days.length, day: day.label }, true));
      return sendDay(day.date, sendActions).then(function (ok) {
        if (!ok) { failures += 1; }
        return next();
      });
    }
    return next();
  }

  function init() {
    var open = $('periodSendOpenBtn');
    if (!open) { return; }
    open.addEventListener('click', function () {
      var today = new Date();
      setRange(today, addDays(today, 7));
      bootstrap.Modal.getOrCreateInstance($('periodSendModal')).show();
    });
    document.querySelectorAll('.period-quick').forEach(function (button) {
      button.addEventListener('click', function () {
        var start = monday(new Date());
        if (button.dataset.range === 'this-week') {
          setRange(start, addDays(start, 6));
        } else if (button.dataset.range === 'next-week') {
          setRange(addDays(start, 7), addDays(start, 13));
        } else {
          setRange(addDays(start, 7), addDays(start, 7 + 4 * 7 - 1));
        }
      });
    });
    $('periodFrom').addEventListener('change', reset);
    $('periodTo').addEventListener('change', reset);
    document.querySelectorAll('.period-action').forEach(function (box) {
      box.addEventListener('change', function () {
        $('periodSendBtn').disabled = running || !checkedDays.length || !actions().length;
      });
    });
    $('periodCheckBtn').addEventListener('click', function () {
      if (!running) { check(); }
    });
    $('periodSendBtn').addEventListener('click', send);
    $('periodSendModal').addEventListener('hide.bs.modal', function (event) {
      if (running) { event.preventDefault(); }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
