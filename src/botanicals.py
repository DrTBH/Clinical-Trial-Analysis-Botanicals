"""
Botanical ingredients in clinical trials: reusable analysis functions.

Works on any set of ClinicalTrials.gov records you choose and label. The
notebook in ../notebooks calls these functions in order:
    load -> clean -> filter to recent years -> text-mine titles/summaries
    -> split botanical ingredients -> summary tables -> charts
    -> country counts and map -> export to Excel

Everything that depends on the spreadsheet's column names lives in
COLUMNS below, so the analysis can be pointed at a new export by
editing one dictionary.
"""

from __future__ import annotations

import re
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

COLUMNS = {
    "id": "NCT Number",
    "year": "Start Year",
    "condition": "Condition Category",
    "botanical": "Botanical Category",
    "title": "Study Title",
    "summary": "Brief Summary",
    "country": "Country",                              # optional: map is skipped if absent
    "sponsor": "Sponsor Type",                         # optional: sponsor chart is skipped if absent
}

REQUIRED = ["id", "year", "condition", "botanical"]

# Generic words that appear in almost every trial record and would
# otherwise dominate the phrase counts.
TRIAL_STOPWORDS = {
    "study", "studies", "trial", "trials", "clinical",
    "patient", "patients", "participant", "participants",
    "treatment", "treatments", "therapy", "therapies",
    "evaluate", "evaluating", "evaluation",
    "assess", "assessing", "assessment",
    "determine", "determining",
    "effect", "effects",
    "safety", "efficacy", "tolerability",
    "randomized", "randomised", "placebo",
    "phase", "group", "groups", "arm", "arms",
    "open", "label", "controlled",
    "dose", "doses", "administered",
    "primary", "secondary", "outcome", "outcomes",
    "subjects", "subject",
}
STOPWORDS = set(ENGLISH_STOP_WORDS) | TRIAL_STOPWORDS

# Spelling and capitalization fixes for ingredient names (matched
# case-insensitively). Add your own; broad labels stay separate categories.
INGREDIENT_FIXES = {
    "tumeric": "Turmeric",
    "turmeric": "Turmeric",
    "green tea": "Green tea",
    "defined botanical blend": "Defined Botanical Blend",
    "botanical blend": "Botanical Blend",
    "unnamed botanical": "Unnamed Botanical",
}
BROAD_LABELS = ["Botanical Blend", "Defined Botanical Blend", "Unnamed Botanical"]

# Country names that contain a comma must be rewritten before splitting
# on commas. Each pattern matches the whole name only, so "Korea" inside
# "South Korea" is never rewritten twice.
COUNTRY_PRE_SPLIT = {
    r"Korea, Republic of": "South Korea",
    r"Korea, Democratic People's Republic of": "North Korea",
    r"Iran, Islamic Republic of": "Iran",
    r"Moldova, Republic of": "Moldova",
    r"Tanzania, United Republic of": "Tanzania",
    r"Bolivia, Plurinational State of": "Bolivia",
    r"Venezuela, Bolivarian Republic of": "Venezuela",
    r"Palestine, State of": "Palestine",
    r"Congo, The Democratic Republic of the": "Democratic Republic of the Congo",
    r"Taiwan, Province of China": "Taiwan",
}

# After splitting, each piece is one country name; fix it by exact match.
COUNTRY_ALIASES = {
    "United States of America": "United States",
    "USA": "United States",
    "U.S.A.": "United States",
    "US": "United States",
    "U.S.": "United States",
    "UK": "United Kingdom",
    "U.K.": "United Kingdom",
    "Great Britain": "United Kingdom",
    "Republic of Korea": "South Korea",
    "Korea": "South Korea",
    "Iran (Islamic Republic of)": "Iran",
    "Russian Federation": "Russia",
    "Türkiye": "Turkey",
    "Viet Nam": "Vietnam",
    "Czech Republic": "Czechia",
    "Syrian Arab Republic": "Syria",
    "Lao People's Democratic Republic": "Laos",
}
NOT_A_COUNTRY = {"", "nan", "None", "Unlabeled Country", "Not Provided",
                 "Not provided", "Unknown", "N/A"}

