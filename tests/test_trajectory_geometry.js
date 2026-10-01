const assert = require('node:assert/strict');
const test = require('node:test');
const {cameraBasis, clipPolyline} = require('../slam_evaluation/trajectory_viewer.js');

const dot = (a, b) => a.reduce((sum, value, axis) => sum + value * b[axis], 0);
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-12, `${a} != ${b}`);

test('camera basis stays orthonormal and right-handed through rotation', () => {
  for (const azimuth of [-Math.PI, -1, 0, Math.PI / 4, 2, Math.PI]) {
    for (const elevation of [-1.5, 0, Math.PI / 6, 1.5]) {
      const basis = cameraBasis(azimuth, elevation);
      for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) close(dot(basis[i], basis[j]), i === j ? 1 : 0);
      const normal = cross(basis[0], basis[1]);
      normal.forEach((value, axis) => close(value, basis[2][axis]));
      close(dot(normal, basis[2]), 1); // determinant +1: no reflections.
    }
  }
});

test('initial view looks from above positive X/Y and retains positive Z upward', () => {
  const [right, up, towardViewer] = cameraBasis(Math.PI / 4, Math.PI / 6);
  assert.ok(towardViewer.every(value => value > 0));
  assert.ok(right[0] < 0 && right[1] > 0);
  assert.ok(up[0] < 0 && up[1] < 0 && up[2] > 0);
  const sideView = cameraBasis(0, 0);
  assert.equal(dot(sideView[0], [0, 1, 0]), 1);
  assert.equal(dot(sideView[1], [0, 0, 1]), 1);
});

test('clipping keeps intersections even when both endpoints are outside', () => {
  const box = [[0, 1], [0, 1], [0, 1]];
  assert.deepEqual(clipPolyline([[-1, .5, .5], [2, .5, .5]], box, [0, 1, 2]), [[[0, .5, .5], [1, .5, .5]]]);
  assert.deepEqual(clipPolyline([[-1, 2, .5], [2, 2, .5]], box, [0, 1, 2]), []);
});

test('leaving and reentering a box does not create a line along its boundary', () => {
  const box = [[0, 1], [0, 1], [0, 1]];
  const result = clipPolyline([[.5, .2, .5], [2, .2, .5], [2, .8, .5], [.5, .8, .5]], box, [0, 1, 2]);
  assert.equal(result.length, 2);
  assert.equal(result[0].at(-1)[0], 1);
  assert.equal(result[1][0][0], 1);
  assert.equal(result[0].at(-1)[1], .2);
  assert.equal(result[1][0][1], .8);
});

test('2D projections clip only displayed axes and preserve single points', () => {
  const box = [[0, 1], [0, 1], [0, 1]];
  assert.deepEqual(clipPolyline([[.5, .5, 10]], box, [0, 1]), [[[.5, .5, 10]]]);
  assert.deepEqual(clipPolyline([[.5, .5, 10]], box, [0, 2]), []);
  assert.deepEqual(clipPolyline([], box, [0, 1, 2]), []);
});
