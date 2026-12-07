"""Headless screenshots of the web viewer for the Phase 0 report (docs/screenshots/).

Usage: python scripts/screenshots.py [--only NAME]
Serves packs/ over HTTP on 127.0.0.1 (desktop check only; the phone path is HTTPS) and drives Chromium.
"""
from __future__ import annotations

import argparse
import socket
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from gisnav.serve import create_app

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"

# name: (pack, zoom, lat, lon, palette, level)
VIEWS = {
    "sf-z7-region": ("south-florida", 7.3, 25.35, -81.55, "day", "standard"),
    "sf-z10-upper-keys": ("south-florida", 10, 25.05, -80.55, "day", "standard"),
    "sf-z13-key-largo": ("south-florida", 13, 25.10, -80.43, "day", "standard"),
    "chart-key-west-harbor": ("south-florida", 14, 24.555, -81.805, "day", "full"),
    "chart-key-west-harbor-night": ("south-florida", 14, 24.555, -81.805, "night", "full"),
    "chart-biscayne-bay": ("south-florida", 12, 25.58, -80.24, "day", "standard"),
    "gy-z8-region": ("greater-yellowstone", 8, 43.95, -110.25, "day", "standard"),
    "gy-z11-tetons": ("greater-yellowstone", 11, 43.74, -110.80, "day", "standard"),
    "gy-z14-jenny-lake": ("greater-yellowstone", 14, 43.755, -110.73, "day", "full"),
    # C2 (USGS topo style) before/after set; "+img" = the Imagery group switched on.
    "sf-z13-key-largo+img": ("south-florida", 13, 25.10, -80.43, "day", "full"),
    "gy-z11-tetons-night": ("greater-yellowstone", 11, 43.74, -110.80, "night", "standard"),
    "sf-z12-cutler-bay": ("south-florida", 12.5, 25.58, -80.34, "day", "standard"),
    # Phase 1 D3: Black Point Channel daybeacons at z11 (aid symbols made smaller up to z11).
    "sf-z11-black-point": ("south-florida", 11, 25.53, -80.31, "day", "standard"),
    # Feet labels (NOAA truncation fix, 2026-12-01): Black Point entrance soundings, 2.7 / 3.6 / 3.9 m
    "sf-z15-black-point-soundings": ("south-florida", 15, 25.532, -80.318, "day", "full"),
    "sf-z15-stiltsville-soundings": ("south-florida", 15, 25.639, -80.201, "day", "full"),
    # Water imagery (decision 0017): GY lakes at z18, SF shallow water at z17; "+imgp" = the Imagery preset.
    "gy-z16-jenny-lake+imgp": ("greater-yellowstone", 16, 43.7555, -110.7270, "day", "full"),
    "gy-z18-jenny-lake+imgp": ("greater-yellowstone", 18, 43.7557, -110.7225, "day", "full"),
    "gy-z12-yellowstone-lake+imgp": ("greater-yellowstone", 12, 44.43, -110.38, "day", "full"),
    "gy-z15-yellowstone-lake+imgp": ("greater-yellowstone", 15, 44.5498, -110.4029, "day", "full"),
    "sf-z14-biscayne+imgp": ("south-florida", 14, 25.53, -80.31, "day", "full"),
    "sf-z17-biscayne+imgp": ("south-florida", 17, 25.5585, -80.2265, "day", "full"),
    # Gap-fill layers (decision 0019): Looe Key reef from the NOAA 2019 Keys mosaic; western Florida Bay where
    # NAIP 2025 meets the Sentinel-2 composite.
    "sf-z16-looe-key+imgp": ("south-florida", 16, 24.545, -81.405, "day", "full"),
    "sf-z11-florida-bay+imgp": ("south-florida", 11, 25.05, -80.9, "day", "full"),
    # "+boat" = the Boating preset: lake depth fills draw below lake imagery (owner 2026-11-30)
    "gy-z16-jenny-lake+boat": ("greater-yellowstone", 16, 43.7555, -110.7270, "day", "full"),
    "gy-z12-yellowstone-lake+boat": ("greater-yellowstone", 12, 44.43, -110.38, "day", "full"),
    # Bahamas (Phase 2): OSM coast + land, ENC on Cay Sal / Bimini only (0026), imagery (0020-0024)
    "bs-z7-region": ("bahamas", 7, 24.4, -77.3, "day", "standard"),
    "bs-z12-bimini+boat": ("bahamas", 12, 25.72, -79.27, "day", "full"),
    "bs-z11-cay-sal+boat": ("bahamas", 11, 23.95, -80.35, "day", "full"),
    "bs-z14-hope-town+imgp": ("bahamas", 14, 26.54, -76.96, "day", "full"),
    # Satellite-derived depths (decision 0032): bands, contours and spot depths; "+boat" adds the imagery on top
    "bs-z10-exuma-bank-sdb": ("bahamas", 10, 24.35, -76.85, "day", "full"),
    "bs-z12-exumas-north-sdb": ("bahamas", 12, 24.62, -76.78, "day", "full"),
    "bs-z12-exumas-north-sdb+boat": ("bahamas", 12, 24.62, -76.78, "day", "full"),
    "bs-z14-highborne-sdb+boat": ("bahamas", 14, 24.712, -76.825, "day", "full"),
    "bs-z13-nassau-sdb": ("bahamas", 13, 25.085, -77.33, "day", "full"),
    # 10 m satellite depths (depth-sdb-hd, a contour every foot to 12 ft from z14), owner request of 2026-12-01
    "bs-z15-fresh-creek-sdb+boat": ("bahamas", 15, 24.728, -77.783, "day", "full"),
    "bs-z15-great-harbour-cay-sdb+boat": ("bahamas", 15, 25.748, -77.845, "day", "full"),
    "bs-z15-marsh-harbour-sdb+boat": ("bahamas", 15, 26.552, -77.055, "day", "full"),
    "bs-z15-west-end-sdb+boat": ("bahamas", 15, 26.697, -78.985, "day", "full"),
    # OrbView-3 1 m imagery (decision 0033) beside the Sentinel-2 picture: needs the optional layers in the pack
    "bs-z16-middle-bight-orbview+imgp": ("bahamas", 16, 24.387, -77.805, "day", "full"),
    # Composite imagery (decision 0036), z15: piloted places and two that were not (Exumas, Berry Islands)
    "bs-z15-bimini-composite+imgp": ("bahamas", 15, 25.73, -79.28, "day", "full"),
    "bs-z15-marsh-harbour-composite+imgp": ("bahamas", 15, 26.55, -77.08, "day", "full"),
    "bs-z15-fresh-creek-composite+imgp": ("bahamas", 15, 24.707, -77.893, "day", "full"),
    "bs-z15-staniel-cay-composite+imgp": ("bahamas", 15, 24.172, -76.44, "day", "full"),
    "bs-z15-great-harbour-cay-composite+imgp": ("bahamas", 15, 25.748, -77.845, "day", "full"),
    # Hard bottom (decision 0035) over the composite (Imagery preset) and over the depth bands (Boating preset)
    "bs-z13-fresh-creek-bottom+imgp": ("bahamas", 13, 24.735, -77.79, "day", "full"),
    "bs-z13-fresh-creek-bottom+boat": ("bahamas", 13, 24.735, -77.79, "day", "full"),
    "bs-z15-bimini-reef-bottom+imgp": ("bahamas", 15, 25.785, -79.26, "day", "full"),     # charted rocks (ENC)
    "bs-z15-staniel-cay-bottom+imgp": ("bahamas", 15, 24.172, -76.44, "day", "full"),
    "bs-z13-cay-sal-bottom+boat": ("bahamas", 13, 23.95, -80.35, "day", "full"),
    # Phase 3 (decision 0028): canyon-country and sierra-tahoe
    "cc-z8-region": ("canyon-country", 8, 37.45, -111.30, "day", "standard"),
    "cc-z12-zion": ("canyon-country", 12, 37.27, -112.95, "day", "standard"),
    "cc-z13-arches": ("canyon-country", 13, 38.73, -109.57, "day", "standard"),
    "cc-z12-grand-canyon": ("canyon-country", 12, 36.10, -112.10, "day", "standard"),
    "cc-z12-lake-powell+boat": ("canyon-country", 12, 37.50, -110.72, "day", "full"),
    "cc-z15-bullfrog+imgp": ("canyon-country", 15, 37.515, -110.73, "day", "full"),
    "st-z8-region": ("sierra-tahoe", 8, 37.80, -119.15, "day", "standard"),
    "st-z13-yosemite-valley": ("sierra-tahoe", 13, 37.735, -119.57, "day", "standard"),
    "st-z13-mt-whitney": ("sierra-tahoe", 13, 36.578, -118.29, "day", "standard"),
    "st-z11-lake-tahoe+boat": ("sierra-tahoe", 11, 39.09, -120.03, "day", "full"),
    "st-z15-emerald-bay+imgp": ("sierra-tahoe", 15, 38.952, -120.10, "day", "full"),
    # Phase 4 (decision 0030): vegetation and wetland symbols; one forested, one marsh, one dry view per pack.
    # Quad comparisons for veg-gy-z13-oxbow and veg-cc-z13-windows: docs/screenshots/quad-*.png
    "veg-gy-z13-oxbow": ("greater-yellowstone", 13, 43.855, -110.57, "day", "standard"),
    "veg-gy-z13-oxbow-night": ("greater-yellowstone", 13, 43.855, -110.57, "night", "standard"),
    "veg-gy-z15-oxbow": ("greater-yellowstone", 15, 43.857, -110.555, "day", "standard"),
    "veg-gy-z11-jackson-hole": ("greater-yellowstone", 11, 43.80, -110.65, "day", "standard"),
    "veg-gy-z13-teton-pass": ("greater-yellowstone", 13, 43.50, -110.95, "day", "standard"),
    "veg-gy-z12-green-river-basin": ("greater-yellowstone", 12, 42.85, -109.75, "day", "standard"),
    "veg-cc-z13-windows": ("canyon-country", 13, 38.69, -109.56, "day", "standard"),
    "veg-cc-z13-kaibab": ("canyon-country", 13, 36.40, -112.10, "day", "standard"),
    "veg-cc-z13-fish-lake": ("canyon-country", 13, 38.55, -111.72, "day", "standard"),
    "veg-st-z13-yosemite-valley": ("sierra-tahoe", 13, 37.735, -119.57, "day", "standard"),
    "veg-st-z14-upper-truckee-marsh": ("sierra-tahoe", 14, 38.935, -119.995, "day", "standard"),
    "veg-st-z12-owens-valley": ("sierra-tahoe", 12, 37.20, -118.35, "day", "standard"),
    "veg-st-z13-yosemite-valley-night": ("sierra-tahoe", 13, 37.735, -119.57, "night", "standard"),
    "veg-sf-z14-flamingo-mangrove": ("south-florida", 14, 25.19, -80.84, "day", "standard"),
    "veg-sf-z13-shark-valley": ("south-florida", 13, 25.75, -80.77, "day", "standard"),
    "veg-sf-z13-long-pine-key": ("south-florida", 13, 25.40, -80.66, "day", "standard"),
}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="one view name, or a comma list")
    ap.add_argument("--suffix", default="", help="appended to file names, e.g. -before")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    OUT.mkdir(parents=True, exist_ok=True)
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.1)
    errors = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for name, (pack, z, lat, lon, palette, level) in VIEWS.items():
            if only and name not in only:
                continue
            page = browser.new_page(viewport={"width": 1280, "height": 860})
            if name.endswith("+img"):     # switch the Imagery group on before the app reads its prefs
                page.add_init_script(f"localStorage.setItem('gisnav:groups:{pack}', JSON.stringify({{Imagery: true}}))")
            msgs = []
            page.on("console", lambda m, msgs=msgs: (m.type == "error" or "layers[" in m.text) and msgs.append(m.text))
            page.on("pageerror", lambda e, msgs=msgs: msgs.append(str(e)))
            url = f"http://127.0.0.1:{port}/?pack={pack}&palette={palette}&level={level}&sw=0#map={z}/{lat}/{lon}"
            page.goto(url)
            page.wait_for_selector("body[data-ready='1']", timeout=120_000)
            if name.endswith(("+imgp", "+boat")):    # one view since 2b40542: the Imagery switch is the preset
                want = name.endswith("+imgp")
                if page.locator("#imagery-row").is_visible() and page.locator("#imagery").is_checked() != want:
                    page.click("#imagery")
                page.wait_for_timeout(500)
            page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()",
                                   timeout=120_000)
            time.sleep(1.5)
            page.screenshot(path=str(OUT / f"{name.replace('+', '-')}{a.suffix}.png"))
            errors[name] = msgs
            print(f"{name}: saved, console errors: {len(msgs)}", *msgs[:3], sep="\n  ")
            page.close()
        browser.close()
    server.should_exit = True
    return 1 if any(errors.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
