import { createRequire } from 'node:module';
import { mkdir, writeFile, lstat, realpath, readFile } from 'node:fs/promises';
import { resolve, dirname, join, relative, isAbsolute, sep } from 'node:path';
import { createHash, randomUUID } from 'node:crypto';

const DEFAULT_WIDTHS={layout:[390,1280],spacing:[390,1280],responsive:[320,375,390,768,1024,1280,1440]};
const VALUE_FLAGS=new Set(['url','widths','height','selector','tokens','epsilon','limit','out','fixture-id','ready-selector','revision','phase','run-id','baseline-run','allow-paths','theme','locale','state','timeout']);
const BOOLEAN_FLAGS=new Set(['screenshots']);
const parseNumber=(raw,min,max,integer=false)=>{
  if(typeof raw!=='string'||raw.trim()===''||!Number.isFinite(Number(raw)))throw Error('Invalid numeric option');
  const n=Number(raw);if(n<min||n>max||integer&&!Number.isInteger(n))throw Error('Numeric option outside allowed range');return n;
};
const list=(raw,min,max,integer=false)=>[...new Set(raw.split(',').map(s=>parseNumber(s,min,max,integer)))];
const safeId=(value,name)=>{if(typeof value!=='string'||!/^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(value)||/^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$/i.test(value))throw Error('Invalid '+name);return value};
const sha=v=>createHash('sha256').update(v).digest('hex');
export function parseArgs(args,mode){
  if(!Object.hasOwn(DEFAULT_WIDTHS,mode))throw Error('Unknown probe mode');
  const opts=Object.create(null);
  for(let i=0;i<args.length;i++){
    const key=args[i].startsWith('--')?args[i].slice(2):'';
    if(Object.hasOwn(opts,key))throw Error('Duplicate option '+key);
    if(BOOLEAN_FLAGS.has(key))opts[key]=true;
    else if(VALUE_FLAGS.has(key)&&i+1<args.length&&!args[i+1].startsWith('--'))opts[key]=args[++i];
    else throw Error('Unknown option or missing value: '+key);
  }
  if(!opts.url)throw Error('--url is required (authorized disposable fixture)');
  let url;try{url=new URL(opts.url)}catch{throw Error('Invalid URL')}
  if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.search||url.hash)throw Error('Only http(s) without credentials, query or fragment is supported');
  if(!['localhost','127.0.0.1','[::1]'].includes(url.hostname))throw Error('Only isolated loopback fixtures are supported; use a separate authorized browser workflow for remote fixtures');
  const fixtureId=safeId(opts['fixture-id'],'fixture-id');
  const widths=opts.widths?list(opts.widths,160,7680,true):[...DEFAULT_WIDTHS[mode]];
  if(widths.length>64)throw Error('Split more than 64 widths into separate reports');
  const tokens=opts.tokens?list(opts.tokens,0,10000):[];
  if(tokens.length>256)throw Error('Too many spacing tokens');
  const out=opts.out?resolve(opts.out):null;
  if(opts.screenshots&&!out)throw Error('--screenshots requires --out directory');
  const revision=opts.revision??null;
  if(out&&!/^[a-f0-9]{40}$/.test(revision??''))throw Error('Persistent evidence requires --revision (full Git SHA)');
  const phase=opts.phase??'review';
  if(!['before','after','review'].includes(phase))throw Error('Invalid phase');
  const runId=safeId(opts['run-id']??randomUUID(),'run-id');
  const baselineRun=opts['baseline-run']?safeId(opts['baseline-run'],'baseline-run'):null;
  if(phase==='after'&&(!out||!baselineRun))throw Error('After phase requires --out and --baseline-run');
  if(baselineRun&&(phase!=='after'||baselineRun===runId))throw Error('Invalid baseline reference');
  const allowPaths=opts['allow-paths']?[...new Set(opts['allow-paths'].split(','))]:[];
  for(const path of allowPaths)if(!/^\/[A-Za-z0-9_.\/-]+$/.test(path)||path==='/'||path.includes('//')||path.split('/').some(x=>x==='..'||x==='.'))throw Error('Invalid explicit fixture path');
  return {mode,url:url.href,origin:url.origin,route:url.origin+url.pathname,routePath:url.pathname,widths,height:opts.height?parseNumber(opts.height,160,7680,true):900,
    selector:opts.selector||'body',tokens,epsilon:opts.epsilon?parseNumber(opts.epsilon,0,20):1,limit:opts.limit?parseNumber(opts.limit,1,20000,true):5000,
    out,screenshots:!!opts.screenshots,fixtureId,readySelector:opts['ready-selector']??null,revision,phase,runId,baselineRun,allowPaths,
    declared:{theme:safeId(opts.theme??'default','theme'),locale:safeId(opts.locale??'default','locale'),state:safeId(opts.state??'normal','state')},timeout:opts.timeout?parseNumber(opts.timeout,100,30000,true):10000};
}
export function loadChromium(){
  const require=createRequire(resolve(process.cwd(),'package.json'));
  for(const pkg of ['playwright','@playwright/test']){
    let candidate;try{candidate=require.resolve(pkg)}catch(error){if(error?.code==='MODULE_NOT_FOUND')continue;throw error}
    const module=require(candidate);if(module.chromium?.launch)return module.chromium;
  }
  throw Error('Installed Playwright is required; no dependency was installed');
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


export function allowedFixtureRequest(options,url,method,mainFrame,navigation){
  if(!['GET','HEAD'].includes(method)||!mainFrame)return false;
  let u;try{u=new URL(url)}catch{return false}
  if(u.origin!==options.origin||u.username||u.password||!['http:','https:'].includes(u.protocol))return false;
  // Do not allow encoded path traversal/separators to escape a literal prefix.
  if(/%|\\/i.test(u.pathname))return false;
  if(navigation)return u.pathname===options.routePath&&!u.search&&!u.hash;
  return u.pathname===options.routePath&&!u.search||options.allowPaths.some(p=>p.endsWith('/')?u.pathname.startsWith(p):u.pathname===p);
}
const signals=({selector,readySelector})=>{
  const root=document.querySelector(selector);
  return {ready:!!readySelector&&document.querySelectorAll(readySelector).length===1,
    fonts:!!document.fonts&&document.fonts.status==='loaded',
    images:!!root&&Array.from(root.querySelectorAll('img')).every(img=>img.complete&&img.naturalWidth>0),
    scroll:{x:scrollX,y:scrollY},focus:document.activeElement?.localName??null,
    locale:document.documentElement.lang||null,theme:matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'};
};
const waitAssets=async({selector,timeout})=>{
  const root=document.querySelector(selector);let timer;
  try {
    await Promise.race([Promise.all([document.fonts?.ready,...Array.from(root?.querySelectorAll('img')??[]).map(img=>img.decode().catch(()=>{}))]),new Promise(ok=>{timer=setTimeout(ok,timeout)})]);
  }finally{clearTimeout(timer)}
};
const geometryFingerprint=(data,meta,route)=>sha(JSON.stringify({data,meta,route}));
export async function inspectWidth(browser,options,width){
  const context=await browser.newContext({viewport:{width,height:options.height},deviceScaleFactor:1,serviceWorkers:'block',
    ...(options.declared.theme==='light'||options.declared.theme==='dark'?{colorScheme:options.declared.theme}:{}),
    ...(options.declared.locale!=='default'?{locale:options.declared.locale}:{})});
  try{
    let blockedRequests=0,failedRequests=0,pageErrors=0;
    if(typeof context.routeWebSocket!=='function')return {requestedWidth:width,status:'incomplete',reason:'WebSocket isolation unavailable',blockedRequests,failedRequests,pageErrors};
    await context.routeWebSocket('**/*',async socket=>{blockedRequests++;await socket.close()});
    const page=await context.newPage();
    await context.route('**/*',async route=>{
      const req=route.request();let main=false;
      try{main=req.frame()===page.mainFrame()}catch{}
      if(!allowedFixtureRequest(options,req.url(),req.method(),main,req.isNavigationRequest())){blockedRequests++;await route.abort('blockedbyclient');return}
      // route.continue may follow a redirect outside the allowlist. Fetch with zero redirects and reject any redirect response.
      let response;
      try{
        response=await route.fetch({maxRedirects:0,timeout:options.timeout});
        if(response.status()>=300&&response.status()<400&&response.status()!==304){blockedRequests++;await route.abort('blockedbyclient')}
        else await route.fulfill({response});
      }catch{failedRequests++;await route.abort('failed').catch(()=>{})}
      finally{if(response)await response.dispose().catch(()=>{})}
    });
    page.on('popup',popup=>{blockedRequests++;void popup.close().catch(()=>{})});
    page.on('requestfailed',()=>failedRequests++);
    page.on('pageerror',()=>pageErrors++);
    const response=await page.goto(options.url,{waitUntil:'domcontentloaded',timeout:options.timeout});
    if(!response||!response.ok()||page.url()!==options.url)throw Error('Fixture navigation failed or changed route');
    const locator=page.locator(options.selector);
    await locator.first().waitFor({state:'visible',timeout:options.timeout});
    if(await locator.count()!==1)throw Error('Scope must match exactly one element');
    let readyTimeout=false;
    if(options.readySelector){
      try{await page.locator(options.readySelector).first().waitFor({state:'attached',timeout:options.timeout})}catch{readyTimeout=true}
    }
    await page.evaluate(waitAssets,{selector:options.selector,timeout:Math.min(options.timeout,5000)});
    const args={selector:options.selector,tokens:options.tokens,epsilon:options.epsilon,limit:options.limit};
    const signalArgs={selector:options.selector,readySelector:options.readySelector};
    let data,meta,shot=null,stable=false,attempts=0,beforeHash=null,afterHash=null;
    for(let i=0;i<3;i++){
      attempts=i+1;
      const first=await page.evaluate(collectGeometry,args),firstMeta=await page.evaluate(signals,signalArgs),firstRoute=page.url();
      // Bounded quiet window plus post-capture fingerprint. This is not atomic.
      await new Promise(ok=>setTimeout(ok,100));
      data=await page.evaluate(collectGeometry,args);meta=await page.evaluate(signals,signalArgs);
      beforeHash=geometryFingerprint(data,meta,page.url());
      if(options.screenshots)shot=await page.screenshot({fullPage:false,timeout:options.timeout});
      const after=await page.evaluate(collectGeometry,args),afterMeta=await page.evaluate(signals,signalArgs);
      afterHash=geometryFingerprint(after,afterMeta,page.url());
      stable=geometryFingerprint(first,firstMeta,firstRoute)===beforeHash&&beforeHash===afterHash&&page.url()===options.url;
      if(stable)break;
    }
    if(!data.scopeVisible)throw Error('Scope has no visible rendered box');
    const limitations=[];
    if(!options.readySelector||readyTimeout||!meta.ready)limitations.push('app-ready-not-proven');
    if(!meta.fonts||!meta.images)limitations.push('assets-not-ready');
    if(!stable)limitations.push('capture-drift');
    if(!options.screenshots||!options.out||!options.revision)limitations.push('persistent-screenshot-pair-missing');
    if(blockedRequests||failedRequests||pageErrors)limitations.push('blocked-or-failed-requests-or-page-errors');
    if(data.truncated||data.pairBudgetExhausted||data.candidatesTruncated.length)limitations.push('collector-budget-truncated');
    return {requestedWidth:width,status:limitations.length?'incomplete':'measured',limitations,appReady:meta.ready&&!readyTimeout,fontsReady:meta.fonts,imagesReady:meta.images,
      stable,attempts,beforeHash,afterHash,actual:meta,blockedRequests,failedRequests,pageErrors,screenshotBytes:shot,...data};
  }finally{await context.close()}
}
async function existingSafeDirectory(path){
  const absolute=resolve(path),actual=await realpath(absolute);
  if(actual!==absolute||!(await lstat(absolute)).isDirectory())throw Error('Artifact root must be an existing real directory without symlinks');
  return absolute;
}
async function writeExclusive(path,bytes){
  await writeFile(path,bytes,{flag:'wx',mode:0o600});return {sha256:sha(bytes),bytes:Buffer.byteLength(bytes)};
}
export function exitCodeFor(report){
  if(report.schemaVersion!==2||!Array.isArray(report.results)||!Array.isArray(report.matrix)||!report.matrix.length)return 1;
  if(report.fatal||report.results.some(r=>r.status==='error'))return 1;
  const planned=new Set(report.matrix.map(x=>x.caseId)),seen=new Set(report.results.map(x=>x.caseId));
  if(planned.size!==report.matrix.length||seen.size!==report.results.length||[...seen].some(id=>!planned.has(id)))return 1;
  if(report.status!=='measured'||report.results.length!==report.matrix.length||report.results.some(r=>r.status!=='measured'))return 2;
  for(const result of report.results){
    if(!result.appReady||!result.stable||!result.fontsReady||!result.imagesReady||result.beforeHash!==result.afterHash||
       !['geometry','screenshot'].every(kind=>result.artifacts?.some(a=>a.kind===kind&&/^[a-f0-9]{64}$/.test(a.sha256)&&a.bytes>0)))return 2;
  }
  return 0;
}
export async function verifyManifestArtifacts(report,runDir){
  if(exitCodeFor(report)!==0)throw Error('Incomplete manifest');
  safeId(report.runId,'manifest run ID');
  if(!['before','after','review'].includes(report.phase)||!/^[a-f0-9]{40}$/.test(report.revision??'')||!/^[a-f0-9]{64}$/.test(report.matrixSignature??''))throw Error('Invalid manifest identity');
  const root=await existingSafeDirectory(runDir);
  for(const result of report.results){
    safeId(result.caseId,'manifest case ID');
    if(!Array.isArray(result.artifacts)||result.artifacts.length!==2||new Set(result.artifacts.map(a=>a.kind)).size!==2)throw Error('Duplicate or missing artifacts');
    for(const artifact of result.artifacts){
      const expected=report.phase+'/'+result.caseId+'/'+(artifact.kind==='geometry'?'geometry.json':artifact.kind==='screenshot'?'screenshot.png':'invalid');
      if(artifact.path!==expected||artifact.kind!=='geometry'&&artifact.kind!=='screenshot')throw Error('Artifact identity mismatch');
      const path=join(root,artifact.path);
      if(!path.startsWith(root+sep)||await realpath(path)!==path||!(await lstat(path)).isFile())throw Error('Unsafe evidence file');
      const bytes=await readFile(path);
      if(bytes.length!==artifact.bytes||sha(bytes)!==artifact.sha256)throw Error('Evidence hash mismatch');
    }
  }
  return true;
}
const stringify=v=>JSON.stringify(v,null,2)+'\n';
export async function run(mode,args=process.argv.slice(2)){
  const options=parseArgs(args,mode);
  const matrix=options.widths.map(width=>({caseId:'w'+width+'-h'+options.height,width,height:options.height,fixture:options.fixtureId,...options.declared,route:options.routePath,dpr:1,zoom:1}));
  const signature=sha(JSON.stringify({mode,matrix,selector:options.selector,readySelector:options.readySelector,tokens:options.tokens,epsilon:options.epsilon,limit:options.limit}));
  const report={schemaVersion:2,runId:options.runId,phase:options.phase,revision:options.revision,fixture:options.fixtureId,mode,route:options.routePath,matrix,matrixSignature:signature,
    baselineRun:options.baselineRun,comparison:'not-requested',browser:null,startedAt:new Date().toISOString(),status:'incomplete',results:[],
    redaction:'geometry only; screenshots may contain fixture data; local use only',note:'Diagnostic geometry; not a visual, accessibility, interaction or technical gate.'};
  let runDir,phaseDir,browser,baseline;
  if(options.out){
    const root=await existingSafeDirectory(options.out);
    runDir=join(root,options.runId);
    // Exclusive run allocation: no overwrite, even if a run was interrupted.
    await mkdir(runDir,{mode:0o700});
    phaseDir=join(runDir,options.phase);await mkdir(phaseDir,{mode:0o700});
    // A surviving start marker makes interrupted runs explicit.
    await writeExclusive(join(runDir,'started.json'),stringify({runId:options.runId,phase:options.phase,revision:options.revision,matrixSignature:signature,status:'incomplete'}));
  }
  try{
    if(options.baselineRun){
      const baseDir=await existingSafeDirectory(join(options.out,options.baselineRun));
      const baselinePath=join(baseDir,'manifest.json');
      if(await realpath(baselinePath)!==baselinePath)throw Error('Unsafe baseline manifest');
      baseline=JSON.parse(await readFile(baselinePath,'utf8'));
      await verifyManifestArtifacts(baseline,baseDir);
      report.comparison=baseline.runId===options.baselineRun&&baseline.phase==='before'&&baseline.status==='measured'&&baseline.matrixSignature===signature?'comparable':'non-comparable';
    }
    browser=await loadChromium().launch({headless:true});
    report.browser=browser.version();
    if(baseline&&baseline.browser!==report.browser)report.comparison='non-comparable';
    for(const c of matrix){
      let dir,artifacts=[],capturedAt=null;
      try{
        if(phaseDir){dir=join(phaseDir,c.caseId);await mkdir(dir,{mode:0o700})}
        capturedAt=new Date().toISOString();
        const result=await inspectWidth(browser,options,c.width);
        const {screenshotBytes,...geometry}=result;
        if(dir){
          const geometryPath=join(dir,'geometry.json');
          artifacts.push({kind:'geometry',path:relative(runDir,geometryPath).split(sep).join('/'),...await writeExclusive(geometryPath,stringify(geometry))});
          if(screenshotBytes){
            const imagePath=join(dir,'screenshot.png');
            artifacts.push({kind:'screenshot',path:relative(runDir,imagePath).split(sep).join('/'),...await writeExclusive(imagePath,screenshotBytes)});
          }
        }
        report.results.push({caseId:c.caseId,capturedAt,artifacts,...geometry});
      }catch(error){
        report.results.push({caseId:c.caseId,requestedWidth:c.width,status:'error',capturedAt,artifacts,errorType:error?.name||'Error',message:'Fixture navigation, measurement or capture failed; inspect authorized fixture locally'});
      }
    }
  }catch(error){report.fatal={type:error?.name||'Error',message:'Fixture/browser initialization failed'}}
  finally{if(browser)try{await browser.close()}catch{report.fatal={type:'BrowserCloseError',message:'Browser cleanup failed'}}}
  report.finishedAt=new Date().toISOString();
  report.status=report.fatal||report.results.some(x=>x.status==='error')?'error':report.results.length===matrix.length&&report.results.every(x=>x.status==='measured')&&report.comparison!=='non-comparable'?'measured':'incomplete';
  if(runDir){
    if(report.status==='measured')try{await verifyManifestArtifacts(report,runDir)}catch{report.status='error';report.fatal={type:'ArtifactIntegrityError',message:'Evidence artifact verification failed'}}
    await writeExclusive(join(runDir,'manifest.json'),stringify(report));
  }
  else process.stdout.write(stringify(report));
  return report;
}
export function cli(mode){
  run(mode).then(report=>{process.exitCode=exitCodeFor(report)}).catch(()=>{process.stderr.write('Probe failed: invalid options, unsafe/colliding output or unavailable fixture.\n');process.exitCode=1});
}
