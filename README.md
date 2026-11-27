# Global Greenhouse Gas Emissions: PCA, Regression & Country Clustering (2013–2022)

Multivariate analysis of greenhouse gas emissions for **218 countries over 10 years**, combining two institutional sources: **Our World in Data** and **EDGAR 2025** (European Commission).

The question: which economic, energy and industrial factors best explain CO₂ emissions per capita, and which groups of countries share the same emission profile?

> University project (BUT Science des Données, semester 4), by Ibrahim BENKHERFELLAH, Axel COULET and Nathan RUELLE.
> The notebook is written in French.

## Key results

- **PCA**: 5 components capture about 76% of the variance. The main axis is **fossil-fuel intensity** (C1, ~32%), not GDP per capita. Agricultural emissions (CH₄, N₂O) form their own axis (C3), independent of fossil CO₂.
- **Multiple regression**: a simple model on GDP per capita explains 56% of CO₂ per capita (R² = 0.56). A 6-variable model reaches **R² = 0.85** by adding coal share, fugitive CH₄, waste CH₄, industrial F-gases and energy intensity.
- **Clustering** on 15 standardized variables (Ward hierarchical clustering and K-Means) finds **4 country profiles**:

| Profile | What sets it apart | Examples |
|---|---|---|
| Industrial, mixed energy | Coal + gas + oil, medium emissions | China, USA, India, Russia, Japan |
| Low emitters | Oil and transport dominated, little heavy industry | Brazil, France, Nigeria, Colombia |
| Oil & gas producers | Very high CO₂ per capita, energy intensity and fugitive CH₄ | Saudi Arabia, Qatar, Kuwait, UAE |
| Agro-exporters | Very high agricultural CH₄ and N₂O | Australia, New Zealand, Uruguay |

The agro-exporter profile does not appear in a 2-variable clustering. It only emerges once non-CO₂ emissions are included.

## Method

1. **Data preparation** (`prepare_data.py`): merge of 11 sources on `(country, year, iso_code)`, 2013–2022 filter, removal of regional aggregates, unit harmonization, missing values set to 0. The notebook then adds derived variables (`co2_per_capita`, `gdp_per_capita`, `ghg_non_co2`).
2. **Exploratory analysis**: distributions, outliers (IQR method), correlation matrices and multicollinearity.
3. **2D clustering** (log CO₂ per capita × log GDP per capita): Ward hierarchical clustering vs K-Means, compared with silhouette scores (0.444 vs 0.488).
4. **PCA** on 15 standardized intensive variables: scree plot, correlation circle, 3D projection, contributions to the 5 retained axes.
5. **Multiple linear regression**: best-subset selection, coefficient inference, residual diagnostics, confidence and prediction bands.
6. **15D clustering**: Ward and K-Means, number of clusters chosen with the elbow method and the dendrogram (K = 4), silhouette analysis, profile heatmap, projection on the first 2 and 3 principal components.

## Data

- [Our World in Data – CO₂ and greenhouse gas emissions](https://github.com/owid/co2-data)
- [EDGAR 2025 – Emissions Database for Global Atmospheric Research](https://edgar.jrc.ec.europa.eu/)

## Run it

```bash
pip install -r requirements.txt
python prepare_data.py           # builds data/donnees_nettoyees.csv from the raw sources
jupyter notebook notebook.ipynb
```

`data/donnees_nettoyees.csv` is already in the repository, so the first step is only needed to rebuild it from the raw files.

## License

All rights reserved: you can read this work, but copying or reusing it requires permission. See [LICENSE](LICENSE).
