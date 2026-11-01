const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const {initRuntimeViewer} = require('../slam_evaluation/runtime_viewer.js');
const {initStatisticsViewer, summaryMarkdown, summaryTableMarkdown, escapeTableMarkdown} = require('../slam_evaluation/statistics_viewer.js');

// Small DOM adapter for exercising the actual tab and rendering event handlers.
class Element {
  constructor(tag, document) {
    this.tagName = tag; this.document = document; this.children = [];
    this.attributes = {}; this.listeners = {}; this.style = {}; this.hidden = false;
    this.value = ''; this._text = '';
  }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  getAttribute(key) { return this.attributes[key]; }
  appendChild(child) { this.children.push(child); return child; }
  append(...children) { children.forEach(child => this.appendChild(child)); }
  replaceChildren() { this.children = []; this._text = ''; }
  set textContent(value) { this.replaceChildren(); this._text = String(value); }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  addEventListener(name, handler) { (this.listeners[name] ||= []).push(handler); }
  fire(name, extra = {}) {
    const event = {target: this, preventDefault() {}, ...extra};
    (this.listeners[name] || []).forEach(handler => handler(event));
  }
  focus() { this.document.activeElement = this; }
}

function setup(runtime, statistics = []) {
  const document = {
    elements: {}, getElementById(id) { return this.elements[id]; },
    createElement(tag) { return new Element(tag, this); },
    createElementNS(ns, tag) { return this.createElement(tag); },
    createTextNode(value) { const node = this.createElement('#text'); node.textContent = value; return node; },
  };
  const html = fs.readFileSync(require.resolve('../slam_evaluation/comparison_viewer.html'), 'utf8');
  for (const match of html.matchAll(/<([\w-]+)\b([^>]*\bid="([^"]+)"[^>]*)>/g)) {
    const node = document.createElement(match[1]);
    for (const attr of match[2].matchAll(/([\w-]+)="([^"]*)"/g)) node.setAttribute(attr[1], attr[2]);
    node.hidden = /\bhidden\b/.test(match[2]);
    document.elements[match[3]] = node;
  }
  document.getElementById('runtime-metric').value = 'raw_cloud_to_last_odom_s';
  const data = {groups: [{name: 'method'}, {name: 'missing'}], runtime, statistics};
  initRuntimeViewer(document, data);
  initStatisticsViewer(document, data);
  return id => document.getElementById(id);
}

const raw = 'raw_cloud_to_last_odom_s', cloud = 'cloud_to_last_odom_s';
const runtime = {
  statistics: [
    {group: 'method', metric: raw, trial_count: 3, valid_trial_count: 2, mean: 12, std: 2, min: 10, max: 14},
    {group: 'method', metric: cloud, trial_count: 3, valid_trial_count: 1, mean: 8, std: 0, min: 8, max: 8},
    ...[raw, cloud].map(metric => ({group: 'missing', metric, trial_count: 1, valid_trial_count: 0,
      mean: null, std: null, min: null, max: null})),
  ],
  trials: [{group: 'method', label: '<img src=x onerror=alert(1)>', [raw]: 10, [cloud]: 8},
    {group: 'method', label: '002', [raw]: 14, [cloud]: null},
    {group: 'method', label: '003', [raw]: null, [cloud]: null},
    {group: 'missing', label: '004', [raw]: null, [cloud]: null}],
};

test('runtime chart and tables retain measured values, missing values and literal labels', () => {
  const get = setup(runtime);
  const cells = get('runtime-stats-body').children[0].children.map(cell => cell.textContent);
  assert.deepEqual(cells, ['method', '2 / 3', '12', '2', '10', '14']);
  assert.deepEqual(get('runtime-stats-body').children[1].children.map(cell => cell.textContent),
    ['missing', '0 / 1', '未計測', '未計測', '未計測', '未計測']);
  const rects = get('runtime-chart').children.filter(node => node.tagName === 'rect');
  assert.equal(rects.length, 2); // White background and exactly one measured bar.
  assert.equal(get('runtime-trials-body').children[0].children[1].textContent, runtime.trials[0].label);
  assert.equal(get('runtime-trials-body').children[0].children[1].children.length, 0);
  assert.equal(get('runtime-trials-body').children[1].children[3].textContent, '未計測');
  assert.match(get('runtime-status').textContent, /2 group中1 group/);
  get('runtime-metric').value = cloud;
  get('runtime-metric').fire('change');
  assert.equal(get('runtime-stats-body').children[0].children[2].textContent, '8');
  assert.equal(get('runtime-stats-body').children[0].children[3].textContent, '0');
});

