import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# A fake puppeteer whose pages behave like a real one in the way that matters:
# a page has a single main thread, so an evaluate that is still running (a very
# heavy layout) delays every later evaluate on that same page. A page opened
# with browser.newPage() starts idle.
PUPPETEER_STUB = """
class Page {
  constructor() { this.busyUntil = 0; this.closed = false; }
  async setViewport() {}
  async setContent() {}
  async addScriptTag() {}
  async $() { return { screenshot: async () => {} }; }
  async close() { this.closed = true; }
  evaluate(fn, ...args) {
    if (args.length === 0) return Promise.resolve(undefined); // mermaid.initialize
    const code = args[0];
    const start = Math.max(Date.now(), this.busyUntil);
    this.busyUntil = start + (code.includes('HEAVY') ? 3000 : 5);
    return new Promise((res) => setTimeout(() => res({ ok: true, stage: 'ok' }), this.busyUntil - Date.now()));
  }
}
export default {
  launch: async () => ({ newPage: async () => new Page(), close: async () => {} }),
};
"""

DRIVER = """
// shorten the 20 s render timer so the test is fast
const realSetTimeout = globalThis.setTimeout;
globalThis.setTimeout = (fn, ms, ...rest) => realSetTimeout(fn, ms === 20000 ? 200 : ms, ...rest);
const { createRenderer } = await import('./src/render.mjs');
const r = await createRenderer(['12']);
const out = [];
for (const code of ['flowchart TD\\n  HEAVY --> A', 'flowchart TD\\n  A --> B', 'flowchart TD\\n  C --> D']) {
  out.push((await r.check(code))['12']);
}
process.stdout.write(JSON.stringify(out));
process.exit(0);
"""


def test_diagram_after_a_timed_out_render_is_judged_on_its_own(tmp_path):
    shutil.copytree(ROOT / "src", tmp_path / "src")
    pup = tmp_path / "node_modules" / "puppeteer"
    pup.mkdir(parents=True)
    (pup / "package.json").write_text(
        json.dumps({"name": "puppeteer", "type": "module", "exports": "./index.mjs"})
    )
    (pup / "index.mjs").write_text(PUPPETEER_STUB)
    mer = tmp_path / "node_modules" / "mermaid12"
    (mer / "dist").mkdir(parents=True)
    (mer / "package.json").write_text(json.dumps({"name": "mermaid12", "version": "12.2.0"}))
    (mer / "dist" / "mermaid.min.js").write_text("")
    (tmp_path / "driver.mjs").write_text(DRIVER)

    proc = subprocess.run(
        ["node", "driver.mjs"], cwd=tmp_path, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    first, second, third = json.loads(proc.stdout)

    # the pathological diagram itself is reported as a timeout
    assert first.get("stage") == "timeout"
    # the reporter expects the simple, valid diagrams that follow to be judged
    # on their own (a fresh page), not to "fail at timeout" as well
    assert second.get("stage") == "ok", f"simple diagram after a timeout: {second}"
    assert third.get("stage") == "ok", f"simple diagram after a timeout: {third}"
