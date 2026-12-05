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
    if (MODE === 'invalid') {
      check(q('#viewer').hidden && q('#problem').textContent.length > 0, 'invalid model was accepted');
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
            if mode != "sample":
                model = json.loads(MODEL.search(html)[2])
                step = model["views"][0]["steps"][0]
                if mode == "invalid":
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
            result = subprocess.run([BROWSER, "--headless", "--no-sandbox", "--disable-gpu",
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

    def test_trace_uncertainty_and_local_sources(self):
        self.probe(800,"trace")

    def test_broken_graph_is_reported(self):
        self.probe(800,"invalid")