# ISO codes for names pycountry does not resolve on its own.
ISO3_FIXES = {
    "United States": "USA", "United Kingdom": "GBR", "South Korea": "KOR",
    "North Korea": "PRK", "Russia": "RUS", "Iran": "IRN", "Turkey": "TUR",
    "Vietnam": "VNM", "Taiwan": "TWN", "Czechia": "CZE", "Bolivia": "BOL",
    "Venezuela": "VEN", "Tanzania": "TZA", "Moldova": "MDA", "Syria": "SYR",
    "Laos": "LAO", "Brunei": "BRN", "Palestine": "PSE",
    "Democratic Republic of the Congo": "COD",
}

NATURAL_EARTH_URL = (
    "https://naturalearth.s3.amazonaws.com/110m_cultural/ne_110m_admin_0_countries.zip"
)


# Appended to every chart title, e.g. " (synthetic example data)".
TITLE_NOTE = ""


def col(key: str) -> str:
    """Spreadsheet column name for a logical field, e.g. col('year')."""
    return COLUMNS[key]


def has_col(df: pd.DataFrame, key: str) -> bool:
    return COLUMNS.get(key) in df.columns


# ---------------------------------------------------------------------------
# 1. Load and clean
# ---------------------------------------------------------------------------

def load_trials(path: str | Path) -> pd.DataFrame:
    """Read the curated trial spreadsheet (.xlsx or .csv)."""
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path)
    df.columns = df.columns.str.strip()
    return df


def check_columns(df: pd.DataFrame, keys=REQUIRED) -> None:
    missing = [COLUMNS[k] for k in keys if COLUMNS[k] not in df.columns]
    if missing:
        raise ValueError(
            "Missing required columns: " + ", ".join(missing)
            + "\n\nColumns in the file:\n" + "\n".join(df.columns)
            + "\n\nEdit botanicals.COLUMNS to match your file."
        )


def clean_trials(df: pd.DataFrame) -> pd.DataFrame:
    """Numeric start year, stripped text, explicit labels for blanks."""
    check_columns(df)
    df = df.copy()
    year = col("year")
    df[year] = pd.to_numeric(df[year], errors="coerce")
    df = df.dropna(subset=[year])
    df[year] = df[year].astype(int)

    for key in ["id", "condition", "botanical"]:
        df[col(key)] = df[col(key)].fillna("").astype(str).str.strip()
    df.loc[df[col("condition")] == "", col("condition")] = "Unlabeled Condition"
    df.loc[df[col("botanical")] == "", col("botanical")] = "Unlabeled Botanical"
    if has_col(df, "sponsor"):
        s = col("sponsor")
        df[s] = df[s].fillna("").astype(str).str.strip().replace("", "Unlabeled Sponsor")
    return df


def filter_recent(df: pd.DataFrame, lookback_years: int = 6):
    """Keep trials starting in the latest year and the `lookback_years` before it.

    Returns (filtered_df, start_year, latest_year).
    """
    year = col("year")
    latest = int(df[year].max())
    start = latest - lookback_years
    out = df[df[year].between(start, latest)].copy()
    return out, start, latest


# ---------------------------------------------------------------------------
# 2. Text mining: most common phrases in titles and summaries, by year
# ---------------------------------------------------------------------------

def _lemmatizer():
    """WordNet lemmatizer if NLTK is installed, otherwise a light plural stripper."""
    try:
        import nltk
        from nltk.stem import WordNetLemmatizer
        for pkg in ("wordnet", "omw-1.4"):
            nltk.download(pkg, quiet=True)
        lem = WordNetLemmatizer()
        lem.lemmatize("tests")  # fails here if the corpus did not download
        return lem.lemmatize
    except Exception:
        def strip_plural(word: str) -> str:
            if len(word) > 4 and word.endswith("ies"):
                return word[:-3] + "y"
            if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
                return word[:-1]
            return word
        return strip_plural


def clean_text(text: str, lemmatize=None) -> str:
    lemmatize = lemmatize or (lambda w: w)
    text = re.sub(r"[^a-z\s]", " ", str(text).lower())
    words = (lemmatize(w) for w in text.split() if w not in STOPWORDS)
    return " ".join(w for w in words if w not in STOPWORDS and len(w) > 2)


