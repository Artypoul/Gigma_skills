"""Exercise the skill's shipped HTML offline using the browser on the runner."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "skills" / "visualize-code" / "assets" / "code-map.html"
MODEL = re.compile(r'(<script type="application/json" id="model">)(.*?)(</script>)', re.S)
BROWSER = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")

# The harness loads the unmodified file from disk in a size-controlled frame.
PROBE = r"""
const frame = document.querySelector('iframe');
frame.addEventListener('load', () => {
  const doc = frame.contentDocument;
  const q = selector => doc.querySelector(selector);
  function check(ok, message) { if (!ok) throw Error(message); }
  try {
    if (MODE === 'invalid' || MODE === 'one-sided') {
      check(q('#viewer').hidden && q('#problem').textContent.length > 0, 'invalid model was accepted');
    } else if (MODE === 'player') {
      const w=frame.contentWindow, active=()=>q('#count').textContent;
      const oldSet=w.setTimeout, oldClear=w.clearTimeout;
      let tick=null;
      w.setTimeout = fn => { tick=fn; return 17; };
      w.clearTimeout = () => { tick=null; };
      function advance() { const fn=tick; tick=null; check(typeof fn==='function','missing replay tick'); fn(); }
      try {
        check(active()==='1 / 3' && q('#play').getAttribute('aria-pressed')==='false','must not autoplay');
        check(!q('#effect').hidden && q('#before').textContent.includes('put_nowait'), 'first call arguments');
        q('#play').click(); advance();
        check(active()==='2 / 3' && q('#after').textContent==='AB','next pictured state');
        q('#play').click(); check(tick===null,'pause kept timer');
        q('#play').click(); advance();
        check(active()==='3 / 3' && tick===null && q('#play').getAttribute('aria-pressed')==='false','end of replay');
        q('#play').click(); check(active()==='1 / 3' && tick,'replay from end');
        q('#scrub').value=1; q('#scrub').dispatchEvent(new w.Event('input'));
        check(active()==='2 / 3' && tick===null, 'scrub should stop replay');
        q('#play').click();
        q('#view').selectedIndex=2; q('#view').dispatchEvent(new w.Event('change'));
        check(q('#play').hidden && tick===null && !q('#compare').hidden,'comparison played sequentially');
        check(doc.querySelectorAll('#variants article').length===2 && q('#variants a'),'comparison cards and evidence');
        doc.querySelectorAll('#variants button')[1].click(); check(active()==='2 / 2','select comparison branch');
        q('#view').selectedIndex=1; q('#view').dispatchEvent(new w.Event('change')); q('#next').click();
        check(q('#before').textContent===q('#after').textContent && q('#relation').textContent.includes('raise Full'),'failure branch');
        if (w.innerWidth<=670) check(q('.board').clientWidth<=q('.map').clientWidth && q('.map').scrollWidth<=q('.map').clientWidth+1,'mobile topology clipped');
      } finally { w.setTimeout=oldSet; w.clearTimeout=oldClear; }
    } else if (MODE === 'no-effects') {
      check(!q('#viewer').hidden && q('#effect').hidden && q('#play').hidden,'legacy data gained state or timed playback');
      q('#next').click(); check(q('#sources a') && q('#count').textContent==='2 / 3','existing navigation');
    } else if (MODE === 'reduced') {
      q('#next').click();
      check(frame.contentWindow.matchMedia('(prefers-reduced-motion: reduce)').matches &&
            !q('.pulse') && q('.edge.active') && q('#after').textContent==='AB','reduced motion loses information');
    } else if (MODE === 'two-projects') {
      check(!q('#viewer').hidden, 'two sources rejected');
      const links = [...doc.querySelectorAll('#sources a')].map(a => a.href);
      check(links.length === 2 && links.some(u=>u.includes('/second/service/blob/')), 'callee reference');
    } else if (MODE === 'coverage') {
      check(q('#view').options.length === 3, 'unplaced nodes not collected');
      check(doc.querySelectorAll('.node').length === 3, 'explicit isolated node lost');
      const obstacle = [...doc.querySelectorAll('.node')].find(n=>n.textContent.includes('Queue.put') && !n.textContent.includes('nowait'));
      check(!!obstacle, 'missing intermediate component');
      function avoidsCard() {
        const edge = q('.edge.active'), len = edge.getTotalLength();
        const {offsetLeft:x,offsetTop:y,offsetWidth:w,offsetHeight:h} = obstacle;
        for (let i=1; i<len; i+=2) {
          const p=edge.getPointAtLength(i);
          if (p.x>x && p.x<x+w && p.y>y && p.y<y+h) return false;
        }
        return true;
      }
      check(avoidsCard(),'forward edge crosses unrelated node');
      q('#next').click(); check(avoidsCard(),'return edge crosses unrelated node');
      const setView = i => { q('#view').selectedIndex=i; q('#view').dispatchEvent(new frame.contentWindow.Event('change')); };
      setView(1);
      check(q('#inventory').open && q('#actions').hidden && !q('.edge'), 'standalone component controls');
      check(doc.querySelectorAll('.node').length===1 && q('#components a'), 'standalone source');
      setView(2); check(q('#view').selectedOptions[0].textContent==='Компоненты вне сценариев','unassigned inventory');
      check(doc.querySelectorAll('.node').length===2 && q('#sources').children.length===0, 'unassigned nodes or stale evidence');
      setView(0); check(!q('#actions').hidden && q('#count').textContent==='1 / 2', 'return to nonempty view');
    } else if (MODE === 'trace') {
      check(q('#state').textContent === 'Наблюдалось в трассе', 'trace label');
      check(q('#trace').textContent === 'capture-2 / span-3', 'trace reference');
      check(q('#sources li:last-child').textContent.includes('snapshot-2'), 'local source');
      check(q('#detail').textContent === '</scr'+'ipt><b>literal</b>', 'literal data was interpreted');
      for (const [i,label] of [[1,'Предположение'],[2,'Нет подтверждения']]) {
        q('#next').click();
        check(q('#state').textContent === label && q('.edge.active.uncertain'), 'uncertain edge '+i);
      }
    } else {
      check(!q('#viewer').hidden && !q('#problem').textContent, 'viewer did not open');
      check(q('#view').options.length === 3, 'views');
      for (const [index, total] of [3,2,2].entries()) {
        q('#view').selectedIndex = index;
        q('#view').dispatchEvent(new frame.contentWindow.Event('change'));
        check(q('#prev').disabled, 'first step');
        for (let step=0; step<total; step++) {
          check(q('#count').textContent === (step+1)+' / '+total, 'counter');
          check(doc.querySelectorAll('.edge.active').length===1, 'active arrow');
          check(q('.steps [aria-current="step"]').textContent===q('#stepTitle').textContent, 'active detail');
          check(q('#sources a').href.startsWith('https://github.com/python/cpython/blob/60403a5409ff2c3f3b07dd2ca91a7a3e096839c7/Lib/queue.py#L'), 'source revision');
          if (step+1<total) q('#next').click();
        }
        check(q('#next').disabled, 'last step');
        q('#prev').click();
        check(q('#count').textContent === (total-1)+' / '+total, 'back');
      }
      check(doc.documentElement.scrollWidth <= frame.contentWindow.innerWidth, 'page overflow');
      check(doc.defaultView.performance.getEntriesByType('resource').every(r => !/^https?:/.test(r.name)), 'external resource');
    }
    document.querySelector('output').textContent = 'PASS';
  } catch (err) { document.querySelector('output').textContent = String(err); }
});
"""

class VisualizeCodeBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not BROWSER:
            if os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_OS") == "Linux":
                raise RuntimeError("This regression requires Chrome on the Linux runner.")
            raise unittest.SkipTest("Chrome or Chromium is required for the offline HTML regression.")

    def probe(self, width, mode="sample"):
        html = TEMPLATE.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if mode not in ("sample","player","reduced"):
                model = json.loads(MODEL.search(html)[2])
                step = model["views"][0]["steps"][0]
                if mode == "no-effects":
                    for view in model["views"]:
                        view.pop("kind", None)
                        for item in view["steps"]:
                            item.pop("effect", None)
                            item.pop("verb", None)
                elif mode == "legacy":
                    model.pop("schemaVersion")
                    for node in model["nodes"]:
                        node.pop("source")
                        node.pop("refs")
                elif mode == "coverage":
                    first = dict(step, to="fifo")
                    back = dict(step, **{"from":"fifo", "to":"entry"})
                    model["views"] = [dict(name="Across layers", caption="Out and back", nodes=["put"], steps=[first,back]),
                                      dict(name="Single component",caption="Declared separately",nodes=["prio"],steps=[])]
                elif mode in ("one-sided","two-projects"):
                    model["sources"].append(dict(id="two",repo="second/service",rev="b"*40))
                    next(n for n in model["nodes"] if n["id"]=="put")["source"]="two"
                    model["views"] = [dict(name="Contract",caption="Both endpoints",steps=[step])]
                    if mode=="two-projects":
                        step["refs"].append(["two","server.py",10,20])
                elif mode == "invalid":
                    step["to"] = "missing-node"
                else:
                    model["sources"].append(dict(id="local", label="Second project", revision="snapshot-2"))
                    step.update(status="trace", observation="capture-2 / span-3", detail="</script><b>literal</b>")
                    step["refs"].append(["local", "worker.py", 1, 4])
                    for pos, status in enumerate(("inferred","unknown"), 1):
                        model["views"][0]["steps"][pos].update(status=status,refs=[])
                data = json.dumps(model, ensure_ascii=False).replace("<", r"\u003c")
                html = MODEL.sub(lambda m: m[1]+data+m[3], html)
            (root / "map.html").write_text(html, encoding="utf-8")
            harness = root / "test.html"
            harness.write_text('<!doctype html><meta charset="utf-8"><output>WAIT</output>'
                               f'<iframe style="width:{width}px;height:800px"></iframe><script>'
                               + "const MODE="+json.dumps(mode)+";\n"+PROBE
                               + "frame.src='map.html';</script>", encoding="utf-8")
            flags = ["--force-prefers-reduced-motion"] if mode == "reduced" else []
            result = subprocess.run([BROWSER, *flags, "--headless", "--no-sandbox", "--disable-gpu",
                                     "--disable-dev-shm-usage", "--no-first-run", "--disable-background-networking",
                                     "--host-resolver-rules=MAP * ~NOTFOUND", "--allow-file-access-from-files",
                                     "--user-data-dir="+str(root/"profile"), "--virtual-time-budget=4000",
                                     "--dump-dom", harness.as_uri()], capture_output=True, text=True, timeout=45)
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            receipt = re.search(r"<output>(.*?)</output>",result.stdout, re.S)
            self.assertIsNotNone(receipt)
            self.assertEqual(receipt[1], "PASS")

    def test_shipped_example(self):
        for width in (360,1280):
            with self.subTest(width=width):
                self.probe(width)

    def test_replay_comparison_and_mobile_flow(self):
        for width in (360, 1280):
            with self.subTest(width=width):
                self.probe(width, "player")

    def test_motion_preferences_and_optional_presentation(self):
        self.probe(1280, "reduced")
        self.probe(360, "no-effects")

    def test_legacy_model(self):
        self.probe(800,"legacy")

    def test_component_inventory_and_edge_routes(self):
        self.probe(360,"coverage")

    def test_cross_repository_evidence(self):
        for mode in ("one-sided","two-projects"):
            with self.subTest(mode=mode):
                self.probe(800,mode)

    def test_trace_uncertainty_and_local_sources(self):
        self.probe(800,"trace")

    def test_broken_graph_is_reported(self):
        self.probe(800,"invalid")
