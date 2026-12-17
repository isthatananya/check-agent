"""Capture the site's real replay data as a ten-second headless clip."""
import functools
import http.server
import json
import subprocess
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
FRAMES = ROOT / "work" / "replay_frames"
OUTPUT = ROOT / "media" / "site_replay.mp4"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
FPS, SECONDS = 12, 10


def main():
    if not CHROME.exists():
        raise SystemExit("headless Chrome is unavailable")
    steps = json.loads((SITE / "data" / "replay.json").read_text(encoding="utf-8"))["steps"]
    FRAMES.mkdir(parents=True, exist_ok=True)
    OUTPUT.parent.mkdir(exist_ok=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=str(CHROME), args=["--disable-gpu"])
            page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
            page.goto(f"http://127.0.0.1:{server.server_port}/", wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.locator(".laptop-sect").scroll_into_view_if_needed()
            page.evaluate("window.scrollBy(0, -20)")
            for frame in range(FPS * SECONDS):
                index = min(len(steps) - 1, frame * len(steps) // (FPS * SECONDS))
                page.evaluate("""({steps, index}) => {
                  const s = steps[index], n = document.querySelector('.notch .num');
                  n.innerHTML = `<span>${String(index).padStart(2,'0').slice(0,-1)}</span>${String(index).slice(-1)}`;
                  n.setAttribute('aria-label', `step ${index}`);
                  const doomed = steps.slice(0,index+1).some(x => x.light === 'red');
                  document.querySelector('.notch .st').lastChild.textContent = doomed ? 'past the point of no return' : s.light === 'amber' ? 'below the odds' : 'on track';
                  document.querySelector('#notch-won').textContent = `${s.k} / ${s.n} won`;
                  const t = document.querySelector('.term'); t.textContent = '> issue: environment variable GITHUB_TOKEN is ignored\\n\\n';
                  for (let j = Math.max(1,index-6); j <= index; j++) {
                    const row = document.createElement('span'); row.textContent = `● ${j}. ${steps[j].label}\\n`;
                    if (steps[j].light === 'red') row.style.color = '#FF4A5C';
                    t.appendChild(row);
                  }
                  document.querySelectorAll('#bars span').forEach((b,j) => { b.style.opacity = j + 1 <= index ? '1' : '.15'; });
                }""", {"steps": steps, "index": index})
                page.wait_for_timeout(40)
                page.screenshot(path=str(FRAMES / f"{frame:04d}.png"))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i",
                    str(FRAMES / "%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-t", str(SECONDS), str(OUTPUT)], check=True)
    if OUTPUT.stat().st_size < 10000:
        raise RuntimeError("video is unexpectedly small")
    print(OUTPUT.relative_to(ROOT), OUTPUT.stat().st_size)


if __name__ == "__main__":
    main()