def top_phrases_by_year(df: pd.DataFrame, top_n: int = 25, ngram_range=(2, 3),
                        min_trials: int = 2) -> pd.DataFrame:
    """For each start year, the 2-3 word phrases found in the most trials.

    Counts trials containing a phrase (not total mentions), from the study
    title plus brief summary.
    """
    lemmatize = _lemmatizer()
    title = df[col("title")].fillna("") if has_col(df, "title") else ""
    summary = df[col("summary")].fillna("") if has_col(df, "summary") else ""
    text = (title + " " + summary).astype(str).apply(lambda t: clean_text(t, lemmatize))

    results = []
    for year, texts in text.groupby(df[col("year")]):
        texts = [t for t in texts if t.strip()]
        if len(texts) < min_trials:
            continue
        vec = CountVectorizer(ngram_range=ngram_range, min_df=min_trials, binary=True)
        try:
            X = vec.fit_transform(texts)
        except ValueError:  # no phrase appears in min_trials trials
            continue
        counts = pd.DataFrame({
            "Start Year": int(year),
            "Phrase": vec.get_feature_names_out(),
            "Trials Containing Phrase": X.sum(axis=0).A1,
        })
        results.append(counts.nlargest(top_n, "Trials Containing Phrase"))
    if not results:
        return pd.DataFrame(columns=["Start Year", "Phrase", "Trials Containing Phrase"])
    return pd.concat(results, ignore_index=True)


# ---------------------------------------------------------------------------
# 3. Ingredients: one row per trial x ingredient
# ---------------------------------------------------------------------------

def split_ingredients(value) -> list[str]:
    """'Turmeric, Ginger' -> ['Turmeric', 'Ginger']. Blend labels stay whole."""
    if pd.isna(value) or not str(value).strip():
        return []
    return [x.strip() for x in str(value).split(",") if x.strip()]


def standardize_ingredient(name: str) -> str:
    name = re.sub(r"\s+", " ", str(name)).strip()
    return INGREDIENT_FIXES.get(name.lower(), name)


