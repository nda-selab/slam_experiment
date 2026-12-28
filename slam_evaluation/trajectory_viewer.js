/* Embedded in comparison_viewer.html; no network or browser dependencies. */
const trajectoryGeometry = {
  cameraBasis(azimuth, elevation) {
    const ca = Math.cos(azimuth), sa = Math.sin(azimuth);
    const ce = Math.cos(elevation), se = Math.sin(elevation);
    // Camera right × camera up = toward viewer. The determinant is +1.
    // No world-axis sign flips: world X × world Y = world Z.
    return [[-sa, ca, 0], [-se * ca, -se * sa, ce], [ce * ca, ce * sa, se]];
  },
  clipPolyline(points, bounds, axes) {
    if (points.length === 1) return axes.every(axis => points[0][axis] >= bounds[axis][0]
      && points[0][axis] <= bounds[axis][1]) ? [points] : [];
    const result = [];
    let current = null;
    for (let index = 1; index < points.length; index++) {
      const a = points[index - 1], b = points[index];
      let enter = 0, leave = 1;
      for (const axis of axes) {
        const delta = b[axis] - a[axis];
        if (delta === 0) {
          if (a[axis] < bounds[axis][0] || a[axis] > bounds[axis][1]) { enter = 1; leave = 0; }
        } else {
          const t0 = (bounds[axis][0] - a[axis]) / delta;
          const t1 = (bounds[axis][1] - a[axis]) / delta;
          enter = Math.max(enter, Math.min(t0, t1));
          leave = Math.min(leave, Math.max(t0, t1));
        }
      }
      if (enter > leave) { current = null; continue; }
      const at = t => a.map((value, axis) => value + t * (b[axis] - value));
      if (!current || enter > 0) { current = [at(enter)]; result.push(current); }
      current.push(at(leave));
      if (leave < 1) current = null;
    }
    return result;
  }
};
if (typeof module !== 'undefined' && module.exports) module.exports = trajectoryGeometry;
if (typeof document !== 'undefined') (() => {
  'use strict';
  const data = JSON.parse(document.getElementById('plot-data').textContent);
  const trajectories = data.trajectories;
  const svg = document.getElementById('trajectory-chart');
  const view = document.getElementById('trajectory-view');
  const showGT = document.getElementById('trajectory-gt');
  const status = document.getElementById('trajectory-status');
  const download = document.getElementById('trajectory-download');
  const trialsBox = document.getElementById('trajectory-trials');
  const ns = 'http://www.w3.org/2000/svg';
  if (!trajectories) {
    status.textContent = '比較用の軌跡データがありません．評価結果から比較を再実行してください．';
    document.querySelectorAll('[aria-label="軌跡の表示設定"] input, [aria-label="軌跡の表示設定"] button, [aria-label="軌跡の表示設定"] select')
      .forEach(control => { control.disabled = true; });
    return;
  }
  const palette = ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e',
    '#17becf', '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#003f5c',
    '#bc5090', '#ffa600', '#2f4b7c', '#665191', '#a05195', '#d45087',
    '#f95d6a', '#4e79a7', '#59a14f'];
  const groupNames = [...new Set(trajectories.trials.map(trial => trial.group))];
  const dashes = ['', '8 4', '2 3', '8 3 2 3', '12 4', '8 3 2 3 2 3'];
  const dashNames = ['実線', '破線', '点線', '一点鎖線', '長破線', '二点鎖線'];
  const checks = [], groupChecks = [];
  const traces = trajectories.trials.map((trial, index) => {
    const groupIndex = groupNames.indexOf(trial.group);
    const colorIndex = data.groups.findIndex(group => group.name === trial.group);
    const ordinal = trajectories.trials.slice(0, index).filter(other => other.group === trial.group).length;
    return {...trial, name: `${trial.group} · ${trial.label}`, color: palette[(colorIndex < 0 ? groupIndex : colorIndex) % palette.length],
      dash: dashes[ordinal % dashes.length]};
  });
  const gtTrace = {name: 'GT', color: '#101828', dash: '', segments: trajectories.gt};
  let axisLimits = [null, null, null];
  let axisSteps = [null, null, null];
  const rangeInputs = [...'xyz'].map(axis => ['min', 'max'].map(end => document.getElementById(`trajectory-${axis}-${end}`)));
  const stepInputs = [...'xyz'].map(axis => document.getElementById(`trajectory-${axis}-step`)); 
  const tickWarnings = new Set();
  const rangeError = document.getElementById('trajectory-range-error');
  let yaw, pitch, zoom, pan, drag = null;
  const left = 100, right = 950, top = 75, bottom = 440;
  function element(tag, attributes = {}, parent = svg) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    parent.appendChild(node);
    return node;
  }
  function text(x, y, value, attributes = {}) {
    const node = element('text', {x, y, fill: '#344054', 'font-size': 13, 'font-family': 'sans-serif', ...attributes});
    node.textContent = value;
    return node;
  }
  function line(a, b, attributes = {}, parent = svg) {
    return element('line', {x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: '#d0d5dd', ...attributes}, parent);
  }
  function reset() {
    yaw = Math.PI / 4; pitch = Math.PI / 6; zoom = 1; pan = [0, 0];
    draw();
  }
  function rotate(point) {
    return trajectoryGeometry.cameraBasis(yaw, pitch).map(row => row.reduce((sum, value, axis) => sum + value * point[axis], 0));
  }
  function ticks(min, max, position, fontSize = 13, anchor = 'middle', axis = 0) {
    if (!Number.isFinite(min) || !Number.isFinite(max) || !(min < max)) return [];
    const step = axisSteps[axis];
    if (step !== null) {
      const first = Math.ceil(min / step - 1e-9);
      const last = Math.floor(max / step + 1e-9);
      const count = last - first + 1;
      if (Number.isSafeInteger(first) && Number.isSafeInteger(last)
          && count > 0 && count <= 100) {
        return Array.from({length: count}, (_, index) => {
          const value = (first + index) * step || 0;
          const [x, y] = position(value);
          const label = value.toLocaleString('en-US', {maximumSignificantDigits: 15});
          return {value, label, x, y};
        });
      }
      tickWarnings.add('XYZ'[axis]);
    }
    const span = max - min;
    // Retain the default six significant digits, adding precision for narrow
    // ranges far from zero so the two endpoints remain distinguishable.
    const digits = Math.min(17, Math.max(6,
      Math.ceil(Math.log10(Math.max(Math.abs(min), Math.abs(max)))) - Math.floor(Math.log10(span)) + 3));
    const format = value => Number(value.toPrecision(digits)).toLocaleString('en-US', {maximumSignificantDigits: digits});
    const makeTick = value => {
      const [x, y] = position(value);
      return {value, label: format(value), x, y};
    };
    // One em per character conservatively bounds numeric sans-serif labels.
    const box = tick => {
      const width = tick.label.length * fontSize;
      const left = tick.x - (anchor === 'middle' ? width / 2 : anchor === 'end' ? width : 0);
      return {left, right: left + width, y: tick.y};
    };
    const separated = (a, b) => a.right + 6 <= b.left || b.right + 6 <= a.left
      || Math.abs(a.y - b.y) >= fontSize + 6;
    const firstTick = makeTick(min), lastTick = makeTick(max);
    const dx = lastTick.x - firstTick.x, dy = lastTick.y - firstTick.y;
    // If even the endpoint labels overlap, move their labels outward. The tick
    // marks/grid lines stay at the actual endpoints and the metric scale is unchanged.
    if (!separated(box(firstTick), box(lastTick))) {
      if (Math.abs(dx) >= Math.abs(dy)) {
        const a = box(firstTick), b = box(lastTick);
        const offset = ((dx >= 0 ? a.right - b.left : b.right - a.left) + 8) / 2;
        firstTick.x -= Math.sign(dx || 1) * offset;
        lastTick.x += Math.sign(dx || 1) * offset;
      } else {
        const offset = (fontSize + 8 - Math.abs(dy)) / 2;
        firstTick.y -= Math.sign(dy) * offset;
        lastTick.y += Math.sign(dy) * offset;
      }
      return [firstTick, lastTick];
    }
    // Select a complete uniform grid; never remove individual ticks. Prefer
    // 4–10 intervals at a 1/2/5 × 10^n step whose multiples include both bounds.
    // This gives -2..6 a step of 2, and -5..45 a step of 5 (including zero).
    const candidates = [];
    for (let intervals = 1; intervals <= 10; intervals++) {
      const step = span / intervals;
      if (!Number.isFinite(step) || step <= 0) continue;
      const grid = Array.from({length: intervals + 1}, (_, index) =>
        index === 0 ? firstTick : index === intervals ? lastTick : makeTick(min + index * step));
      if (!grid.every((tick, index) => index === 0 ||
          (tick.value > grid[index - 1].value && tick.label !== grid[index - 1].label &&
            separated(box(tick), box(grid[index - 1]))))) continue;
      const magnitude = 10 ** Math.floor(Math.log10(step));
      const mantissa = step / magnitude;
      const nearInteger = value => Math.abs(value - Math.round(value)) <= 1e-8;
      const aligned = [1, 2, 5, 10].some(value => Math.abs(mantissa - value) <= 1e-8)
        && nearInteger(min / step) && nearInteger(max / step);
      candidates.push({intervals, aligned, grid});
    }
    const aligned = candidates.filter(candidate => candidate.aligned);
    const preferred = aligned.find(candidate => candidate.intervals >= 4);
    if (preferred) return preferred.grid;
    if (aligned.length) return aligned.at(-1).grid;
    // Arbitrary bounds (including zoom/pan ranges) may not admit a readable
    // decimal step. Divide the exact range evenly, aiming for five intervals.
    candidates.sort((a, b) => Math.abs(a.intervals - 5) - Math.abs(b.intervals - 5)
      || a.intervals - b.intervals);
    return candidates.length ? candidates[0].grid : [firstTick, lastTick];
  }

  function draw() {
    tickWarnings.clear();
    const selected = traces.filter((_, index) => checks[index].checked);
    if (showGT.checked) selected.push(gtTrace);
    svg.replaceChildren();
    const legend = selected.map(trace => ({trace, lines: trace.name.match(/[\s\S]{1,105}/gu) || ['']}));
    const combined = view.value === 'xy_xz';
    const legendTop = combined ? 1002 : 512;
    const height = Math.max(combined ? 1050 : 560, legendTop - 2 + legend.reduce((sum, item) => sum + item.lines.length, 0) * 22);
    svg.setAttribute('viewBox', `0 0 1000 ${height}`);
    element('rect', {width: 1000, height, fill: 'white'});
    text(500, 30, `Trajectories — ${combined ? 'XY / XZ' : view.value.toUpperCase()}`, {'text-anchor': 'middle', 'font-size': 20});
    text(500, 52, `Alignment: ${trajectories.alignment} · right-handed XYZ · equal axis scale · meters`, {'text-anchor': 'middle'});
    const bounds = [[Infinity, -Infinity], [Infinity, -Infinity], [Infinity, -Infinity]];
    let count = 0;
    for (const trace of selected) for (const segment of trace.segments) for (const point of segment) {
      count++;
      point.forEach((value, axis) => {
        bounds[axis][0] = Math.min(bounds[axis][0], value);
        bounds[axis][1] = Math.max(bounds[axis][1], value);
      });
    }
    download.disabled = !count;
    if (!count) {
      status.textContent = 'GTまたは表示する試行を選択してください．';
      return;
    }
    bounds.forEach((bound, axis) => {
      if (axisLimits[axis]) bounds[axis] = axisLimits[axis].slice();
      else {
        const padding = (bound[1] - bound[0] || 1) * 0.075;
        bound[0] -= padding; bound[1] += padding;
      }
    });
    const center = bounds.map(([min, max]) => min / 2 + max / 2);
    // Fit both projections at one pixels-per-meter factor, including unequal Y/Z spans.
    const sharedScale = Math.min((right - left) / (bounds[0][1] - bounds[0][0]),
      (bottom - top) / (bounds[1][1] - bounds[1][0]),
      (bottom - top) / (bounds[2][1] - bounds[2][0]));
    const planes = combined ? ['xy', 'xz'] : [view.value];
    for (const [index, plane] of planes.entries()) {
      const top = combined ? 100 + index * 465 : 75;
      const bottom = top + 365;
      if (combined) text((left + right) / 2, top - 18, `${plane.toUpperCase()} plane`, {'text-anchor': 'middle', 'font-weight': 650});
      const vertical = plane === 'xy' ? 1 : 2;
      const radius = Math.hypot(...bounds.map(([min, max]) => max - min)) / 2;
      // One pixels-per-meter factor for all axes; 3D is an orthographic projection.
      const scale = zoom * (combined ? sharedScale : plane === '3d'
        ? Math.min(right - left, bottom - top) / (2.3 * radius)
        : Math.min((right - left) / (bounds[0][1] - bounds[0][0]),
          (bottom - top) / (bounds[vertical][1] - bounds[vertical][0])));
      const origin = [(left + right) / 2 + pan[0], (top + bottom) / 2 + pan[1]];
      const project = point => {
        const local = point.map((value, axis) => value - center[axis]);
        const pair = plane === '3d' ? rotate(local) : [local[0], local[vertical]];
        return [origin[0] + pair[0] * scale, origin[1] - pair[1] * scale];
      };
      const defs = element('defs');
      const axisColors = ['#b42318', '#027a48', '#175cd3'];
      axisColors.forEach((color, axis) => {
        const marker = element('marker', {id: `trajectory-arrow-${plane}-${axis}`, viewBox: '0 0 8 8', refX: 7, refY: 4,
          markerWidth: 6, markerHeight: 6, orient: 'auto-start-reverse'}, defs);
        element('path', {d: 'M0 0 L8 4 L0 8 Z', fill: color}, marker);
      });
      // In 2D, letterbox the axes rather than stretching one world axis.
      const baseScale = scale / zoom;
      const frameLeft = plane === '3d' ? left : (left + right - baseScale * (bounds[0][1] - bounds[0][0])) / 2;
      const frameRight = plane === '3d' ? right : left + right - frameLeft;
      const frameTop = plane === '3d' ? top : (top + bottom - baseScale * (bounds[vertical][1] - bounds[vertical][0])) / 2;
      const frameBottom = plane === '3d' ? bottom : top + bottom - frameTop;
      const clip = element('clipPath', {id: `trajectory-clip-${plane}`}, defs);
      element('rect', {x: frameLeft, y: frameTop, width: frameRight - frameLeft, height: frameBottom - frameTop}, clip);
      const plot = element('g', {'data-plane': plane, 'clip-path': `url(#trajectory-clip-${plane})`});
      const visibleBounds = bounds.map(bound => bound.slice());
      if (plane === '3d') {
        for (let corner = 0; corner < 8; corner++) {
          const point = bounds.map((bound, axis) => bound[(corner >> axis) & 1]);
          for (let axis = 0; axis < 3; axis++) if (!(corner & (1 << axis))) {
            const end = point.slice(); end[axis] = bounds[axis][1];
            line(project(point), project(end), {}, plot);
          }
        }
        const base = bounds.map(bound => bound[0]);
        for (let axis = 0; axis < 3; axis++) {
          const end = base.slice(); end[axis] = bounds[axis][1];
          line(project(base), project(end), {stroke: axisColors[axis], 'marker-end': `url(#trajectory-arrow-${plane}-${axis})`}, plot);
          const p = project(end);
          if (p[0] >= left && p[0] <= right && p[1] >= top && p[1] <= bottom)
            text(p[0] + 8, p[1] - 10, `${'XYZ'[axis]} [m]`, {'font-weight': 650});
          const tickPosition = value => {
            const mark = base.slice(); mark[axis] = value;
            const [x, y] = project(mark);
            return [x + 4, y + 14];
          };
          for (const tick of ticks(...bounds[axis], tickPosition, 10, 'start', axis)) {
            const {value} = tick;
            const mark = base.slice(); mark[axis] = value;
            const xy = project(mark);
            if (xy[0] < left || xy[0] > right || xy[1] < top || xy[1] > bottom) continue;
            line([xy[0] - 3, xy[1]], [xy[0] + 3, xy[1]], {stroke: '#667085'}, plot);
            text(tick.x, tick.y, tick.label, {'font-size': 10,
              'data-tick-plane': plane, 'data-tick-axis': 'XYZ'[axis]});
          }
        }
      } else {
        // Derive ranges from the source bounds, avoiding pixel round-trip error
        // that would otherwise turn an exact zero endpoint into a tiny residual.
        const xInset = (bounds[0][1] - bounds[0][0]) * (1 - 1 / zoom) / 2;
        const yInset = (bounds[vertical][1] - bounds[vertical][0]) * (1 - 1 / zoom) / 2;
        const xRange = [bounds[0][0] + xInset - pan[0] / scale, bounds[0][1] - xInset - pan[0] / scale];
        const yRange = [bounds[vertical][0] + yInset + pan[1] / scale, bounds[vertical][1] - yInset + pan[1] / scale];
        visibleBounds[0] = xRange; visibleBounds[vertical] = yRange;
        const xTickPosition = value => [origin[0] + (value - center[0]) * scale, frameBottom + 22];
        const yTickPosition = value => [frameLeft - 10, origin[1] - (value - center[vertical]) * scale + 4];
        for (const tick of ticks(...xRange, xTickPosition, 13, 'middle', 0)) {
          const {value} = tick;
          const [x] = xTickPosition(value);
          line([x, frameTop], [x, frameBottom], {}, plot);
          text(tick.x, tick.y, tick.label, {'text-anchor': 'middle', 'data-tick-plane': plane, 'data-tick-axis': 'X'});
        }
        for (const tick of ticks(...yRange, yTickPosition, 13, 'end', vertical)) {
          const {value} = tick;
          const y = origin[1] - (value - center[vertical]) * scale;
          line([frameLeft, y], [frameRight, y], {}, plot);
          text(tick.x, tick.y, tick.label, {'text-anchor': 'end',
            'data-tick-plane': plane, 'data-tick-axis': 'XYZ'[vertical]});
        }
        text((left + right) / 2, frameBottom + 48, 'X [m]', {'text-anchor': 'middle'});
        text(frameLeft - 65, (top + bottom) / 2, `${'XYZ'[vertical]} [m]`, {transform: `rotate(-90 ${frameLeft - 65} ${(top + bottom) / 2})`, 'text-anchor': 'middle'});
        element('rect', {'data-plane-frame': plane, x: frameLeft, y: frameTop, width: frameRight - frameLeft, height: frameBottom - frameTop, fill: 'none', stroke: '#98a2b3'});
      }
      for (const trace of selected) {
        const group = element('g', {'data-trace': trace.name}, plot);
        const axes = plane === '3d' ? [0, 1, 2] : [0, vertical];
        for (const segment of trace.segments.flatMap(points => trajectoryGeometry.clipPolyline(points, visibleBounds, axes))) {
          if (!segment.length) continue;
          element('polyline', {points: segment.map(point => project(point).join(',')).join(' '),
            fill: 'none', stroke: trace.color, 'stroke-width': trace.name === 'GT' ? 2.5 : 1.8,
            'stroke-dasharray': trace.dash, 'stroke-linejoin': 'round'}, group);
          if (segment.length === 1) {
            const [cx, cy] = project(segment[0]);
            element('circle', {cx, cy, r: 3, fill: trace.color}, group);
          }
        }
      }
      if (plane === '3d') {
        // This fixed-position orientation triad follows the same camera as the data.
        const anchor = [885, 130];
        for (let axis = 0; axis < 3; axis++) {
          const unit = [0, 0, 0]; unit[axis] = 1;
          const direction = rotate(unit);
          const end = [anchor[0] + direction[0] * 40, anchor[1] - direction[1] * 40];
          line(anchor, end, {stroke: axisColors[axis], 'stroke-width': 2, 'marker-end': `url(#trajectory-arrow-${plane}-${axis})`, 'data-axis': 'XYZ'[axis]});
          text(end[0] + (direction[0] < 0 ? -10 : 10), end[1] - 5, `+${'XYZ'[axis]}`, {'text-anchor': 'middle', fill: axisColors[axis]});
        }
      }
    }
    let yy = legendTop;
    for (const {trace, lines} of legend) {
      line([left, yy - 4], [left + 30, yy - 4], {stroke: trace.color, 'stroke-width': 2.5, 'stroke-dasharray': trace.dash});
      for (const label of lines) { text(left + 40, yy, label); yy += 22; }
    }
    status.textContent = `${selected.length - (showGT.checked ? 1 : 0)}試行${showGT.checked ? '＋GT' : ''}．位置合わせ：${trajectories.alignment}．共通有効時刻の軌跡を各最大${trajectories.max_points}点で表示．欠測区間は接続しない．`;
    if (tickWarnings.size) {
      status.textContent += ` ${[...tickWarnings].join('・')}軸：指定間隔では目盛を表示できないため自動設定を使用．`;
    }
  }
  function syncGroups() {
    for (const {checkbox, indices} of groupChecks) {
      const count = indices.filter(index => checks[index].checked).length;
      checkbox.checked = count === indices.length;
      checkbox.indeterminate = count > 0 && count < indices.length;
    }
  }
  function styleControls(parent, trace, key, swatch = null) {
    const controls = document.createElement('div'); controls.className = 'trajectory-style';
    const color = document.createElement('input'); color.type = 'color'; color.value = trace.color;
    color.id = `trajectory-color-${key}`; color.setAttribute('aria-label', `${trace.name}の色`); color.title = `${trace.name}の色`;
    const dash = document.createElement('select'); dash.id = `trajectory-line-${key}`;
    dash.setAttribute('aria-label', `${trace.name}の線種`);
    dashes.forEach((value, index) => {
      const option = document.createElement('option'); option.value = value; option.textContent = dashNames[index]; dash.appendChild(option);
    });
    dash.value = trace.dash;
    color.addEventListener('input', () => { trace.color = color.value; if (swatch) swatch.style.backgroundColor = trace.color; draw(); });
    dash.addEventListener('change', () => { trace.dash = dash.value; draw(); });
    controls.append(color, dash); parent.appendChild(controls);
  }
  styleControls(document.getElementById('trajectory-gt-style'), gtTrace, 'gt');
  for (const name of groupNames) {
    const indices = traces.map((trace, index) => trace.group === name ? index : -1).filter(index => index >= 0);
    const row = document.createElement('label'); row.className = 'group';
    const checkbox = document.createElement('input'); checkbox.type = 'checkbox'; checkbox.checked = true;
    row.append(checkbox, document.createTextNode(name)); trialsBox.appendChild(row);
    groupChecks.push({checkbox, indices});
    checkbox.addEventListener('change', () => { indices.forEach(index => { checks[index].checked = checkbox.checked; }); syncGroups(); draw(); });
    for (const index of indices) {
      const trial = traces[index];
      const label = document.createElement('label'); label.className = 'group trial';
      const check = document.createElement('input'); check.type = 'checkbox'; check.checked = true;
      const swatch = document.createElement('span'); swatch.className = 'swatch'; swatch.style.backgroundColor = trial.color;
      label.append(check, swatch, document.createTextNode(trial.label)); trialsBox.appendChild(label);
      styleControls(trialsBox, trial, index, swatch);
      checks[index] = check;
      check.addEventListener('change', () => { syncGroups(); draw(); });
    }
  }
  document.getElementById('trajectory-apply-range').addEventListener('click', () => {
    const candidate = [];
    rangeError.textContent = '';
    rangeInputs.flat().forEach(input => input.removeAttribute('aria-invalid'));
    for (const [axis, inputs] of rangeInputs.entries()) {
      const blank = inputs.map(input => input.value === '' && !input.validity.badInput);
      if (blank.every(Boolean)) { candidate.push(null); continue; }
      const values = inputs.map(input => input.valueAsNumber);
      if (blank.some(Boolean) || !values.every(Number.isFinite)
          || !(values[0] < values[1]) || !Number.isFinite(values[1] - values[0])) {
        rangeError.textContent = `${'XYZ'[axis]}軸は有限の最小値・最大値を両方入力し，最小値 < 最大値にしてください．`;
        inputs.forEach(input => input.setAttribute('aria-invalid', 'true'));
        inputs[0].focus();
        return;
      }
      candidate.push(values);
    }
    const steps = stepInputs.map(input =>
      input.value === '' && !input.validity.badInput
        ? null : input.valueAsNumber);
    if (steps.some(step => step !== null && (!Number.isFinite(step) || step <= 0))) {
      rangeError.textContent = '目盛間隔には有限の正数を指定してください．';
      return;
    }
    axisSteps = steps;
    axisLimits = candidate;
    zoom = 1;
    pan = [0, 0];
    draw();
  });
  document.getElementById('trajectory-auto-range').addEventListener('click', () => {
    axisLimits = [null, null, null];
    axisSteps = [null, null, null];
    [...rangeInputs.flat(), ...stepInputs].forEach(input => {
      input.value = '';
      input.removeAttribute('aria-invalid');
    });
    rangeError.textContent = '';
    zoom = 1;
    pan = [0, 0];
    draw();
  });
  function changeZoom(factor) { zoom = Math.max(0.2, Math.min(20, zoom * factor)); draw(); }
  view.addEventListener('change', reset);
  showGT.addEventListener('change', draw);
  document.getElementById('trajectory-reset').addEventListener('click', reset);
  document.getElementById('trajectory-zoom-in').addEventListener('click', () => changeZoom(1.25));
  document.getElementById('trajectory-zoom-out').addEventListener('click', () => changeZoom(0.8));
  for (const [id, checked] of [['trajectory-all', true], ['trajectory-none', false]]) {
    document.getElementById(id).addEventListener('click', () => { checks.forEach(check => { check.checked = checked; }); syncGroups(); draw(); });
  }
  svg.addEventListener('wheel', event => { event.preventDefault(); changeZoom(Math.exp(-Math.sign(event.deltaY) * 0.12)); }, {passive: false});
  svg.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    drag = [event.clientX, event.clientY]; svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener('pointermove', event => {
    if (!drag) return;
    const dx = event.clientX - drag[0], dy = event.clientY - drag[1];
    drag = [event.clientX, event.clientY];
    if (view.value === '3d' && !event.shiftKey) {
      yaw += dx * 0.01; pitch = Math.max(-1.5, Math.min(1.5, pitch + dy * 0.01));
    } else {
      const ratio = 1000 / svg.getBoundingClientRect().width;
      pan[0] += dx * ratio; pan[1] += dy * ratio;
    }
    draw();
  });
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) svg.addEventListener(event, () => { drag = null; });
  svg.addEventListener('keydown', event => {
    const directions = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
    if (directions[event.key]) {
      event.preventDefault();
      const [x, y] = directions[event.key];
      if (view.value === '3d' && !event.shiftKey) {
        yaw += x * 0.1; pitch = Math.max(-1.5, Math.min(1.5, pitch + y * 0.1));
      } else { pan[0] += x * 20; pan[1] += y * 20; }
      draw();
    } else if (['+', '=', '-', 'Home'].includes(event.key)) {
      event.preventDefault();
      if (event.key === 'Home') reset(); else changeZoom(event.key === '-' ? 0.8 : 1.25);
    }
  });
  download.addEventListener('click', () => {
    const exported = svg.cloneNode(true);
    exported.setAttribute('width', '1000'); exported.setAttribute('height', svg.viewBox.baseVal.height);
    const blob = new Blob([new XMLSerializer().serializeToString(exported)], {type: 'image/svg+xml'});
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a'); link.href = url; link.download = `trajectories_${view.value}.svg`;
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  reset();
})();
