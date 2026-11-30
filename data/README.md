# Data

## Your own trials

Save your spreadsheet here as `my_trials.xlsx` (a `.csv` works too; update `MY_DATA` in the notebook). It is ignored by git, so it is never uploaded by accident. If it's missing, the notebook falls back to the example data.

To build one:

1. Search [ClinicalTrials.gov](https://clinicaltrials.gov) for the trials you're interested in and download the results.
2. Add a **Start Year** column from the study start date.
3. Give each trial a **Condition Category** and list its **Botanical Category** (comma-separated ingredient names).

## Example data

`example_trials.csv` holds 272 **synthetic** trials made by `../scripts/make_example_data.py`. The IDs start with `EXAMPLE-`, and none of the rows describe real studies. The file includes the kinds of mess real exports have (misspellings, mixed capitalization, several country formats, blank cells, a non-numeric year) so you can see the cleaning steps work.

## Columns

Change column names in one place, `bt.COLUMNS` in `src/botanicals.py`.

| Column | Required | Description | Example |
|---|---|---|---|
| `NCT Number` | yes | Trial identifier, used to count unique trials | `NCT05123456` |
| `Start Year` | yes | Year the trial started | `2023` |
| `Condition Category` | yes | Condition or application group you assign | `Gut health` |
| `Botanical Category` | yes | Ingredient(s), comma-separated. `Botanical Blend`, `Defined Botanical Blend` and `Unnamed Botanical` are treated as broad labels | `Turmeric, Ginger` |
| `Study Title` | for phrase analysis | Title from ClinicalTrials.gov | |
| `Brief Summary` | for phrase analysis | Brief summary from ClinicalTrials.gov | |
| `Country` | for country charts | Countries with a trial site, separated by `,` `;` `\|` or `/` | `United States, Canada` |
| `Sponsor Type` | for the sponsor chart | For example Academic, Industry, Collaboration | `Industry` |

If an optional column is missing, that section is skipped with a message and the rest of the notebook still runs.