def explode_ingredients(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (trial, ingredient), each ingredient counted once per trial."""
    out = df.copy()
    out["Ingredient"] = out[col("botanical")].apply(split_ingredients)
    out = out.explode("Ingredient").dropna(subset=["Ingredient"])
    out["Ingredient"] = out["Ingredient"].apply(standardize_ingredient)
    out = out[out["Ingredient"] != ""]
    return out.drop_duplicates(subset=[col("id"), "Ingredient"]).copy()


def drop_broad_labels(ing: pd.DataFrame, labels=BROAD_LABELS) -> pd.DataFrame:
    """Remove generic blend labels to focus on named ingredients."""
    return ing[~ing["Ingredient"].isin(labels)].copy()


# ---------------------------------------------------------------------------
# 4. Summary tables
# ---------------------------------------------------------------------------

def _n_trials(frame: pd.DataFrame, by) -> pd.DataFrame:
    return (frame.groupby(by)[col("id")].nunique()
            .reset_index(name="Number of Trials"))


def summary_tables(ing: pd.DataFrame, trials: pd.DataFrame | None = None) -> dict:
    """All summary tables, keyed by a short name (also used as Excel sheet names)."""
    cond, year = col("condition"), col("year")
    t = {}
    t["Top Ingredients"] = (_n_trials(ing, "Ingredient")
                            .sort_values("Number of Trials", ascending=False))
    t["Ingredient by Condition"] = (_n_trials(ing, [cond, "Ingredient"])
                                    .sort_values([cond, "Number of Trials"],
                                                 ascending=[True, False]))
    pivot = ing.pivot_table(index=cond, columns="Ingredient", values=col("id"),
                            aggfunc=pd.Series.nunique, fill_value=0)
    pivot = pivot.loc[pivot.sum(axis=1).sort_values(ascending=False).index]
    t["Condition x Ingredient"] = pivot
    # Percentages are of ingredient mentions within each condition; a trial
    # testing two ingredients contributes to both.
    t["Condition x Ingredient %"] = (pivot.div(pivot.sum(axis=1), axis=0) * 100).round(1)
    t["Top 5 per Condition"] = (t["Ingredient by Condition"]
                                .groupby(cond).head(5).reset_index(drop=True))
    t["Ingredient by Year"] = ing.pivot_table(index="Ingredient", columns=year,
                                              values=col("id"),
                                              aggfunc=pd.Series.nunique, fill_value=0)
    t["Ingredient by Year"] = t["Ingredient by Year"].loc[
        t["Ingredient by Year"].sum(axis=1).sort_values(ascending=False).index]
    if has_col(ing, "sponsor"):
        t["Ingredient by Sponsor"] = ing.pivot_table(
            index="Ingredient", columns=col("sponsor"), values=col("id"),
            aggfunc=pd.Series.nunique, fill_value=0)
    if trials is not None:
        t["Trials per Year"] = _n_trials(trials, year).sort_values(year)
        if has_col(trials, "sponsor"):
            t["Sponsor Type"] = (_n_trials(trials, col("sponsor"))
                                 .sort_values("Number of Trials", ascending=False))
    return t


# ---------------------------------------------------------------------------
# 5. Charts (each saves a PNG to fig_dir and returns the figure)
# ---------------------------------------------------------------------------

def _save(fig, fig_dir, name):
    if fig_dir is not None:
        Path(fig_dir).mkdir(parents=True, exist_ok=True)
        fig.savefig(Path(fig_dir) / name, dpi=300, bbox_inches="tight")
    return fig


def plot_top_ingredients(top: pd.DataFrame, period: str, n: int = 20,
                         fig_dir=None, name="top_ingredients.png", subtitle=""):
    d = top.head(n)
    fig, ax = plt.subplots(figsize=(10, 0.4 * len(d) + 1.5))
    ax.barh(d["Ingredient"], d["Number of Trials"], color="#3B7A57")
    ax.invert_yaxis()
    ax.set_xlabel("Number of trials")
    ax.set_title(f"Top {len(d)} botanical ingredients in clinical trials, {period}{subtitle}{TITLE_NOTE}")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _save(fig, fig_dir, name)


def plot_condition_heatmap(pivot: pd.DataFrame, top_ingredients: list[str], period: str,
                           max_conditions: int = 25, fig_dir=None,
                           name="condition_by_ingredient_heatmap.png"):
    data = pivot[[c for c in top_ingredients if c in pivot.columns]]
    data = data.loc[data.sum(axis=1) > 0]
    data = data.loc[data.sum(axis=1).sort_values(ascending=False).index[:max_conditions]]
    fig, ax = plt.subplots(figsize=(max(10, 0.6 * data.shape[1] + 4),
                                    max(6, 0.45 * data.shape[0] + 2)))
    sns.heatmap(data, annot=True, fmt="g", linewidths=0.5, linecolor="white",
                cmap="Greens", cbar_kws={"label": "Number of trials"}, ax=ax)
    ax.set_xlabel("Botanical ingredient")
    ax.set_ylabel("Condition category")
    ax.set_title(f"Which botanicals are tested for which conditions, {period}{TITLE_NOTE}")
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    fig.tight_layout()
    return _save(fig, fig_dir, name)


def plot_ingredient_trends(by_year: pd.DataFrame, top_ingredients: list[str], period: str,
                           fig_dir=None, name="ingredient_trends_by_year.png"):
    data = by_year.loc[[i for i in top_ingredients if i in by_year.index]].T
    fig, ax = plt.subplots(figsize=(12, 6.5))
    for ingredient in data.columns:
        ax.plot(data.index, data[ingredient], marker="o", label=ingredient)
    ax.set_xlabel("Trial start year")
    ax.set_ylabel("Number of trials")
    ax.set_xticks(data.index)
    ax.set_title(f"Trial starts for the top {data.shape[1]} botanical ingredients, {period}{TITLE_NOTE}")
    ax.legend(bbox_to_anchor=(1.02, 1), loc="upper left", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _save(fig, fig_dir, name)


def plot_top_combinations(by_condition: pd.DataFrame, period: str, n: int = 25,
                          fig_dir=None, name="top_condition_ingredient_pairs.png",
                          subtitle=""):
    d = by_condition.nlargest(n, "Number of Trials").copy()
    d["Pair"] = d[col("condition")] + " | " + d["Ingredient"]
    fig, ax = plt.subplots(figsize=(12, 0.35 * len(d) + 1.5))
    ax.barh(d["Pair"], d["Number of Trials"], color="#3B7A57")
    ax.invert_yaxis()
    ax.set_xlabel("Number of trials")
    ax.set_title(f"Most-tested condition | ingredient pairs, {period}{subtitle}{TITLE_NOTE}")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _save(fig, fig_dir, name)


def plot_sponsor_types(sponsor_counts: pd.DataFrame, period: str, fig_dir=None,
                       name="sponsor_types.png"):
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(sponsor_counts) + 1.5))
    ax.barh(sponsor_counts[col("sponsor")], sponsor_counts["Number of Trials"], color="#3B7A57")
    ax.invert_yaxis()
    ax.set_xlabel("Number of trials")
    ax.set_title(f"Botanical trials by sponsor type, {period}{TITLE_NOTE}")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _save(fig, fig_dir, name)


# ---------------------------------------------------------------------------
# 6. Countries
# ---------------------------------------------------------------------------

def _pre_split(value: str) -> str:
    value = str(value)
    for pattern, new in COUNTRY_PRE_SPLIT.items():
        value = re.sub(re.escape(pattern), new, value)
    return value


def split_countries(value) -> list[str]:
    if pd.isna(value) or not str(value).strip():
        return []
    value = re.sub(r"[\n;|/]", ",", _pre_split(value))
    return [x.strip() for x in value.split(",") if x.strip()]


def country_counts(trials: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Unique trials per country. Returns (counts, one-row-per-trial-country table)."""
    c = col("country")
    out = trials[[col("id"), c]].copy()
    out["Country"] = out[c].apply(split_countries)
    out = out.explode("Country").dropna(subset=["Country"])
    out["Country"] = out["Country"].replace(COUNTRY_ALIASES)
    out = out[~out["Country"].isin(NOT_A_COUNTRY)]
    out = out.drop_duplicates(subset=[col("id"), "Country"])
    counts = (_n_trials(out, "Country")
              .sort_values("Number of Trials", ascending=False)
              .reset_index(drop=True))
    return counts, out


def to_iso3(name: str):
    if name in ISO3_FIXES:
        return ISO3_FIXES[name]
    try:
        import pycountry
        return pycountry.countries.lookup(name).alpha_3
    except Exception:
        return None


def plot_top_countries(counts: pd.DataFrame, period: str, n: int = 20, fig_dir=None,
                       name="top_countries.png"):
    """Bar chart fallback that needs no mapping libraries."""
    d = counts.head(n)
    fig, ax = plt.subplots(figsize=(9, 0.4 * len(d) + 1.5))
    ax.barh(d["Country"], d["Number of Trials"], color="#3B7A57")
    ax.invert_yaxis()
    ax.set_xlabel("Number of trials")
    ax.set_title(f"Countries hosting the most botanical trials, {period}{TITLE_NOTE}")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _save(fig, fig_dir, name)


def plot_country_map(counts: pd.DataFrame, period: str, fig_dir=None,
                     name="country_bubble_map.png"):
    """World map with one bubble per country, sized by number of trials.

    Needs geopandas and pycountry, and downloads Natural Earth boundaries.
    Returns (figure, unmatched country names).
    """
    import geopandas as gpd

    m = counts.copy()
    m["iso_a3"] = m["Country"].apply(to_iso3)
    unmatched = m.loc[m["iso_a3"].isna(), "Country"].tolist()
    m = m.dropna(subset=["iso_a3"])

    world = gpd.read_file(NATURAL_EARTH_URL)
    pts = world.merge(m, left_on="ADM0_A3", right_on="iso_a3", how="inner")
    pts = pts.to_crs(epsg=3857)
    pts["geometry"] = pts.geometry.representative_point()
    pts = pts.to_crs(epsg=4326)

    fig, ax = plt.subplots(figsize=(18, 10))
    world.plot(ax=ax, color="#f2f2f2", edgecolor="#bdbdbd", linewidth=0.5)
    size = 80 + pts["Number of Trials"] / pts["Number of Trials"].max() * 1600
    ax.scatter(pts.geometry.x, pts.geometry.y, s=size, alpha=0.55, color="#3B7A57",
               edgecolor="white", linewidth=1.2, zorder=3)
    for _, r in pts.iterrows():
        ax.text(r.geometry.x, r.geometry.y, f"{r['Country']}\n{int(r['Number of Trials'])}",
                fontsize=7, ha="center", va="center", zorder=4)
    ax.set_title(f"Botanical clinical trial activity by country, {period}{TITLE_NOTE}", fontsize=18, pad=20)
    ax.set_xlim(-180, 180)
    ax.set_ylim(-60, 85)
    ax.axis("off")
    ax.text(-180, -67, "Bubble size and label = number of unique trials with a site in that country.",
            fontsize=9, color="#555555")
    fig.tight_layout()
    return _save(fig, fig_dir, name), unmatched


# ---------------------------------------------------------------------------
# 7. Export
# ---------------------------------------------------------------------------

def export_excel(tables: dict, path: str | Path) -> Path:
    """Write each table to its own sheet (names trimmed to Excel's 31-character limit)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet, table in tables.items():
            keep_index = table.index.name is not None  # pivots keep their row labels
            table.to_excel(writer, sheet_name=sheet[:31], index=keep_index)
    return path
