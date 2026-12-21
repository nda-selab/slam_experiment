const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');

// Exercise the embedded viewer and its download handler without a browser dependency.
class Element {
  constructor(tag) {
    this.tagName = tag; this.children = []; this.attributes = {}; this.listeners = {};
    this.style = {}; this.value = ''; this.validity = {badInput: false}; this._text = '';
  }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  getAttribute(key) { return this.attributes[key]; }
  removeAttribute(key) { delete this.attributes[key]; }
  appendChild(child) { this.children.push(child); return child; }
  append(...children) { children.forEach(child => this.appendChild(child)); }
  replaceChildren() { this.children = []; this._text = ''; }
  set textContent(value) { this.replaceChildren(); this._text = String(value); }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  get valueAsNumber() { return Number(this.value); }
  get viewBox() { return {baseVal: {height: Number(this.attributes.viewBox.split(' ')[3])}}; }
  addEventListener(name, handler) { (this.listeners[name] ||= []).push(handler); }
  fire(name, extra = {}) {
    for (const handler of this.listeners[name] || []) handler({preventDefault() {}, ...extra});
  }
  cloneNode() {
    const copy = new Element(this.tagName);
    copy.attributes = {...this.attributes}; copy._text = this._text;
    copy.children = this.children.map(child => child.cloneNode());
    return copy;
  }
  click() { this.fire('click'); }
}

function descendants(node) { return [node, ...node.children.flatMap(descendants)]; }
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);
const tickLabels = (get, plane, axis) => get('trajectory-chart').children.filter(node =>
  node.getAttribute('data-tick-plane') === plane && node.getAttribute('data-tick-axis') === axis);
const tickValues = labels => labels.map(node => Number(node.textContent.replaceAll(',', '')));
function assertUniform(values) {
  assert.ok(values.length >= 2);
  const step = (values.at(-1) - values[0]) / (values.length - 1);
  assert.ok(step > 0);
  // Labels can be rounded to six significant digits; include that display precision.
  const tolerance = Math.max(step * 1e-4, Math.max(...values.map(Math.abs)) * Number.EPSILON * 4);
  for (let index = 1; index < values.length; index++)
    assert.ok(Math.abs(values[index] - values[index - 1] - step) <= tolerance, `${values} is not uniform`);
}

function setup(segments = [[[5, 5, 5], [6, 6, 6]], [[8, 8, 8]]]) {
  const elements = {}, downloads = [], links = [];
  const document = {
    getElementById(id) { return elements[id] || Object.values(elements).flatMap(descendants).find(node => node.id === id); },
    createElement(tag) { const node = new Element(tag); if (tag === 'a') links.push(node); return node; },
    createElementNS(ns, tag) { return this.createElement(tag); },
    createTextNode(value) { const node = this.createElement('#text'); node.textContent = value; return node; },
  };
  const html = fs.readFileSync(require.resolve('../slam_evaluation/comparison_viewer.html'), 'utf8');
  for (const match of html.matchAll(/<([\w-]+)\b([^>]*\bid="([^"]+)"[^>]*)>/g)) {
    const node = elements[match[3]] = document.createElement(match[1]);
    node.checked = /\bchecked\b/.test(match[2]);
  }
  const get = id => document.getElementById(id);
  get('trajectory-view').value = 'xy_xz';
  get('plot-data').textContent = JSON.stringify({groups: [{name: 'method'}], trajectories: {
    alignment: 'se3', max_points: 2000, gt: segments,
    trials: [{group: 'method', label: 'trial', segments}],
  }});
  vm.runInNewContext(fs.readFileSync(require.resolve('../slam_evaluation/trajectory_viewer.js'), 'utf8'), {
    document, Blob, URL: {createObjectURL(blob) { downloads.push(blob); return 'blob:test'; }, revokeObjectURL() {}},
    XMLSerializer: class { serializeToString(node) { return JSON.stringify(node); } }, setTimeout() {},
  });
  const plane = name => get('trajectory-chart').children.find(node => node.getAttribute('data-plane') === name);
  const frame = name => get('trajectory-chart').children.find(node => node.getAttribute('data-plane-frame') === name);
  const points = name => descendants(plane(name)).find(node => node.tagName === 'polyline')
    .getAttribute('points').split(' ').map(pair => pair.split(',').map(Number));
  function ranges(x, y, z) {
    [x, y, z].forEach((range, axis) => range.forEach((value, end) => {
      get(`trajectory-${'xyz'[axis]}-${end ? 'max' : 'min'}`).value = String(value);
    }));
    get('trajectory-apply-range').fire('click');
  }
  return {get, plane, frame, points, ranges, downloads, links};
}

