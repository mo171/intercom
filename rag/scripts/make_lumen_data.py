"""
Rebuild the lamp shop's catalogue, delivery sheet and scanned leaflet (data/lumen). The files are
in the repo: run this only to change them.

    uv run python scripts/make_lumen_data.py

Same seed, same shop. The evaluation's SQL questions are answered from this catalogue, and a test
recomputes every answer, so after a change it says which questions are out of date.
"""

import csv
import random
from pathlib import Path

from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont

LUMEN = Path(__file__).resolve().parents[1] / "data" / "lumen"

MODELS = ["Aurora", "Nova", "Pebble", "Halo", "Juno", "Mira", "Tara", "Indigo", "Saffron", "Lotus",
          "Banyan", "Monsoon", "Kite", "Ember", "Cinder", "Willow", "Orbit", "Comet", "Dune",
          "Coral", "Fern", "Marble", "Onyx", "Quill", "Smart Arc"]
TYPES = {  # type: (lowest, highest price, watts)
    "desk lamp": (799, 4499, (5, 7, 9)), "floor lamp": (1499, 9999, (9, 12, 15)),
    "pendant": (1199, 8499, (9, 12)), "wall light": (699, 3999, (5, 7, 9)),
    "night light": (299, 1299, (1, 2)), "outdoor lamp": (999, 6999, (7, 9, 12)),
}
COLOURS = ["black", "white", "brass", "sage", "terracotta", "navy"]
DELIVERY = [  # city, standard days, express, express price, cash on delivery
    ("Mumbai", "2", "Yes", 199, "Yes"), ("Delhi", "3", "Yes", 249, "Yes"),
    ("Bengaluru", "3", "Yes", 249, "Yes"), ("Pune", "2", "Yes", 199, "Yes"),
    ("Hyderabad", "4", "No", None, "Yes"), ("Chennai", "4", "No", None, "Yes"),
    ("Kolkata", "5", "No", None, "Yes"), ("Jaipur", "5", "No", None, "Yes"),
    ("Guwahati", "7", "No", None, "No"), ("Srinagar", "9", "No", None, "No"),
]


def catalogue() -> None:
    rng, prices, rows = random.Random(2027), set(), []
    for kind, (low, high, watts) in TYPES.items():
        for model in MODELS:
            while (price := rng.randrange(low // 10, high // 10 + 1) * 10 - 1) in prices:
                pass  # every price once: "the cheapest" has one answer
            prices.add(price)
            cordless = kind in ("desk lamp", "night light", "outdoor lamp") and rng.random() < 0.35
            stock = [0 if rng.random() < 0.15 else rng.randrange(1, 40) for _ in range(3)]
            rows.append([f"{model} {kind}", kind, rng.choice(COLOURS), price, rng.choice(watts),
                         "yes" if cordless else "no", *stock])
    rng.shuffle(rows)
    with (LUMEN / "catalogue.csv").open("w", newline="", encoding="utf-8") as file:
        out = csv.writer(file, lineterminator="\n")
        out.writerow(["sku", "name", "type", "colour", "price_inr", "watts", "cordless",
                      "stock_mumbai", "stock_delhi", "stock_bengaluru"])
        out.writerows([f"LL-{number}", *row] for number, row in enumerate(rows, start=2001))


def delivery() -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Delivery"
    sheet.append(["City", "Standard delivery (working days)", "Express next day",
                  "Express price (INR)", "Cash on delivery"])
    for row in DELIVERY:
        sheet.append(row)
    book.save(LUMEN / "delivery_by_city.xlsx")


def leaflet() -> None:
    """A page as a phone photo of it looks: no text layer, slightly turned, a little noisy."""
    page = Image.new("L", (1100, 1400), 246)
    draw = ImageDraw.Draw(page)
    big, normal = ImageFont.load_default(46), ImageFont.load_default(30)
    draw.text((80, 80), "Halo pendant: installation", font=big, fill=25)
    lines = ["Before you start", "- Switch off the power at the main fuse box.",
             "- You need a 6 mm drill bit and a Phillips screwdriver.", "",
             "Mounting", "1. Hold the plate against the ceiling and mark both holes.",
             "2. Drill 35 mm deep and push in the two wall plugs.",
             "3. Connect brown to L, blue to N, green and yellow to earth.",
             "4. Hang the lamp at least 75 cm above a dining table.", "",
             "Limits", "Maximum bulb: 12 W LED.", "Maximum weight on the hook: 4 kg.",
             "Not for bathrooms (IP20).", "", "Spare parts: quote part number HP-0731."]
    for number, line in enumerate(lines):
        draw.text((80, 190 + number * 62), line, font=normal, fill=40)
    page = page.rotate(1.2, fillcolor=238, resample=Image.Resampling.BICUBIC)
    rng, pixels = random.Random(7), page.load()
    for _ in range(9000):
        pixels[rng.randrange(1100), rng.randrange(1400)] = rng.randrange(120, 235)
    page.save(LUMEN / "halo_installation_scan.png", optimize=True)


if __name__ == "__main__":
    catalogue()
    delivery()
    leaflet()
    print(*sorted(p.name for p in LUMEN.iterdir()), sep="\n")