test('tabs support mouse and keyboard switching and preserve runtime selection', () => {
  const get = setup(runtime);
  assert.equal(get('runtime-panel').hidden, true);
  get('runtime-tab').fire('click');
  assert.equal(get('runtime-panel').hidden, false);
  assert.equal(get('accuracy-panel').hidden, true);
  assert.equal(get('runtime-tab').getAttribute('aria-selected'), 'true');
  assert.equal(get('accuracy-tab').tabIndex, -1);
  get('runtime-metric').value = cloud;
  get('runtime-metric').fire('change');
  get('runtime-tab').fire('keydown', {key: 'ArrowLeft'});
  assert.equal(get('accuracy-panel').hidden, false);
  assert.equal(get('accuracy-tab').document.activeElement, get('accuracy-tab'));
  get('accuracy-tab').fire('keydown', {key: 'End'});
  assert.equal(get('summary-panel').hidden, false);
  assert.equal(get('runtime-panel').hidden, true);
  assert.equal(get('summary-tab').document.activeElement, get('summary-tab'));
  get('summary-tab').fire('keydown', {key: 'ArrowLeft'});
  assert.equal(get('runtime-panel').hidden, false);
  assert.equal(get('runtime-metric').value, cloud);
  get('runtime-tab').fire('keydown', {key: 'Home'});
  assert.equal(get('accuracy-panel').hidden, false);
});

test('group filters affect charts and both tables, including empty and all-missing selections', () => {
  const get = setup(runtime);
  get('runtime-none').fire('click');
  assert.equal(get('runtime-stats-body').children.length, 0);
  assert.equal(get('runtime-trials-body').children.length, 0);
  assert.equal(get('runtime-download').disabled, true);
  assert.match(get('runtime-status').textContent, /選択してください/);
  get('runtime-search').value = 'missing';
  get('runtime-search').fire('input');
  get('runtime-all').fire('click');
  assert.equal(get('runtime-stats-body').children.length, 1);
  assert.equal(get('runtime-trials-body').children.length, 1);
  assert.equal(get('runtime-chart').children.filter(node => node.tagName === 'rect').length, 1);
  assert.match(get('runtime-status').textContent, /未計測/);
});

test('legacy HTML has a useful empty state; measured zero is distinct from missing', () => {
  const empty = setup(undefined);
  assert.match(empty('runtime-status').textContent, /実時間の記録がありません/);
  assert.equal(empty('runtime-download').disabled, true);
  const zero = setup({statistics: [{group: 'method', metric: raw, trial_count: 1,
    valid_trial_count: 1, mean: 0, std: 0, min: 0, max: 0}], trials: []});
  assert.equal(zero('runtime-stats-body').children[0].children[2].textContent, '0');
  assert.equal(zero('runtime-download').disabled, false);
  assert.equal(zero('runtime-chart').children.filter(node => node.tagName === 'circle').length, 1);
});

test('summary maps all ten columns to saved MAE values and switches to RMSE', () => {
  const metrics = ['position_x_error', 'position_y_error', 'position_z_error', 'attitude_angle_error',
    'rpe_translation_rate_x_error', 'rpe_translation_rate_y_error', 'rpe_translation_rate_z_error',
    'rpe_rotation_vector_rate_x_error', 'rpe_rotation_vector_rate_y_error', 'rpe_rotation_vector_rate_z_error'];
  const label = '<img src=x onerror=alert(1)>';
  const get = setup(undefined, metrics.map((metric, i) => ({group: label, metric,
    mae_mean: i, mae_std: 0.125, rmse_mean: i + 10, rmse_std: 0.25, trial_count: 5, frame: 'gt_body'})));
  assert.equal(get('summary-statistic').value, 'mae');
  const cells = () => get('summary-body').children[0].children;
  assert.equal(cells().length, 11);
  assert.equal(cells()[0].textContent, label);
  assert.equal(cells()[0].children.length, 0);
  for (let i = 0; i < 10; i++) assert.equal(cells()[i + 1].textContent, `${i}.000 ± 0.125`);
  get('summary-statistic').value = 'rmse';
  get('summary-statistic').fire('change');
  for (let i = 0; i < 10; i++) assert.equal(cells()[i + 1].textContent, `${i + 10}.000 ± 0.250`);
  get('summary-search').value = 'not found';
  get('summary-search').fire('input');
  assert.equal(get('summary-body').children.length, 0);
  get('summary-search').value = 'IMG';
  get('summary-search').fire('input');
  assert.equal(get('summary-body').children.length, 1);
});

test('summary distinguishes missing components from measured zero', () => {
  const get = setup(undefined, [{group: 'old', metric: 'position_x_error', mae_mean: 0, mae_std: 0}]);
  const cells = get('summary-body').children[0].children;
  assert.equal(cells[1].textContent, '0.000 ± 0.000');
  for (let i = 2; i < 11; i++) assert.equal(cells[i].textContent, '—');
});

test('summary highlights improvements and tied minima independently of search', () => {
  const get = setup(undefined, [
    ['loglio2', 3, 1], ['better', 2, 2], ['best', 1, 3], ['tie', 1, 3], ['worse', 4, 4],
  ].map(([group, mae_mean, rmse_mean]) => ({group, metric: 'position_x_error',
    mae_mean, mae_std: 0.1, rmse_mean, rmse_std: 0.1})));
  const color = index => get('summary-body').children[index].children[1].getAttribute('class');
  assert.equal(get('summary-baseline').value, 'loglio2');
  assert.equal(color(0), undefined);
  assert.equal(color(1), 'summary-improved');
  assert.equal(color(2), 'summary-best');
  assert.equal(color(3), 'summary-best');
  assert.equal(color(4), undefined);
  get('summary-search').value = 'better';
  get('summary-search').fire('input');
  assert.equal(color(0), 'summary-improved');
  get('summary-baseline').value = 'best';
  get('summary-baseline').fire('change');
  assert.equal(color(0), undefined);
  get('summary-search').value = '';
  get('summary-search').fire('input');
  get('summary-statistic').value = 'rmse';
  get('summary-statistic').fire('change');
  assert.equal(color(0), 'summary-best');
  assert.equal(color(1), 'summary-improved');
  get('summary-baseline').value = '';
  get('summary-baseline').fire('change');
  assert.equal(color(0), 'summary-best');
  assert.equal(color(1), undefined);
});