test('combined planes align X and use one metric scale even when Y/Z spans differ', () => {
  const {ranges, points, frame} = setup();
  // Exercise X-, Y- and Z-limited layouts, with different centers and heights.
  for (const bounds of [[[0, 100], [0, 10], [0, 20]], [[0, 20], [-10, 30], [0, 10]], [[0, 20], [0, 10], [-20, 60]]]) {
    ranges(...bounds);
    const xy = points('xy'), xz = points('xz');
    xy.forEach((point, index) => close(point[0], xz[index][0]));
    const meter = xy[1][0] - xy[0][0];
    close(meter, xy[0][1] - xy[1][1]);
    close(meter, xz[0][1] - xz[1][1]);
    assert.ok(meter > 0);
    close(Number(frame('xy').getAttribute('x')), Number(frame('xz').getAttribute('x')));
    close(Number(frame('xy').getAttribute('width')), Number(frame('xz').getAttribute('width')));
    close(Number(frame('xy').getAttribute('height')) / (bounds[1][1] - bounds[1][0]), meter);
    close(Number(frame('xz').getAttribute('height')) / (bounds[2][1] - bounds[2][0]), meter);
    assert.ok(xz[0][1] > xy[0][1]);
  }
});

test('zoom and pan remain synchronized and range/reset restore the combined view', () => {
  const {get, points, ranges} = setup();
  ranges([0, 20], [-10, 30], [0, 10]);
  const initial = points('xy');
  get('trajectory-zoom-in').fire('click');
  close(points('xy')[1][0] - points('xy')[0][0], (initial[1][0] - initial[0][0]) * 1.25);
  const beforePan = ['xy', 'xz'].map(points);
  get('trajectory-chart').fire('keydown', {key: 'ArrowRight'});
  get('trajectory-chart').fire('keydown', {key: 'ArrowDown'});
  ['xy', 'xz'].forEach((name, index) => {
    close(points(name)[0][0], beforePan[index][0][0] + 20);
    close(points(name)[0][1], beforePan[index][0][1] + 20);
  });
  get('trajectory-reset').fire('click');
  assert.deepEqual(points('xy'), initial);
  close(points('xy')[0][0], points('xz')[0][0]);
});

test('combined SVG preserves both panels, styles, gaps, unique clip paths and one legend', async () => {
  const {get, plane, ranges, downloads, links} = setup();
  ranges([0, 20], [0, 40], [0, 10]);
  get('trajectory-color-0').value = '#123456'; get('trajectory-color-0').fire('input');
  get('trajectory-line-0').value = '8 4'; get('trajectory-line-0').fire('change');
  for (const name of ['xy', 'xz']) {
    const trace = plane(name).children.find(node => node.getAttribute('data-trace') === 'method · trial');
    const lines = descendants(trace).filter(node => node.tagName === 'polyline');
    assert.equal(lines.length, 2); // Missing interval stays disconnected in both projections.
    lines.forEach(line => {
      assert.equal(line.getAttribute('stroke'), '#123456');
      assert.equal(line.getAttribute('stroke-dasharray'), '8 4');
    });
  }
  get('trajectory-download').fire('click');
  assert.equal(links.at(-1).download, 'trajectories_xy_xz.svg');
  assert.equal(downloads[0].type, 'image/svg+xml');
  const saved = JSON.parse(await downloads[0].text());
  const nodes = descendants(saved);
  assert.deepEqual(nodes.filter(node => node.attributes['data-plane']).map(node => node.attributes['data-plane']), ['xy', 'xz']);
  const ids = nodes.map(node => node.attributes.id).filter(Boolean);
  assert.equal(ids.length, new Set(ids).size);
  for (const name of ['xy', 'xz']) assert.ok(ids.includes(`trajectory-clip-${name}`));
  assert.equal(nodes.filter(node => node._text === 'method · trial').length, 1);
  assert.equal(nodes.filter(node => node._text === 'GT').length, 1);
  assert.equal(saved.attributes.width, '1000');
  assert.ok(Number(saved.attributes.height) >= 1050);
  const textY = nodes.filter(node => node.tagName === 'text').map(node => Number(node.attributes.y));
  assert.ok(Math.max(...textY) < Number(saved.attributes.height));
  get('trajectory-gt').checked = false; get('trajectory-gt').fire('change');
  for (const name of ['xy', 'xz']) assert.equal(plane(name).children.filter(node => node.getAttribute('data-trace')).length, 1);
  get('trajectory-none').fire('click');
  assert.equal(get('trajectory-download').disabled, true);
});

