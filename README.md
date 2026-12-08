# Kenya electricity mix

Kenya's implied electricity demand rose by **4.634 TWh** between 2020 and 2025. This project asks how much of the increase showed up in domestic generation and how much in net imports. It also shows how the sources of domestic power changed.

**[Read the brief](reports/brief.md)** · **[Download the dashboard](reports/dashboard.html)** · **[Use the annual table](reports/annual.csv)** · **[Check the source manifest](data/source.json)**

## What changed

- Domestic generation rose **3.229 TWh** and net imports rose **1.404 TWh**. The remaining **0.001 TWh** is a display-rounding gap. Net imports accounted for about **30% of the change** and represented about **9% of implied demand in 2025**. The two percentages use different denominators.
- **Solar added 1.444 TWh**, the largest increase among Ember's nine generation categories. **Other renewables** added **1.382 TWh**. **Hydro fell 1.298 TWh**. Ember's “Other renewables” category includes geothermal, wave and tidal power. Kenya's regulator reports geothermal separately in its own fiscal-year series. [Ember fuel definitions](https://files.ember-energy.org/public-downloads/ember_electricity_data_methodology.pdf#page=10) · [EPRA 2025/26 energy mix](https://epra.go.ke/sites/default/files/2026-09/Energy%20%26%20Petroleum%20Statistics%20Report%202026.pdf#page=15)
- Renewable output grew by **2.581 TWh**, while its share fell from **93.8% to 90.9%**. Other fossil output grew faster relative to its starting level. A falling share by itself can hide an increase in the amount of renewable electricity produced.

For a planning discussion, start with the demand and domestic generation trend. The balance underneath shows the role of net imports. The second chart shows which sources explain the generation change in TWh. Electricity reliability needs evidence on outages, the timing of demand, available capacity and network constraints.

## Reproduce it offline

From this folder, run the checks and build with **Python 3.10 or newer**. No packages or account are needed. On Windows, substitute `py` if that is your Python command.

```powershell
python analyze.py --check
python -m unittest discover -s tests -v
python analyze.py
```

The build creates [a Markdown brief](reports/brief.md), [a derived CSV for Excel or SQL](reports/annual.csv), and [a standalone HTML dashboard](reports/dashboard.html). Save the HTML and open it in a browser to use the year selectors. The file contains the data, charts and styling. GitHub's file viewer displays its source. To build a different default comparison, run `python analyze.py --from-year 2015 --to-year 2025`.

## Data and interpretation

The [local input](data/kenya_ember.csv) keeps **442 observations** from Ember's Kenya annual CSV, covering **2000 to 2025**. There are 17 rows per year. Nine are separate generation categories. The rest are published subtotals, total generation, demand, or net imports. The analysis keeps the nine categories distinct to avoid counting wind and solar once as individual categories and again as a subtotal. Source figures are in **terawatt-hours (TWh)**, a measure of energy produced or moved over time. Power and installed capacity use different units such as megawatts (MW). Ember lists EIA as the source of Kenya's annual generation and net-import series in its methodology and lists KNBS for its monthly coverage. [Ember dataset](https://ember-energy.org/data/yearly-electricity-data/) · [Kenya source notes](https://files.ember-energy.org/public-downloads/ember_electricity_data_methodology.pdf#page=54)

| Measure | Basis used here |
| --- | --- |
| Renewable share | Published renewable generation divided by domestic generation |
| Net import share | Net imports divided by Ember's implied demand |
| Implied demand | Ember's published balance of domestic generation plus net imports, subject to display rounding |
| Source driver | End-year generation minus start-year generation, in TWh |

Net imports mean imports minus exports. In 2006, 2007 and 2008 the source prints negative values, indicating net exports. The validator rejects missing observations instead of filling them with zeros. The snapshot stops at 2025. Data for a later year would require a new download and review.

The annual demand balance gives a system-level measure of implied demand. Household consumption requires separate metered or survey data. This snapshot has no fuel breakout for imported electricity, so 90.9% applies to **domestic generation**. The regulator's fiscal year ends in June and its energy-mix chart includes gross imports. Match periods, coverage and denominators before comparing those percentages to Ember's calendar-year domestic generation mix. [EPRA fiscal-year figure](https://epra.go.ke/sites/default/files/2026-09/Energy%20%26%20Petroleum%20Statistics%20Report%202026.pdf#page=15)

## Checks and refresh

The source manifest pins the data page date, download date, covered years, row count and SHA-256 fingerprints for the upstream file and local slice. Every year must contain the full source set, the expected aggregate flags and valid signs. Each total is reconciled against its components. The checks allow up to half the last displayed digit per term at thousandth-TWh precision and preserve the gaps in the brief. Published shares are checked against the possible ratio range of displayed generation values. These consistency checks cannot establish completeness of power-plant reporting, especially for distributed generation. [Ember fuel definitions and distributed solar notes](https://files.ember-energy.org/public-downloads/ember_electricity_data_methodology.pdf#page=10)

Ember can amend past periods. With the downloaded global CSV saved locally, build a candidate in a new folder. Enter the release date printed on the dataset page and the date you downloaded the file. The commands below rebuild the bundled release for comparison if you have the original download.

```powershell
python refresh.py ember-global.csv review/candidate --release 2026-12-01 --retrieved 2026-12-09
python analyze.py --snapshot-dir review/candidate --check
python analyze.py --snapshot-dir review/candidate --output-dir review/reports
```

Compare the candidate data, manifest and reports to the current version. Keep the manifest and its CSV together when adopting an update. A hash match verifies the snapshot bytes against the checked manifest. Check the upstream publisher and version before trusting a new manifest.

### Data credit

Ember, *Yearly Electricity Data*, dataset page dated 1 December 2026, retrieved 9 December 2026. The extract filters to Kenya, retains eight source columns and sorts the rows. Yearly views, shares and comparisons derived in this repository are identified in the brief and annual table. [Ember dataset](https://ember-energy.org/data/yearly-electricity-data/) · [Dataset license statement](https://ember-energy.org/data/electricity-data-explorer/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
