"""Phone-size pictures of the real pack (393 x 852, scale 3) for the picture-edge trial (#1292). Read only on the pack.

python shoot.py --packs /data/gisnav/packs --out DIR --variant before [--js FILE] [--views owner,bimini] [--zooms 8,11]
--js: a file with a JS function body run on the page after the pack is drawn (a trial variant).
"""
import argparse
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from gisnav import serve  # noqa: E402

VIEWS = {  # name: pack, (lat, lon) up to zoom 10, (lat, lon) from zoom 11: the place in the middle of the phone
    "owner": ("bahamas", (25.02, -77.60), (25.05, -77.56)), "andros": ("bahamas", (24.43, -77.68), (24.43, -77.69)),
    "toto": ("bahamas", (23.62, -77.05), (23.36, -76.98)), "exuma": ("bahamas", (24.42, -76.72), (24.40, -76.62)),
    "bimini": ("bahamas", (25.68, -79.30), (25.70, -79.32)), "patch": ("bahamas", (25.093, -77.60), (25.093, -77.60)),
    "berry": ("bahamas", (25.65, -77.75), (25.65, -77.68)),
    "cay-sal": ("bahamas", (23.90, -80.42), (23.90, -80.45)), "south-bank": ("bahamas", (22.72, -78.05), (22.72, -78.03)),
    "sf-keys": ("south-florida", (24.60, -81.60), (24.52, -81.60)),
    "sf-biscayne": ("south-florida", (25.45, -80.17), (25.40, -80.10)),
    "sf-tortugas": ("south-florida", (24.65, -82.87), (24.60, -82.90)),
}


def start(packs, viewer=None):
    import uvicorn
    app = serve.create_app(packs_dir=Path(packs), viewer_dir=viewer)
    sock = serve._bind("127.0.0.1", 0)
    srv = uvicorn.Server(uvicorn.Config(app, log_level="error", proxy_headers=False))
    threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    return f"http://127.0.0.1:{sock.getsockname()[1]}"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--packs", default="/data/gisnav/packs")
    a.add_argument("--viewer")
    a.add_argument("--out", required=True)
    a.add_argument("--variant", required=True)
    a.add_argument("--js")
    a.add_argument("--views", default="owner,andros,toto,exuma,bimini")
    a.add_argument("--zooms", default="8,9,10,11,12,13,14")
    a.add_argument("--inferred", default="true")
    a.add_argument("--imagery", default="true")
    a = a.parse_args()
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    url = start(a.packs, Path(a.viewer) if a.viewer else None)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        done = None
        for v in a.views.split(","):
            pack, wide, close = VIEWS[v]
            if done != pack:
                ctx = b.new_context(viewport={"width": 393, "height": 852}, device_scale_factor=3)
                ctx.add_init_script(f"localStorage.setItem('gisnav:imagery:{pack}','{a.imagery}');"
                                    f"localStorage.setItem('gisnav:inferred:{pack}','{a.inferred}');")
                page = ctx.new_page()
                page.on("console", lambda m: print("console:", m.text[:300]) if m.type in ("error", "warning") else None)
                page.on("pageerror", lambda e: print("pageerror:", e))
                page.goto(f"{url}/?sw=0&pack={pack}")
                page.wait_for_function("document.body.dataset.ready === '1'", timeout=90000)
                if page.evaluate("window.gisnav.state.packId") != pack:
                    page.select_option("#pack", f"server:{pack}")
                    page.wait_for_function(f"window.gisnav.state.packId==='{pack}' && window.gisnav.map.getSource('marine')", timeout=90000)
                if a.js:
                    page.evaluate("async () => {const map = window.gisnav.map;\n" + Path(a.js).read_text() + "\n}")
                done = pack
            for z in a.zooms.split(","):
                lat, lon = wide if float(z) <= 10 else close
                page.evaluate(f"window.gisnav.map.jumpTo({{center:[{lon},{lat}],zoom:{z}}})")
                page.wait_for_timeout(300)
                page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=90000)
                page.wait_for_timeout(300)
                page.screenshot(path=str(out / f"{v}-z{int(float(z)):02d}-{a.variant}.png"))
        b.close()


if __name__ == "__main__":
    main()
