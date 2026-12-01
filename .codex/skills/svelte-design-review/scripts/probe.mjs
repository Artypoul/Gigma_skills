import { createRequire } from 'node:module';
import { mkdir, writeFile } from 'node:fs/promises';
import { resolve, dirname } from 'node:path';

const DEFAULT_WIDTHS = { layout: [390, 1280], spacing: [390, 1280], responsive: [320, 375, 390, 768, 1024, 1280, 1440] };
const VALUE_FLAGS = new Set(['url', 'widths', 'height', 'selector', 'tokens', 'epsilon', 'limit', 'out']);
const BOOLEAN_FLAGS = new Set(['allow-remote', 'screenshots']);
const parseNumber = (raw, min, max, integer = false) => {
  if (typeof raw !== 'string' || raw.trim() === '' || !Number.isFinite(Number(raw))) throw new Error('Invalid numeric option');
  const n = Number(raw);
  if (n < min || n > max || (integer && !Number.isInteger(n))) throw new Error('Numeric option outside allowed range');
  return n;
};
const list = (raw, min, max, integer = false) => [...new Set(raw.split(',').map(s => parseNumber(s, min, max, integer)))];

export function parseArgs(args, mode) {
  if (!Object.hasOwn(DEFAULT_WIDTHS, mode)) throw new Error('Unknown probe mode');
  const opts = Object.create(null);
  for (let i = 0; i < args.length; i++) {
    const key = args[i].startsWith('--') ? args[i].slice(2) : '';
    if (Object.hasOwn(opts, key)) throw new Error('Duplicate option: ' + key);
    if (BOOLEAN_FLAGS.has(key)) opts[key] = true;
    else if (VALUE_FLAGS.has(key) && i + 1 < args.length && !args[i + 1].startsWith('--')) opts[key] = args[++i];
    else throw new Error('Unknown option or missing value: ' + key);
  }
  if (!opts.url) throw new Error('--url is required (authorized read-only fixture)');
  let url;
  try { url = new URL(opts.url); } catch { throw new Error('Invalid URL'); }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) throw new Error('Only http(s) without credentials is supported');
  if (!['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) && !opts['allow-remote']) throw new Error('Remote fixture requires explicit --allow-remote');
  const widths = opts.widths ? list(opts.widths, 160, 7680, true) : [...DEFAULT_WIDTHS[mode]];
  if (widths.length > 64) throw new Error('Split more than 64 widths into separate reports');
  const tokens = opts.tokens ? list(opts.tokens, 0, 10000) : [];
  if (tokens.length > 256) throw new Error('Too many spacing tokens');
  const out = opts.out ? resolve(opts.out) : null;
  if (opts.screenshots && !out) throw new Error('--screenshots requires --out');
  return {
    mode, url: url.href, origin: url.origin, route: url.origin + url.pathname,
    widths, height: opts.height ? parseNumber(opts.height, 160, 7680, true) : 900,
    selector: opts.selector || 'body', tokens, epsilon: opts.epsilon ? parseNumber(opts.epsilon, 0, 20) : 1,
    limit: opts.limit ? parseNumber(opts.limit, 1, 20000, true) : 5000,
    out, screenshots: Boolean(opts.screenshots)
  };
}

export function loadChromium() {
  const require = createRequire(resolve(process.cwd(), 'package.json'));
  for (const pkg of ['playwright', '@playwright/test']) {
    let candidate;
    try { candidate = require.resolve(pkg); } catch (error) {
      if (error?.code === 'MODULE_NOT_FOUND') continue;
      throw error;
    }
    const module = require(candidate);
    if (module.chromium?.launch) return module.chromium;
  }
  throw new Error('Playwright is not available in the project; use its existing authorized browser workflow. No dependency was installed.');
}

// Executed within the browser, no imports, storage access, text capture or DOM mutation.
// All reported anomalies are candidates; semantic context and screenshots determine findings.
export function collectGeometry({ selector, tokens, epsilon, limit }) {
  const roots = document.querySelectorAll(selector);
  if (roots.length !== 1) throw new Error('Scope must match exactly one element');
  const root = roots[0];
  const viewWidth = document.documentElement.clientWidth;
  const viewHeight = document.documentElement.clientHeight;
  const round = n => Math.round(n * 1000) / 1000;
  const rect = el => {
    const r = el.getBoundingClientRect();
    return { x: round(r.x), y: round(r.y), width: round(r.width), height: round(r.height), right: round(r.right), bottom: round(r.bottom) };
  };
  const pathCache = new WeakMap();
  function path(el) {
    if (!el) return null;
    if (pathCache.has(el)) return pathCache.get(el);
    const parts = [];
    let node = el;
    while (node && !pathCache.has(node)) {
      let i = 1;
      for (let prev = node.previousElementSibling; prev; prev = prev.previousElementSibling) {
        if (prev.localName === node.localName && prev.namespaceURI === node.namespaceURI) i++;
      }
      parts.unshift(CSS.escape(node.localName || node.tagName.toLowerCase()) + ':nth-of-type(' + i + ')');
      node = node.parentElement;
    }
    const key = (node ? pathCache.get(node) + ' > ' : '') + parts.join(' > ');
    pathCache.set(el, key);
    return key;
  }
  const visible = (el, style, r) => style.display !== 'none' && style.visibility !== 'hidden' && style.visibility !== 'collapse' && el.getClientRects().length > 0 && r.width > 0 && r.height > 0;
  const props = ['paddingTop','paddingRight','paddingBottom','paddingLeft','marginTop','marginRight','marginBottom','marginLeft','rowGap','columnGap'];
  const px = v => /^-?(?:\d+(?:\.\d+)?|\.\d+)px$/.test(v) ? Number(v.slice(0, -2)) : null;
  const clipping = new Set(['auto','scroll','hidden','clip','overlay']);
  const candidates = { viewportSpill: [], contentOverflow: [], clipping: [], siblingOverlap: [], spacingOutlier: [] };
  const candidateCounts = Object.fromEntries(Object.keys(candidates).map(k => [k, 0]));
  const cap = 2000;
  const add = (kind, item) => { candidateCounts[kind]++; if (candidates[kind].length < cap) candidates[kind].push(item); };
  const records = [];
  const groups = new Map();
  let examined = 0;
  let truncated = false;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
  let el = root;
  for (; el; el = walker.nextNode()) {
    if (examined >= limit) { truncated = true; break; }
    examined++;
    const style = getComputedStyle(el), r = rect(el);
    if (!visible(el, style, r)) continue;
    const element = path(el);
    const parent = path(el.parentElement);
    const spacing = Object.fromEntries(props.map(k => [k, px(style[k])]));
    const entry = {
      element, parent, tag: el.localName, rect: r,
      position: style.position, display: style.display, boxSizing: style.boxSizing,
      overflowX: style.overflowX, overflowY: style.overflowY,
      clientWidth: el.clientWidth, clientHeight: el.clientHeight, scrollWidth: el.scrollWidth, scrollHeight: el.scrollHeight,
      minWidth: style.minWidth, maxWidth: style.maxWidth, minHeight: style.minHeight,
      gridTemplateColumns: style.gridTemplateColumns, flexDirection: style.flexDirection, flexWrap: style.flexWrap,
      alignItems: style.alignItems, justifyContent: style.justifyContent, flexShrink: style.flexShrink, flexGrow: style.flexGrow,
      transform: style.transform, fontSize: style.fontSize, fontWeight: style.fontWeight, lineHeight: style.lineHeight,
      spacing
    };
    records.push(entry);
    if (parent) {
      if (!groups.has(parent)) groups.set(parent, []);
      groups.get(parent).push(entry);
    }
    // Document horizontal spill: report nearest scroll/clip ancestor as context.
    if (r.x < -epsilon || r.right > viewWidth + epsilon) {
      let nearest = null;
      for (let ancestor = el.parentElement; ancestor; ancestor = ancestor.parentElement) {
        if (clipping.has(getComputedStyle(ancestor).overflowX)) { nearest = path(ancestor); break; }
      }
      add('viewportSpill', { element, rect: r, left: round(Math.max(0, -r.x)), right: round(Math.max(0, r.right - viewWidth)), scrollOrClipAncestor: nearest, position: style.position });
    }
    if (el.clientWidth > 0 && el.scrollWidth - el.clientWidth > epsilon || el.clientHeight > 0 && el.scrollHeight - el.clientHeight > epsilon) {
      add('contentOverflow', { element, x: Math.max(0, el.scrollWidth - el.clientWidth), y: Math.max(0, el.scrollHeight - el.clientHeight), overflowX: style.overflowX, overflowY: style.overflowY });
    }
    // Nearest clipping ancestor per axis, based on border box; approximate and
    // deliberately not an accessibility or complete clipping verdict.
    let xFound = false, yFound = false;
    for (let ancestor = el.parentElement; ancestor && (!xFound || !yFound); ancestor = ancestor.parentElement) {
      if (ancestor === document.body || ancestor === document.documentElement) break;
      const as = getComputedStyle(ancestor), ar = rect(ancestor);
      if (!xFound && clipping.has(as.overflowX)) {
        xFound = true;
        if (r.x < ar.x - epsilon || r.right > ar.right + epsilon) add('clipping', { element, ancestor: path(ancestor), axis: 'x', overflow: as.overflowX });
      }
      if (!yFound && clipping.has(as.overflowY)) {
        yFound = true;
        if (r.y < ar.y - epsilon || r.bottom > ar.bottom + epsilon) add('clipping', { element, ancestor: path(ancestor), axis: 'y', overflow: as.overflowY });
      }
    }
    if (tokens.length) for (const [property, value] of Object.entries(spacing)) {
      if (value === null) continue;
      const nearest = tokens.reduce((a, b) => Math.abs(a - value) <= Math.abs(b - value) ? a : b);
      if (Math.abs(value - nearest) > epsilon) add('spacingOutlier', { element, property, value, nearest, delta: round(value - nearest) });
    }
  }
  let pairs = 0, pairBudgetExhausted = false;
  const siblingGroups = [];
  const budget = 20000;
  for (const [parent, peers] of groups) {
    // Measured positions and distances only, not a normative alignment rule.
    const byTag = new Map();
    for (const peer of peers) {
      if (!byTag.has(peer.tag)) byTag.set(peer.tag, []);
      byTag.get(peer.tag).push(peer);
    }
    for (const [tag, same] of byTag) {
      if (same.length < 2) continue;
      siblingGroups.push({ parent, tag, count: same.length, items: same.map(p => ({ element: p.element, ...p.rect })) });
    }
    for (let i = 0; i < peers.length; i++) {
      if (pairBudgetExhausted) break;
      for (let j = i + 1; j < peers.length; j++) {
        if (pairs >= budget) { pairBudgetExhausted = true; break; }
        pairs++;
        const a = peers[i], b = peers[j], ar = a.rect, br = b.rect;
        const w = Math.min(ar.right, br.right) - Math.max(ar.x, br.x), h = Math.min(ar.bottom, br.bottom) - Math.max(ar.y, br.y);
        if (w > epsilon && h > epsilon && w * h >= 0.05 * Math.min(ar.width * ar.height, br.width * br.height)) {
          add('siblingOverlap', { parent, first: a.element, second: b.element, width: round(w), height: round(h), positions: [a.position, b.position] });
        }
      }
    }
  }
  const rootScrollWidth = Math.max(document.documentElement.scrollWidth, document.body?.scrollWidth || 0);
  return {
    viewport: { width: viewWidth, height: viewHeight, innerWidth, innerHeight, dpr: devicePixelRatio },
    rootFontSize: getComputedStyle(document.documentElement).fontSize,
    rootScrollWidth, rootHorizontalOverflow: Math.max(0, rootScrollWidth - viewWidth),
    scope: path(root), scopeVisible: records.some(r => r.element === path(root)),
    examined, visible: records.length, truncated, pairs, pairBudgetExhausted,
    candidatesTruncated: Object.keys(candidates).filter(k => candidateCounts[k] > candidates[k].length),
    candidateCounts, candidates, siblingGroups, records
  };
}

export async function inspectWidth(browser, options, width) {
  const context = await browser.newContext({ viewport: { width, height: options.height }, deviceScaleFactor: 1, serviceWorkers: 'block' });
  try {
    let blockedRequests = 0, failedRequests = 0, pageErrors = 0;
    const page = await context.newPage();
    await context.route('**/*', async route => {
      const request = route.request();
      const method = request.method();
      let crossOriginNavigation = false;
      if (request.isNavigationRequest()) {
        try {
          if (request.frame() === page.mainFrame()) crossOriginNavigation = new URL(request.url()).origin !== options.origin;
        } catch { crossOriginNavigation = true; }
      }
      if (!['GET', 'HEAD'].includes(method) || crossOriginNavigation) {
        blockedRequests++;
        await route.abort('blockedbyclient');
      } else await route.continue();
    });
    page.on('requestfailed', () => failedRequests++);
    page.on('pageerror', () => pageErrors++);
    const response = await page.goto(options.url, { waitUntil: 'domcontentloaded', timeout: 30000 });
    if (!response || !response.ok() || new URL(page.url()).origin !== options.origin) throw new Error('Fixture navigation failed or crossed the authorized origin');
    const locator = page.locator(options.selector);
    await locator.first().waitFor({ state: 'visible', timeout: 10000 });
    if (await locator.count() !== 1) throw new Error('Scope must match exactly one element');
    const readiness = await page.evaluate(async () => {
      if (!document.fonts) return false;
      let timer;
      try {
        return await Promise.race([
          document.fonts.ready.then(() => document.fonts.status === 'loaded', () => false),
          new Promise(resolve => { timer = setTimeout(() => resolve(false), 5000); })
        ]);
      } finally { clearTimeout(timer); }
    });
    const data = await page.evaluate(collectGeometry, { selector: options.selector, tokens: options.tokens, epsilon: options.epsilon, limit: options.limit });
    if (!data.scopeVisible) throw new Error('Scope has no visible rendered box');
    let screenshot = null;
    if (options.screenshots) {
      screenshot = options.out + '.' + width + 'x' + options.height + '.png';
      await page.screenshot({ path: screenshot, fullPage: true, timeout: 15000 });
    }
    const incomplete = !readiness || blockedRequests > 0 || failedRequests > 0 || pageErrors > 0 || data.truncated || data.pairBudgetExhausted || data.candidatesTruncated.length > 0;
    return { requestedWidth: width, status: incomplete ? 'incomplete' : 'measured', fontsReady: readiness, blockedRequests, failedRequests, pageErrors, screenshot, ...data };
  } finally { await context.close(); }
}

export async function run(mode, args = process.argv.slice(2)) {
  const options = parseArgs(args, mode);
  if (options.out) await mkdir(dirname(options.out), { recursive: true });
  const chromium = loadChromium();
  const browser = await chromium.launch({ headless: true });
  const report = { schemaVersion: 1, mode, route: options.route, requestedWidths: options.widths, requestedHeight: options.height, browser: browser.version(), selector: options.selector, tokens: options.tokens, epsilon: options.epsilon, limit: options.limit, note: 'Diagnostic evidence only; candidates require manual verification. No interactions or visual score.', results: [] };
  try {
    for (const width of options.widths) {
      try { report.results.push(await inspectWidth(browser, options, width)); }
      catch (error) {
        // Raw browser errors may contain private URL/query/session details.
        report.results.push({ requestedWidth: width, status: 'error', errorType: error?.name || 'Error', message: 'Fixture navigation, scope, measurement or capture failed; reproduce in the authorized project browser for details.' });
      }
    }
  } finally { await browser.close(); }
  const json = JSON.stringify(report, null, 2) + '\n';
  if (options.out) await writeFile(options.out, json, { encoding: 'utf8' });
  else process.stdout.write(json);
  if (report.results.some(r => r.status === 'error')) process.exitCode = 1;
  return report;
}

export function cli(mode) {
  run(mode).catch(error => {
    process.stderr.write('Probe failed: ' + (error?.name || 'Error') + '. Check options, installed Playwright/browser and authorized fixture.\n');
    process.exitCode = 1;
  });
}
