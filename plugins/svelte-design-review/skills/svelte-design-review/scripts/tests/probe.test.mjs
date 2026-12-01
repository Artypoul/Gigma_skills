import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { parseArgs, loadChromium, inspectWidth } from '../probe.mjs';

const local = ['--url', 'http://localhost:5173'];
test('explicit fixture, defaults, custom breakpoints and token scale', () => {
  assert.deepEqual(parseArgs(local, 'layout').widths, [390, 1280]);
  const o = parseArgs([...local, '--widths', '767,768,769,769', '--tokens', '0,4,8', '--epsilon', '0.5'], 'responsive');
  assert.deepEqual(o.widths, [767,768,769]);
  assert.deepEqual(o.tokens, [0,4,8]);
  assert.equal(o.epsilon, 0.5);
});
test('refuse unsafe or invalid options', () => {
  assert.throws(() => parseArgs([], 'layout'));
  assert.throws(() => parseArgs(['--url', 'https://example.com'], 'layout'), /allow-remote/);
  assert.throws(() => parseArgs(['--url', 'file:///tmp/x'], 'layout'));
  assert.throws(() => parseArgs(['--url', 'http://user:pass@localhost'], 'layout'));
  for (const args of [['--widths','320,'],['--widths','0'],['--widths','320.5'],['--tokens','-1'],['--limit','0'],['--screenshots'],['--bogus'],['--height','400','--height','500']]) {
    assert.throws(() => parseArgs([...local, ...args], 'spacing'));
  }
  assert.equal(parseArgs(['--url','https://example.com/fixture?q=secret','--allow-remote'], 'layout').route, 'https://example.com/fixture');
});
test('browser fixture: overflow, overlap, spacing, intentional scroll and read-only guard', { skip: process.env.RUN_BROWSER_TESTS !== '1' }, async () => {
  let writes = 0;
  const server = createServer((req, res) => {
    if (req.method === 'POST') { writes++; res.end('unexpected'); return; }
    res.setHeader('content-type','text/html');
    res.end('<!doctype html><meta name="viewport" content="width=device-width"><style>body{margin:0}main{width:500px;padding:13px}.scroll{width:120px;overflow-x:auto}.child{width:220px}.stack{position:relative;height:100px}.stack span{position:absolute;width:60px;height:60px;left:0;top:0}</style><main><div class="scroll"><div class="child">long</div></div><div class="stack"><span>A</span><span>B</span></div></main><script>fetch("/write",{method:"POST"}).catch(()=>{})</script>');
  });
  await new Promise((ok, fail) => { server.once('error', fail); server.listen(0, '127.0.0.1', ok); });
  let browser;
  try {
    browser = await loadChromium().launch({ headless: true });
    const options = parseArgs(['--url','http://127.0.0.1:' + server.address().port,'--selector','main','--tokens','0,4,8,12,16','--epsilon','0.5'], 'layout');
    const result = await inspectWidth(browser, options, 320);
    assert.ok(result.rootHorizontalOverflow > 0);
    assert.ok(result.candidateCounts.siblingOverlap > 0);
    assert.ok(result.candidates.spacingOutlier.some(x => x.property === 'paddingTop' && x.value === 13));
    assert.ok(result.candidates.viewportSpill.some(x => x.scrollOrClipAncestor) || result.candidates.clipping.some(x => x.overflow === 'auto'));
    assert.equal(writes, 0);
    assert.ok(result.blockedRequests >= 1);
    assert.equal(result.status, 'incomplete');
  } finally {
    try { if (browser) await browser.close(); }
    finally { await new Promise(ok => server.close(ok)); }
  }
});
