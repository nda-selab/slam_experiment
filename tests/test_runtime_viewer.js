const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const {initRuntimeViewer} = require('../slam_evaluation/runtime_viewer.js');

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

function setup(runtime) {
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
  initRuntimeViewer(document, {groups: [{name: 'method'}, {name: 'missing'}], runtime});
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
