const assert = require('node:assert/strict'),
    fs = require('node:fs');
const src = fs.readFileSync(
    'dist/components/tilingsystem/edgeTilingManager.js',
    'utf8'
);
const buildRectangle = a => ({ ...a });
const Manager = eval(
    '(class {' +
        src.slice(
            src.indexOf('  hybridKey ='),
            src.indexOf('  canActivateEdgeTiling(')
        ) +
        src.slice(
            src.indexOf('  needMaximize()'),
            src.indexOf('  _findClosestTileToPosition(')
        ) +
        '})'
);
let n = 0;
for (const [x, y, width, height] of [
    [0, 0, 1080, 2560],
    [1080, 1295, 1920, 1080],
    [-125, 25, 1001, 777],
]) {
    const m = new Manager();
    m._workArea = { x, y, width, height };
    m._edgeTilingOffset = 16;
    const w = width >> 1,
        h = height >> 1;
    for (const [px, py, expected] of [
        [0, 0, [0, 0, w, h]],
        [w, 0, [0, 0, width, height]],
        [width - 1, 0, [w, 0, width - w, h]],
        [0, h, [0, 0, w, height]],
        [width - 1, h, [w, 0, width - w, height]],
        [0, height - 1, [0, h, w, height - h]],
        [w, height - 1, [0, h, width, height - h]],
        [width - 1, height - 1, [w, h, width - w, height - h]],
    ]) {
        const t = m.hybridTarget({ x: x + px, y: y + py });
        assert.deepEqual(
            [t.rect.x - x, t.rect.y - y, t.rect.width, t.rect.height],
            expected
        );
        assert(m.activateHybrid(t));
        assert.equal(m.needMaximize(), px === w && py === 0);
        assert(!m.activateHybrid(t));
        n++;
    }
    m.abortEdgeTiling();
    assert.equal(m.hybridKey, null);
    for (const [px, py] of [
        [8, 8],
        [width - 9, height - 9],
        [w, h],
    ]) {
        assert.equal(m.hybridTarget({ x: x + px, y: y + py }), null);
        n++;
    }
}
console.log(n, 'positions passed');
