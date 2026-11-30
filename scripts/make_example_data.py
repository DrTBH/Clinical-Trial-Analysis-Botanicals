"""
Generate data/example_trials.csv: SYNTHETIC trial records for demonstrating
the notebook. None of these rows are real trials; IDs start with "EXAMPLE-".

The rows are deliberately messy in the ways real exports are (misspelled and
differently capitalized ingredients, several country formats, blank cells,
non-numeric years) so the cleaning steps have something to do.

    python scripts/make_example_data.py
"""

import csv
import random
from pathlib import Path

random.seed(42)

INGREDIENTS = {  # name: relative frequency
    "Turmeric": 9, "tumeric": 1, "Green tea": 7, "green tea": 1, "Ginseng": 6,
    "Ashwagandha": 6, "Ginger": 5, "Garlic": 4, "Cranberry": 4, "Saffron": 4,
    "Berberine": 4, "Milk thistle": 3, "Elderberry": 3, "Echinacea": 3,
    "Cinnamon": 3, "Peppermint": 2, "Fenugreek": 2, "Botanical Blend": 4,
    "Defined Botanical Blend": 2, "Unnamed Botanical": 2,
}
CONDITIONS = {
    "Cardiometabolic": ["Turmeric", "Berberine", "Cinnamon", "Garlic", "Green tea", "Fenugreek"],
    "Cognition & mood": ["Ginseng", "Saffron", "Ashwagandha", "Green tea"],
    "Sleep & stress": ["Ashwagandha", "Saffron", "Botanical Blend"],
    "Gut health": ["Ginger", "Peppermint", "Turmeric", "Botanical Blend"],
    "Immune support": ["Elderberry", "Echinacea", "Garlic", "Defined Botanical Blend"],
    "Joint & muscle": ["Turmeric", "Ginger", "Botanical Blend"],
    "Liver health": ["Milk thistle", "Berberine", "Turmeric"],
    "Urinary health": ["Cranberry"],
}
COUNTRIES = ["United States", "United States", "USA", "China", "Iran, Islamic Republic of",
             "India", "Korea, Republic of", "Italy", "Brazil", "Canada; United States",
             "United Kingdom", "Germany / Austria", "Australia", "Japan", "Türkiye",
             "Spain", "Mexico", "Not Provided", ""]
SPONSORS = ["Academic", "Academic", "Industry", "Collaboration", ""]
PHRASES = {
    "Cardiometabolic": ["blood glucose", "insulin sensitivity", "LDL cholesterol", "blood pressure"],
    "Cognition & mood": ["working memory", "cognitive performance", "depressive symptoms"],
    "Sleep & stress": ["sleep quality", "perceived stress", "cortisol levels"],
    "Gut health": ["abdominal pain", "bowel habits", "gut microbiome"],
    "Immune support": ["upper respiratory infection", "symptom duration", "immune response"],
    "Joint & muscle": ["knee pain", "muscle soreness", "physical function"],
    "Liver health": ["liver enzymes", "liver fat", "fatty liver"],
    "Urinary health": ["urinary tract infection", "recurrence rate"],
}
# Trial starts per year; the last year is partial, as in a real export.
YEARS = {2016: 18, 2017: 20, 2018: 24, 2019: 28, 2020: 22, 2021: 30, 2022: 34,
         2023: 38, 2024: 40, 2025: 18}


def pick_ingredients(condition):
    if random.random() < 0.75:
        first = random.choice(CONDITIONS[condition])
    else:
        names, weights = zip(*INGREDIENTS.items())
        first = random.choices(names, weights)[0]
    picks = [first]
    if random.random() < 0.2:
        picks.append(random.choice(list(INGREDIENTS)))
    if first == "Turmeric" and random.random() < 0.15:
        picks[0] = "tumeric"
    return ", ".join(dict.fromkeys(picks))


rows = []
n = 0
for year, count in YEARS.items():
    for _ in range(count):
        n += 1
        condition = random.choice(list(CONDITIONS))
        a, b = random.sample(PHRASES[condition], 2) if len(PHRASES[condition]) > 1 else PHRASES[condition] * 2
        ingredients = pick_ingredients(condition)
        main = ingredients.split(",")[0].strip().lower()
        rows.append({
            "NCT Number": f"EXAMPLE-{n:04d}",
            "Start Year": year if random.random() > 0.02 else "unknown",
            "Condition Category": condition if random.random() > 0.03 else "",
            "Botanical Category": ingredients,
            "Study Title": f"Effect of {main} supplementation on {a} in adults",
            "Brief Summary": (f"This randomized, placebo-controlled study evaluates whether {main} "
                              f"improves {a} and {b} over 12 weeks."),
            "Country": random.choice(COUNTRIES),
            "Sponsor Type": random.choice(SPONSORS),
        })

out = Path(__file__).resolve().parent.parent / "data" / "example_trials.csv"
with out.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
print(f"Wrote {len(rows)} synthetic trials to {out}")