test('single-plane and 3D views still render and export after switching from combined mode', () => {
  const {get, plane, links} = setup();
  for (const mode of ['xy', 'xz', '3d', 'xy_xz']) {
    get('trajectory-view').value = mode; get('trajectory-view').fire('change');
    const plots = get('trajectory-chart').children.filter(node => node.getAttribute('data-plane'));
    assert.equal(plots.length, mode === 'xy_xz' ? 2 : 1);
    assert.ok(plane(mode === 'xy_xz' ? 'xy' : mode));
    get('trajectory-download').fire('click');
    assert.equal(links.at(-1).download, `trajectories_${mode}.svg`);
  }
});

test('axis endpoints appear at the frame edges and persist in the combined SVG', async () => {
  const {get, ranges, frame, downloads} = setup();
  ranges([-3, 23], [-7, 43], [-1.3, 10.3]);
  for (const [plane, axis, min, max] of [['xy', 'X', '-3', '23'], ['xz', 'X', '-3', '23'], ['xy', 'Y', '-7', '43'], ['xz', 'Z', '-1.3', '10.3']]) {
    const labels = tickLabels(get, plane, axis), endpoint = labels.at(-1);
    assert.equal(labels[0].textContent, min);
    assert.equal(labels.filter(label => label.textContent === min).length, 1);
    assert.equal(endpoint.textContent, max);
    assert.equal(labels.filter(label => label.textContent === max).length, 1);
    if (axis === 'X') {
      close(Number(labels[0].getAttribute('x')), Number(frame(plane).getAttribute('x')));
      close(Number(endpoint.getAttribute('x')),
      Number(frame(plane).getAttribute('x')) + Number(frame(plane).getAttribute('width')));
    } else {
      close(Number(labels[0].getAttribute('y')), Number(frame(plane).getAttribute('y')) + Number(frame(plane).getAttribute('height')) + 4);
      close(Number(endpoint.getAttribute('y')), Number(frame(plane).getAttribute('y')) + 4);
    }
  }
  const xLabels = plane => tickLabels(get, plane, 'X').map(node => [node.textContent, node.getAttribute('x')]);
  assert.deepEqual(xLabels('xy'), xLabels('xz'));
  get('trajectory-download').fire('click');
  const exported = descendants(JSON.parse(await downloads[0].text()));
  const savedLabels = exported.filter(node => node.attributes['data-tick-axis']).map(node => node._text);
  for (const endpoint of ['-3', '23', '-7', '43', '-1.3', '10.3']) assert.ok(savedLabels.includes(endpoint));
});

