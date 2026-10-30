/* Tabs and whole-trial runtime comparison; no network or external libraries. */
function initRuntimeViewer(document, data) {
  'use strict';
  const byId = id => document.getElementById(id);
  const tabs = ['accuracy', 'runtime', 'summary'].map(name => byId(`${name}-tab`));
  function selectTab(index) {
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
      byId(tab.getAttribute('aria-controls')).hidden = i !== index;
    });
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => selectTab(index));
    tab.addEventListener('keydown', event => {
      let next;
      if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
      else if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = tabs.length - 1;
      else return;
      event.preventDefault();
      selectTab(next);
      tabs[next].focus();
    });
  });

  const runtime = data.runtime || {statistics: [], trials: []};
  const names = [...new Set([
    ...data.groups.map(group => group.name),
    ...runtime.statistics.map(row => row.group), ...runtime.trials.map(row => row.group),
  ])];
  const palette = ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e',
    '#17becf', '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#003f5c',
    '#bc5090', '#ffa600', '#2f4b7c', '#665191', '#a05195', '#d45087',
    '#f95d6a', '#4e79a7', '#59a14f'];
  const metric = byId('runtime-metric');
  const svg = byId('runtime-chart');
  const status = byId('runtime-status');
  const checks = [];
  const metricNames = {raw_cloud_to_last_odom_s: '元点群起点（C−A）',
    cloud_to_last_odom_s: '拡張点群起点（C−B）'};
  const format = value => Number.isFinite(value)
    ? value.toLocaleString('ja-JP', {maximumFractionDigits: 3}) : '未計測';
  const valid = row => row && row.valid_trial_count > 0 && Number.isFinite(row.mean)
    && Number.isFinite(row.std);

  function element(tag, attributes = {}, parent = svg) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    parent.appendChild(node);
    return node;
  }
  function text(x, y, value, attributes = {}) {
    const node = element('text', {x, y, fill: '#344054', 'font-size': 14, ...attributes});
    node.textContent = value;
    return node;
  }
  function tableRow(body, values) {
    const row = document.createElement('tr');
    for (const value of values) {
      const cell = document.createElement('td');
      cell.textContent = value;
      row.appendChild(cell);
    }
    body.appendChild(row);
  }
  function draw() {
    const selected = names.filter((_, index) => checks[index].checked);
    const selectedSet = new Set(selected);
    const rows = selected.map(group => ({group,
      summary: runtime.statistics.find(row => row.group === group && row.metric === metric.value)}));
    const measured = rows.filter(row => valid(row.summary));
    const statsBody = byId('runtime-stats-body');
    const trialsBody = byId('runtime-trials-body');
    statsBody.replaceChildren();
    trialsBody.replaceChildren();
    byId('runtime-stats-title').textContent = `手法別の集計：${metricNames[metric.value]} [s]`;
    for (const {group, summary} of rows) {
      tableRow(statsBody, [group,
        summary ? `${format(summary.valid_trial_count)} / ${format(summary.trial_count)}` : '記録なし',
        ...['mean', 'std', 'min', 'max'].map(key => format(summary?.[key]))]);
    }
    for (const row of runtime.trials.filter(row => selectedSet.has(row.group))) {
      tableRow(trialsBody, [row.group, row.label,
        format(row.raw_cloud_to_last_odom_s), format(row.cloud_to_last_odom_s)]);
    }
    const height = Math.max(240, 130 + rows.length * 48);
    svg.replaceChildren();
    svg.setAttribute('viewBox', `0 0 1000 ${height}`);
    element('rect', {width: 1000, height, fill: 'white'});
    text(500, 30, `${metricNames[metric.value]}：平均 ± 母標準偏差 [s]`,
      {'text-anchor': 'middle', 'font-size': 18, 'font-weight': 650});
    byId('runtime-download').disabled = measured.length === 0;
    if (!selected.length) {
      status.textContent = '表示するgroupを選択してください．';
      return;
    }
    if (!runtime.statistics.length && !runtime.trials.length) {
      status.textContent = '実時間の記録がありません．実時間CSVを含めて比較を再実行し，HTMLを再生成してください．';
      return;
    }
    const min = Math.min(0, ...measured.map(({summary: row}) => row.mean - row.std));
    const max = Math.max(1, ...measured.map(({summary: row}) => row.mean + row.std));
    const upper = max + (max - min) * 0.08;
    const left = 250, right = 940, bottom = height - 55;
    const x = value => left + (value - min) / (upper - min) * (right - left);
    for (let tick = 0; tick <= 5; tick++) {
      const value = min + (upper - min) * tick / 5;
      element('line', {x1: x(value), x2: x(value), y1: 52, y2: bottom, stroke: '#eaecf0'});
      text(x(value), bottom + 24, format(value), {'text-anchor': 'middle'});
    }
    element('line', {x1: x(0), x2: x(0), y1: 52, y2: bottom, stroke: '#98a2b3'});
    text((left + right) / 2, height - 8, '経過実時間 [s]', {'text-anchor': 'middle'});
    rows.forEach(({group, summary: row}, index) => {
      const y = 76 + index * 48;
      const label = text(left - 16, y + 5, group.length > 23 ? `${group.slice(0, 22)}…` : group,
        {'text-anchor': 'end'});
      element('title', {}, label).textContent = group;
      if (!valid(row)) {
        text(left + 12, y + 5, '未計測');
        return;
      }
      const bar = element('rect', {x: x(0), y: y - 12, width: x(row.mean) - x(0), height: 24,
        fill: palette[names.indexOf(group) % palette.length], 'fill-opacity': 0.75});
      element('title', {}, bar).textContent = `${group}：${format(row.mean)} ± ${format(row.std)} s`;
      element('line', {x1: x(row.mean - row.std), x2: x(row.mean + row.std), y1: y, y2: y,
        stroke: '#1d2939', 'stroke-width': 2});
      for (const value of [row.mean - row.std, row.mean + row.std]) {
        element('line', {x1: x(value), x2: x(value), y1: y - 7, y2: y + 7, stroke: '#1d2939', 'stroke-width': 2});
      }
      element('circle', {cx: x(row.mean), cy: y, r: 3, fill: '#1d2939'});
    });
    status.textContent = measured.length
      ? `${rows.length} group中${measured.length} groupに有効な記録．試行全体の経過実時間（入力待ちを含む）．`
      : '選択した指標・groupに有効な実時間の記録がありません（未計測）．';
  }
  names.forEach((name, index) => {
    const label = document.createElement('label'); label.className = 'group';
    const check = document.createElement('input'); check.type = 'checkbox'; check.checked = true;
    check.addEventListener('change', draw);
    const swatch = document.createElement('span'); swatch.className = 'swatch';
    swatch.style.backgroundColor = palette[index % palette.length];
    label.append(check, swatch, document.createTextNode(name));
    byId('runtime-groups').appendChild(label);
    checks.push(check);
  });
  metric.addEventListener('change', draw);
  byId('runtime-search').addEventListener('input', event => {
    const query = event.target.value.toLocaleLowerCase();
    [...byId('runtime-groups').children].forEach((row, index) => {
      row.hidden = !names[index].toLocaleLowerCase().includes(query);
    });
  });
  for (const [id, checked] of [['runtime-all', true], ['runtime-none', false]]) {
    byId(id).addEventListener('click', () => {
      checks.forEach((check, index) => {
        if (!byId('runtime-groups').children[index].hidden) check.checked = checked;
      });
      draw();
    });
  }
  byId('runtime-download').addEventListener('click', () => {
    const exported = svg.cloneNode(true);
    exported.setAttribute('width', 1000);
    exported.setAttribute('height', svg.viewBox.baseVal.height);
    const blob = new Blob([new XMLSerializer().serializeToString(exported)], {type: 'image/svg+xml'});
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url; link.download = `runtime_${metric.value}.svg`; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  draw();
}

if (typeof module !== 'undefined') module.exports = {initRuntimeViewer};
if (typeof document !== 'undefined') {
  initRuntimeViewer(document, JSON.parse(document.getElementById('plot-data').textContent));
}
