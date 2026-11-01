/* Display saved group statistics without recalculating trial errors. */
function escapeTableMarkdown(value) {
  return String(value).replace(/[\r\n]+/g, ' ')
    .replace(/[&<>|\\`*_\[\]~]/g, char => `&#${char.charCodeAt(0)};`);
}

function summaryTableMarkdown(body, kind) {
  const headers = kind === 'runtime'
    ? ['group', '元点群起点 [s]', '拡張点群起点 [s]'] : [
      'group', 'APE X [m]', 'APE Y [m]', 'APE Z [m]', 'APE 姿勢角 [deg]',
      'RPE rate 並進X [m/s]', 'RPE rate 並進Y [m/s]', 'RPE rate 並進Z [m/s]',
      'RPE rate 回転X [deg/s]', 'RPE rate 回転Y [deg/s]', 'RPE rate 回転Z [deg/s]',
    ];
  const lines = ['| ' + headers.join(' | ') + ' |',
    '| ' + headers.map((_, i) => i === 0 ? ':---' : '---:').join(' | ') + ' |'];
  for (const row of Array.from(body.children)) {
    const cells = Array.from(row.children).map((cell, index) => {
      let value = escapeTableMarkdown(cell.textContent);
      if (index > 0 && cell.getAttribute('class') === 'summary-best') value = `<u><strong>${value}</strong></u>`;
      else if (index > 0 && cell.getAttribute('class') === 'summary-improved') value = `**${value}**`;
      return value;
    });
    lines.push('| ' + cells.join(' | ') + ' |');
  }
  return lines.join('\n');
}

function summaryMarkdown(accuracyBody, runtimeBody, statistic, baseline, name) {
  return [
    '# ' + escapeTableMarkdown(name || '比較結果'), '',
    'ベースライン：' + escapeTableMarkdown(baseline || '未選択'), '',
    '## 精度評価：' + statistic.toUpperCase() + 'の平均 ± 母標準偏差', '',
    '太字：ベースラインより小さい値。太字＋下線：全group中の最小値（同率・非表示groupを含む）。判定は丸め前の平均値を使用。', '',
    summaryTableMarkdown(accuracyBody, 'accuracy'), '',
    'RPE rateは各ペアのRPEを時間幅で割った値。回転成分は回転ベクトルを時間幅で割った値。欠損は「—」。下線表示にはHTMLタグ対応のMarkdownビューアーが必要。', '',
    '## 処理時間：平均 ± 母標準偏差 [s]', '',
    summaryTableMarkdown(runtimeBody, 'runtime'), '',
    '元点群／拡張点群の初回受信から最終オドメトリ受信までの実時間。入力待ちを含む試行全体の時間であり，1フレーム当たりの計算時間ではない。未計測は集計から除外。', '',
  ].join('\n');
}

function initStatisticsViewer(document, data) {
  'use strict';
  const byId = id => document.getElementById(id);
  const selector = byId('summary-statistic');
  selector.value = 'mae';
  const metrics = [
    ...['x', 'y', 'z'].map(axis => `position_${axis}_error`),
    'attitude_angle_error',
    ...['translation_rate', 'rotation_vector_rate'].flatMap(kind =>
      ['x', 'y', 'z'].map(axis => `rpe_${kind}_${axis}_error`)),
  ];
  const statistics = data.statistics || [];
  const runtime = data.runtime?.statistics || [];
  const groups = [...new Set([...statistics, ...runtime].map(row => row.group))];
  const rows = new Map(groups.map(group => [group, new Map()]));
  statistics.forEach(row => rows.get(row.group).set(row.metric, row));
  const checks = new Map();
  const groupLabels = new Map();
  groups.forEach(group => {
    const label = document.createElement('label');
    label.setAttribute('class', 'group');
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = true;
    checkbox.addEventListener('change', draw);
    label.appendChild(checkbox);
    label.appendChild(document.createTextNode(group));
    byId('summary-groups').appendChild(label);
    checks.set(group, checkbox);
    groupLabels.set(group, label);
  });
  const baseline = byId('summary-baseline');
  const empty = document.createElement('option');
  empty.value = '';
  empty.textContent = '無拡張のgroupを選択';
  baseline.appendChild(empty);
  groups.forEach(group => {
    const option = document.createElement('option');
    option.value = group;
    option.textContent = group;
    baseline.appendChild(option);
  });
  // Bundled manifests name unaugmented groups after the SLAM method.
  const candidates = groups.filter(group =>
    ['fastlio2', 'loglio2', 'nvliom', 'voxelmap', 'voxelmapplus'].includes(group.toLowerCase()));
  baseline.value = candidates.length === 1 ? candidates[0] : '';
  const format = value => value.toLocaleString('ja-JP', {
    minimumFractionDigits: 3, maximumFractionDigits: 3,
  });
  function draw() {
    const body = byId('summary-body');
    body.replaceChildren();
    const statistic = selector.value;
    const query = byId('summary-search').value.trim().toLocaleLowerCase();
    groups.forEach(group => {
      groupLabels.get(group).hidden = !group.toLocaleLowerCase().includes(query);
    });
    const selected = groups.filter(group => checks.get(group).checked && !groupLabels.get(group).hidden);
    const meanOf = (group, metric) => rows.get(group)?.get(metric)?.[`${statistic}_mean`];
    // Search hides rows only; it must not change which values are best.
    const minima = new Map(metrics.map(metric => [metric,
      Math.min(...groups.map(group => meanOf(group, metric)).filter(Number.isFinite))]));
    for (const group of selected) {
      const tr = document.createElement('tr');
      const label = document.createElement('th');
      label.setAttribute('scope', 'row');
      label.textContent = group;
      tr.appendChild(label);
      for (const metric of metrics) {
        const row = rows.get(group).get(metric);
        const mean = row?.[`${statistic}_mean`], std = row?.[`${statistic}_std`];
        const td = document.createElement('td');
        td.textContent = Number.isFinite(mean) && Number.isFinite(std)
          ? `${format(mean)} ± ${format(std)}` : '—';
        let highlight = '';
        if (Number.isFinite(mean) && Number.isFinite(std)) {
          if (mean === minima.get(metric)) {
            td.setAttribute('class', 'summary-best');
            highlight = '全group中の最小値';
          } else if (Number.isFinite(meanOf(baseline.value, metric))
                     && mean < meanOf(baseline.value, metric)) {
            td.setAttribute('class', 'summary-improved');
            highlight = 'ベースラインより小さい';
          }
        }
        if (row) td.setAttribute('title', `試行数：${row.trial_count ?? '—'}，座標系：${row.frame ?? '—'}${highlight ? `，${highlight}` : ''}`);
        tr.appendChild(td);
      }
      body.appendChild(tr);
    }
    const runtimeBody = byId('summary-runtime-body');
    runtimeBody.replaceChildren();
    for (const group of selected) {
      const tr = document.createElement('tr');
      const label = document.createElement('th');
      label.setAttribute('scope', 'row');
      label.textContent = group;
      tr.appendChild(label);
      for (const metric of ['raw_cloud_to_last_odom_s', 'cloud_to_last_odom_s']) {
        const row = runtime.find(item => item.group === group && item.metric === metric);
        const td = document.createElement('td');
        td.textContent = row?.valid_trial_count > 0 && Number.isFinite(row.mean) && Number.isFinite(row.std)
          ? `${format(row.mean)} ± ${format(row.std)}` : '未計測';
        if (row) td.setAttribute('title', `有効試行数：${row.valid_trial_count} / ${row.trial_count}`);
        tr.appendChild(td);
      }
      runtimeBody.appendChild(tr);
    }
    byId('summary-title').textContent = `APE・RPE rate一覧：試行別${statistic.toUpperCase()}の平均 ± 標準偏差`;
    byId('summary-status').textContent = selected.length
      ? `${selected.length} groupを表示．` : '該当するgroupがありません．';
    byId('summary-markdown').disabled = selected.length === 0;
  }
  const independent = data.ape?.statistics_scope === 'per_trial'
    || data.rpe?.statistics_scope === 'per_trial';
  byId('summary-note').textContent =
    '各セルは試行別評価値の平均 ± 母標準偏差（group内で等重み）．小数第3位まで表示．未収録の成分は「—」．'
    + (independent ? '各試行の評価値・位置合わせを保持した集計．'
      : '比較結果に保存された集計値を表示．共通時刻方式では共通有効時刻・ペアによる評価値を使用．')
    + 'RPE rateは各ペアのRPEを時間幅で割った値．回転成分は回転ベクトルを時間幅で割った値であり，roll・pitch・yawの変化率ではない．'
    + (data.rpe ? `RPE時間幅：${data.rpe.delta_sec} s．` : '');
  selector.addEventListener('change', draw);
  baseline.addEventListener('change', draw);
  byId('summary-search').addEventListener('input', draw);
  for (const [id, checked] of [['summary-all', true], ['summary-none', false]]) {
    byId(id).addEventListener('click', () => {
      groups.forEach(group => {
        if (!groupLabels.get(group).hidden) checks.get(group).checked = checked;
      });
      draw();
    });
  }
  byId('summary-markdown').addEventListener('click', () => {
    const source = summaryMarkdown(byId('summary-body'), byId('summary-runtime-body'),
      selector.value, baseline.value, data.comparison_name);
    const url = URL.createObjectURL(new Blob([source], {type: 'text/markdown;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    const name = (data.comparison_name || 'comparison')
      .replace(/[<>:"/\\|?*\x00-\x1f\x7f\s]+/g, '_').replace(/^[.]+|[. ]+$/g, '') || 'comparison';
    link.download = `${name}_ape_rpe_rate_${selector.value}_runtime_mean_std.md`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  draw();
}

if (typeof module !== 'undefined') module.exports = {initStatisticsViewer, summaryMarkdown, summaryTableMarkdown, escapeTableMarkdown};
if (typeof document !== 'undefined') {
  initStatisticsViewer(document, JSON.parse(document.getElementById('plot-data').textContent));
}