test('negative and decimal ranges use a complete equal subdivision with unique endpoints', () => {
  const {get, ranges} = setup();
  for (const [min, max, suppressed] of [[0, 20.01, '20'], [-23, -4.99, '-5'], [0, 0.2001, '0.2'], [0, 20, null]]) {
    ranges([min, max], [min, max], [min, max]);
    for (const [plane, axis] of [['xy', 'X'], ['xz', 'X'], ['xy', 'Y'], ['xz', 'Z']]) {
      const labels = tickLabels(get, plane, axis).map(node => node.textContent);
      assert.equal(labels[0], String(min));
      assert.equal(labels.at(-1), String(max));
      assert.equal(labels.filter(label => label === String(max)).length, 1);
      assertUniform(labels.map(Number));
      if (suppressed) assert.ok(!labels.includes(suppressed), `${plane} ${axis}: ${labels}`);
    }
  }
});

test('automatic ranges and zoom/pan update maxima while preserving matching X labels', () => {
  const {get, ranges, frame} = setup();
  assert.equal(tickLabels(get, 'xy', 'X').at(-1).textContent, '8.225');
  assert.equal(tickLabels(get, 'xy', 'X')[0].textContent, '4.775');
  ranges([0, 23], [0, 43], [0, 10.3]);
  get('trajectory-zoom-in').fire('click');
  assert.equal(tickLabels(get, 'xy', 'X').at(-1).textContent, '20.7');
  assert.equal(tickLabels(get, 'xy', 'X')[0].textContent, '2.3');
  get('trajectory-chart').fire('keydown', {key: 'ArrowRight'});
  get('trajectory-chart').fire('keydown', {key: 'ArrowDown'});
  assert.ok(Number(tickLabels(get, 'xy', 'X').at(-1).textContent) < 20.7);
  const signature = plane => tickLabels(get, plane, 'X').map(node => [node.textContent, node.getAttribute('x')]);
  assert.deepEqual(signature('xy'), signature('xz'));
  for (const [plane, axis] of [['xy', 'X'], ['xz', 'X'], ['xy', 'Y'], ['xz', 'Z']])
    assertUniform(tickValues(tickLabels(get, plane, axis)));
  for (const plane of ['xy', 'xz']) close(Number(tickLabels(get, plane, 'X').at(-1).getAttribute('x')),
    Number(frame(plane).getAttribute('x')) + Number(frame(plane).getAttribute('width')));
  get('trajectory-reset').fire('click');
  assert.equal(tickLabels(get, 'xy', 'X').at(-1).textContent, '23');
  assert.equal(tickLabels(get, 'xy', 'X')[0].textContent, '0');
});

test('single-plane and 3D axes include non-round maxima', () => {
  const {get, ranges} = setup();
  ranges([0, 23], [0, 43], [0, 10.3]);
  for (const mode of ['xy', 'xz', '3d']) {
    get('trajectory-view').value = mode; get('trajectory-view').fire('change');
    const axes = mode === '3d' ? [['X', '23'], ['Y', '43'], ['Z', '10.3']]
      : [['X', '23'], mode === 'xy' ? ['Y', '43'] : ['Z', '10.3']];
    for (const [axis, max] of axes) {
      assert.equal(tickLabels(get, mode, axis)[0].textContent, '0');
      assert.equal(tickLabels(get, mode, axis).at(-1).textContent, max);
    }
  }
});

test('tick density responds to projected axis length and number of label digits', () => {
  const {get, ranges} = setup();
  const values = () => tickLabels(get, 'xy', 'X').map(node => Number(node.textContent.replaceAll(',', '')));
  ranges([0, 100], [0, 10], [0, 10]);
  const wide = values();
  ranges([0, 100], [0, 1000], [0, 10]);
  const narrow = values();
  assert.ok(narrow.length < wide.length);
  assert.equal(narrow[0], 0); assert.equal(narrow.at(-1), 100);
  ranges([1e12, 1e12 + 100], [0, 10], [0, 10]);
  const longLabels = values();
  assert.ok(longLabels.length < wide.length);
  assert.equal(longLabels[0], 1e12); assert.equal(longLabels.at(-1), 1e12 + 100);
  for (const labels of [wide, longLabels]) {
    const step = labels[1] - labels[0];
    const mantissa = step / 10 ** Math.floor(Math.log10(step));
    assert.ok([1, 2, 5].some(value => Math.abs(value - mantissa) < 1e-9));
    assertUniform(labels);
  }
});

