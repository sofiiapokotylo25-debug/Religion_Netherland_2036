# Religion in the Netherlands, 2036

A reproducible project scaffold for the EVS/WVS homework. **No survey data or results are included yet.** The analysis will not produce defensible estimates until the registered EVS/WVS joint-file data and its documentation are added locally and `config.json` is filled using the official codebook.

## Project contents

- `analysis.py` — summarizes the three dimensions by birth cohort and wave, then produces transparent exploratory 2036 projections and respondent-bootstrap intervals.
- `config.example.json` — copy to `config.json` and replace every placeholder with verified column names, survey years, and response codes from your downloaded file and codebook.
- `SCENARIO_TEMPLATE.md` — prompts for the one-page general-reader scenario; complete it only after inspecting actual outputs.
- `AI_log.md` — log template. Record the tools and prompts you actually used; do not claim a tool or source check that did not happen.

## Setup and run

1. Register with GESIS or WVSA, download the joint EVS/WVS file, and consult its documentation. Choose the Netherlands only if the downloaded file contains at least three usable waves for the country; otherwise update the country filter and project title to another eligible European country.
2. Keep the data private/local unless its licence explicitly permits redistribution. Place a CSV export at `data/survey.csv`; do not commit the survey microdata or credentials.
3. Create and edit `config.json` from `config.example.json`. Verify each item against the codebook. Choose measures that correspond to belief, religious affiliation/belonging, and practice. For each measure, explicitly list the raw values coded as 1 (yes); all other non-missing values are treated as 0. Exclude refusals, don't-knows, and other non-substantive responses using `missing_values`.
4. Install dependencies and run:

   ```bash
   python -m pip install -r requirements.txt
   python analysis.py --config config.json
   ```

5. Inspect `results/cohort_by_wave.csv`, `results/forecast_2036.csv`, and the figures. Validate the recodes and denominators before writing the scenario. The script refuses to run when placeholders remain or fewer than three Netherlands waves are configured.

## What the forecast means (and does not mean)

For each dimension, the script fits a straight-line trend to each birth cohort's observed wave-level proportion, projects that trend to 2036, clips projected proportions to 0–1, and combines cohorts using their shares in the latest observed wave. Percentile intervals come from resampling respondents within each wave and repeating the calculation. This is a deliberately simple exploratory back-cast/forecast, not a population-weighted demographic forecast or a causal model. It holds the latest observed cohort composition fixed; it cannot represent cohorts not yet observed, migration, changing survey composition, or uncertainty in the model form. Explain these limitations and compare the back-cast output with the observed held-out wave before presenting conclusions.

The repository intentionally does not include `MY_FORECAST.md`: the assignment requires your own 5–7 line forecast as the final step. Write it yourself only after completing the analysis and other deliverables, then commit that file last.