test('summary group selection controls both tables and preserves search selections', () => {
  const get = setup(runtime, ['method', 'missing'].map(group => ({group,
    metric: 'position_x_error', mae_mean: 1, mae_std: 0.1})));
  const labels = get('summary-groups').children;
  assert.ok(labels.every(label => label.children[0].checked));
  assert.equal(get('summary-body').children.length, 2);
  assert.deepEqual(get('summary-runtime-body').children[0].children.map(cell => cell.textContent),
    ['method', '12.000 ± 2.000', '8.000 ± 0.000']);
  assert.deepEqual(get('summary-runtime-body').children[1].children.map(cell => cell.textContent),
    ['missing', '未計測', '未計測']);
  labels[0].children[0].checked = false;
  labels[0].children[0].fire('change');
  assert.equal(get('summary-body').children.length, 1);
  assert.equal(get('summary-runtime-body').children[0].children[0].textContent, 'missing');
  get('summary-none').fire('click');
  assert.equal(get('summary-body').children.length, 0);
  assert.equal(get('summary-runtime-body').children.length, 0);
  get('summary-search').value = 'method';
  get('summary-search').fire('input');
  get('summary-all').fire('click');
  assert.equal(labels[0].children[0].checked, true);
  assert.equal(labels[1].children[0].checked, false);
  get('summary-search').value = '';
  get('summary-search').fire('input');
  assert.equal(get('summary-body').children.length, 1);
  assert.equal(get('summary-runtime-body').children.length, 1);
  get('summary-statistic').value = 'rmse';
  get('summary-statistic').fire('change');
  assert.equal(get('summary-runtime-body').children[0].children[1].textContent, '12.000 ± 2.000');
  get('summary-all').fire('click');
  assert.equal(get('summary-runtime-body').children.length, 2);
});

test('summary runtime supports zero measurements and absent runtime data', () => {
  const get = setup({trials: [], statistics: [{group: 'zero', metric: raw,
    valid_trial_count: 1, trial_count: 1, mean: 0, std: 0}]});
  assert.equal(get('summary-runtime-body').children[0].children[1].textContent, '0.000 ± 0.000');
  const missing = setup(undefined, [{group: 'legacy', metric: 'position_x_error'}]);
  assert.equal(missing('summary-runtime-body').children[0].children[1].textContent, '未計測');
});


test('Markdown bundles both displayed tables with highlights and escaped labels', () => {
  const get = setup(runtime, [
    ['loglio2', 3], ['better_|<x>*', 2], ['best', 1], ['tie', 1],
  ].map(([group, mae_mean]) => ({group, metric: 'position_x_error',
    mae_mean, mae_std: 0.1, rmse_mean: mae_mean + 1, rmse_std: 0.2})));
  const exportText = statistic => summaryMarkdown(get('summary-body'),
    get('summary-runtime-body'), statistic, 'loglio2', 'multifloor_loglio2');
  let md = exportText('mae');
  assert.ok(md.startsWith('# multifloor&#95;loglio2'));
  assert.ok(md.includes('better&#95;&#124;&#60;x&#62;&#42; | **2.000 ± 0.100**'));
  assert.ok(md.includes('best | <u><strong>1.000 ± 0.100</strong></u>'));
  assert.ok(md.includes('tie | <u><strong>1.000 ± 0.100</strong></u>'));
  assert.ok(md.includes('loglio2 | 3.000 ± 0.100 | —'));
  assert.ok(md.includes('APE 姿勢角 [deg]'));
  assert.ok(md.includes('method | 12.000 ± 2.000 | 8.000 ± 0.000'));
  assert.ok(md.includes('missing | 未計測 | 未計測'));
  assert.equal(md.split('| :---').length - 1, 2);
  assert.equal(escapeTableMarkdown('a|b\nc<script>&'), 'a&#124;b c&#60;script&#62;&#38;');
  get('summary-search').value = 'better';
  get('summary-search').fire('input');
  md = exportText('mae');
  assert.ok(md.includes('**2.000 ± 0.100**'));
  assert.ok(!md.includes('| best |'));
  assert.ok(!md.includes('| method |'));
  get('summary-statistic').value = 'rmse';
  get('summary-statistic').fire('change');
  md = exportText('rmse');
  assert.ok(md.includes('RMSEの平均'));
  assert.ok(md.includes('3.000 ± 0.200'));
  get('summary-none').fire('click');
  assert.equal(get('summary-markdown').disabled, true);
});