test('both endpoints survive short axes without overlapping each other or interior labels', () => {
  const {get, ranges} = setup();
  for (const bounds of [[[0, 0.02], [0, 100], [0, 10]], [[0, 100], [0, 0.02], [0, 10]], [[-20.01, 20.01], [-20.01, 20.01], [-20.01, 20.01]]]) {
    ranges(...bounds);
    for (const [plane, axis, index] of [['xy', 'X', 0], ['xz', 'X', 0], ['xy', 'Y', 1], ['xz', 'Z', 2]]) {
      const labels = tickLabels(get, plane, axis);
      assert.equal(labels[0].textContent, String(bounds[index][0]));
      assert.equal(labels.at(-1).textContent, String(bounds[index][1]));
      for (let i = 1; i < labels.length; i++) {
        const a = labels[i - 1], b = labels[i];
        if (axis === 'X') assert.ok(Number(b.getAttribute('x')) - Number(a.getAttribute('x'))
          >= (a.textContent.length + b.textContent.length) * 13 / 2 + 6 - 1e-9);
        else assert.ok(Number(a.getAttribute('y')) - Number(b.getAttribute('y')) >= 19 - 1e-9);
      }
    }
    assert.deepEqual(tickLabels(get, 'xy', 'X').map(node => [node.textContent, node.getAttribute('x')]),
      tickLabels(get, 'xz', 'X').map(node => [node.textContent, node.getAttribute('x')]));
  }
});

test('narrow ranges far from zero have enough precision to distinguish endpoint labels', () => {
  const {get, ranges} = setup();
  ranges([1000000, 1000000.1], [0, 0.1], [0, 0.1]);
  const labels = tickLabels(get, 'xy', 'X').map(node => node.textContent);
  assert.equal(labels[0], '1,000,000');
  assert.equal(labels.at(-1), '1,000,000.1');
  assert.equal(new Set(labels).size, labels.length);
});

test('requested ranges use steps of two and five in both planes and the saved SVG', async () => {
  const {get, ranges, downloads} = setup();
  for (const [min, max, expected] of [[-2, 6, [-2, 0, 2, 4, 6]],
    [-5, 45, [-5, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45]]]) {
    ranges([min, max], [min, max], [min, max]);
    for (const [plane, axis] of [['xy', 'X'], ['xz', 'X'], ['xy', 'Y'], ['xz', 'Z']]) {
      const labels = tickLabels(get, plane, axis);
      assert.deepEqual(tickValues(labels), expected);
      // Positions as well as values form a uniform grid, including the endpoints.
      assertUniform(labels.map(node => Number(node.getAttribute(axis === 'X' ? 'x' : 'y')) * (axis === 'X' ? 1 : -1)));
    }
    get('trajectory-download').fire('click');
    const exported = descendants(JSON.parse(await downloads.at(-1).text()));
    for (const plane of ['xy', 'xz']) assert.deepEqual(exported.filter(node =>
      node.attributes['data-tick-plane'] === plane && node.attributes['data-tick-axis'] === 'X')
      .map(node => Number(node._text)), expected);
  }
});

test('non-divisible and fractional bounds remain uniform instead of appending short endpoint intervals', () => {
  const {get, ranges} = setup();
  for (const [min, max] of [[-3, 23], [-1.3, 10.3], [0.1, 0.3], [2.31, 20.71]]) {
    ranges([min, max], [min, max], [min, max]);
    for (const [plane, axis] of [['xy', 'X'], ['xz', 'X'], ['xy', 'Y'], ['xz', 'Z']]) {
      const labels = tickLabels(get, plane, axis), values = tickValues(labels);
      close(values[0], min); close(values.at(-1), max);
      assert.ok(values.length > 2);
      assertUniform(values);
      assertUniform(labels.map(node => Number(node.getAttribute(axis === 'X' ? 'x' : 'y')) * (axis === 'X' ? 1 : -1)));
    }
  }
});
