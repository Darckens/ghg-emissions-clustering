"""Data preparation for the greenhouse gas emissions analysis (2013-2022).

Merges 11 sources (1 OWID base file + 6 OWID sector files + 4 EDGAR 2025 sheets)
on (country, year, iso_code) and writes the cleaned dataset used by notebook.ipynb
to data/donnees_nettoyees.csv.

Steps:
    1. Time filter: 2013-2022 (period covered by the EDGAR sector data).
    2. Removal of aggregates: rows without iso_code (continents, income groups, "World").
    3. Unit conversion to tonnes: OWID Mt x 1,000,000, EDGAR kt x 1,000.
    4. Left joins on the OWID base, then remaining missing values set to 0
       (no data = zero or unreported emissions, EDGAR convention).

Usage:
    python prepare_data.py
"""

import logging
from pathlib import Path

import pandas as pd

# Configuration et constantes
log = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent / "data"
OUTPUT_CSV = DATA_DIR / "donnees_nettoyees.csv"

YEAR_MIN = 2013
YEAR_MAX = 2022

JOIN_KEYS = ["country", "year", "iso_code"]

EDGAR_SOURCE = DATA_DIR / "EDGAR_2025_GHGs_CO2eq_AR5_NUTS2_by_country_sector_1990-2024_b.xlsx"

EDGAR_SHEETS = {
    "Fossil CO2": "FOSSIL",
    "CH4 AR5": "CH4",
    "N2O AR5": "N2O",
    "F-gases AR5": "FGASES",
}

EDGAR_FIXED_COLS = [
    "Substance", "ISO", "Country",
    "Subnational code *", "Subnational desc", "Sector",
]
EDGAR_HEADER_ROW = 6

EDGAR_DROP_COLS = {
    "Fossil CO2": [
        "Substance", "Subnational code *", "Subnational desc",
        "FOSSIL_Int_Avi", "FOSSIL_Int_Ship", "FOSSIL_Off-shore",
    ],
    "CH4 AR5": [
        "Substance", "Subnational code *", "Subnational desc",
        "CH4_Agriculture", "CH4_Buildings", "CH4_Energy",
        "CH4_Industry", "CH4_Transport", "CH4_Waste",
        "CH4_Int_Avi", "CH4_Int_Ship", "CH4_Off-shore",
    ],
    "N2O AR5": [
        "Substance", "Subnational code *", "Subnational desc",
        "N2O_Agriculture", "N2O_Buildings", "N2O_Energy",
        "N2O_Industry", "N2O_Transport", "N2O_Waste",
        "N2O_Int_Avi", "N2O_Int_Ship", "N2O_Off-shore",
    ],
    "F-gases AR5": [
        "Substance", "Subnational code *", "Subnational desc",
    ],
}

# Ordre de jointure des sources (il fixe l'ordre des colonnes du CSV final)
JOIN_ORDER = [
    ("owid", "co2_fossil_lu"),
    ("owid", "co2_trade"),
    ("owid", "co2_fuel"),
    ("owid", "co2_sector"),
    ("owid", "ch4_sector"),
    ("edgar", "CH4 AR5"),
    ("owid", "n2o_sector"),
    ("edgar", "N2O AR5"),
    ("edgar", "F-gases AR5"),
    ("edgar", "Fossil CO2"),
]


def load_owid_base(data_dir=DATA_DIR):
    """Load the main OWID file: population, GDP, CO2, total GHG and primary energy."""
    # 1. Chargement OWID
    log.info("Chargement OWID initial…")

    cols_owid_base = [
        "country", "year", "iso_code", "population",
        "gdp", "co2", "total_ghg", "primary_energy_consumption",
    ]
    base = pd.read_csv(
        data_dir / "initial_owid_dataset.csv",
        usecols=cols_owid_base,
        dtype={"gdp": float, "co2": float, "total_ghg": float, "primary_energy_consumption": float},
    )
    base["co2"] = base["co2"] * 1_000_000
    base["total_ghg"] = base["total_ghg"] * 1_000_000
    base["primary_energy_consumption"] = base["primary_energy_consumption"] * 1_000_000
    base = base.loc[base["year"].between(YEAR_MIN, YEAR_MAX)]
    base = base.dropna(subset=["iso_code"])
    return base.reset_index(drop=True)


def load_edgar(source=EDGAR_SOURCE):
    """Load the 4 EDGAR sheets, one column per sector, values in tonnes."""
    # 2. Chargement EDGAR - 4 feuilles
    log.info("Chargement EDGAR (%d feuilles)…", len(EDGAR_SHEETS))

    edgar_raw = {}
    for sheet_name, prefix in EDGAR_SHEETS.items():
        # Lecture du '.xlsx'
        df_edgar = pd.read_excel(str(source), sheet_name=sheet_name, header=None, engine="openpyxl")

        # Promotion des en-têtes
        headers = df_edgar.iloc[EDGAR_HEADER_ROW].tolist()
        df_edgar = df_edgar.iloc[EDGAR_HEADER_ROW + 1:].reset_index(drop=True)
        df_edgar.columns = [str(h) for h in headers]

        # Colonnes année
        year_cols = [c for c in df_edgar.columns if c.startswith("Y_")]
        for col in year_cols:
            df_edgar[col] = pd.to_numeric(df_edgar[col], errors="coerce")

        # Unpivot
        melted = df_edgar.melt(
            id_vars=EDGAR_FIXED_COLS,
            value_vars=year_cols,
            var_name="Annee",
            value_name="Valeur",
        )

        # Pivot par secteur
        pivot_index = ["ISO", "Country", "Annee"]
        pivoted = melted.pivot_table(
            index=pivot_index,
            columns="Sector",
            values="Valeur",
            aggfunc="sum",
        ).reset_index()
        pivoted.columns.name = None

        # Préfixe sur les colonnes secteur + conversion kt → t
        keep = set(pivot_index)
        sector_cols = [c for c in pivoted.columns if c not in keep]
        rename_map = {c: f"{prefix}_{c}" for c in sector_cols}
        pivoted = pivoted.rename(columns=rename_map)
        for new_c in rename_map.values():
            pivoted[new_c] = pivoted[new_c] * 1_000

        # Nettoyage année
        pivoted["Annee"] = pivoted["Annee"].str.replace("Y_", "", regex=False)

        edgar_raw[sheet_name] = pivoted
        log.info("  %s : %d lignes, %d colonnes", sheet_name, pivoted.shape[0], pivoted.shape[1])

    # Filtrage et renommage EDGAR
    edgar = {}
    for sheet_name, df_edgar in edgar_raw.items():
        df_edgar["Annee"] = pd.to_numeric(df_edgar["Annee"], errors="coerce")
        df_edgar = df_edgar.loc[df_edgar["Annee"].notna()]
        df_edgar["Annee"] = df_edgar["Annee"].astype(int)
        df_edgar = df_edgar.loc[df_edgar["Annee"].between(YEAR_MIN, YEAR_MAX)]
        df_edgar = df_edgar.rename(columns={"ISO": "iso_code", "Country": "country", "Annee": "year"})
        cols_to_drop = [c for c in EDGAR_DROP_COLS[sheet_name] if c in df_edgar.columns]
        df_edgar = df_edgar.drop(columns=cols_to_drop)
        df_edgar = df_edgar.dropna(subset=["iso_code"])
        edgar[sheet_name] = df_edgar.reset_index(drop=True)

    return edgar


def _read_owid_detail(path):
    """Read one OWID detail file with harmonized keys, filtered on years and countries."""
    df = pd.read_csv(path)
    df = df.rename(columns={"Year": "year", "Code": "iso_code", "Entity": "country"})
    df = df.loc[df["year"].between(YEAR_MIN, YEAR_MAX)]
    return df.dropna(subset=["iso_code"]).reset_index(drop=True)


def load_owid_details(data_dir=DATA_DIR):
    """Load the 6 OWID detail files (CO2 by fuel and sector, CH4, N2O, trade, land use)."""
    # 3. Chargement OWID - 6 fichiers
    log.info("Chargement OWID détaillé (6 fichiers)…")

    owid_details = {}

    # 3.1 CO2 fossil + land-use
    df = _read_owid_detail(data_dir / "co2-fossil-plus-land-use.csv")
    df = df.rename(columns={
        "Land-use change": "CO2_Land-use change",
        "Fossil fuels": "CO2_Fossil fuels",
    })
    total_col = "Total (fossil fuels and land-use change)"
    if total_col in df.columns:
        df = df.drop(columns=[total_col])
    owid_details["co2_fossil_lu"] = df

    # 3.2 CO2 embedded in trade
    df = _read_owid_detail(data_dir / "co2-emissions-embedded-in-global-trade.csv")
    col_trade = "Annual CO₂ emissions embedded in trade"
    df["CO2_net_exporters"] = df[col_trade].where(df[col_trade] < 0, 0).abs()
    df["CO2_net_importers"] = df[col_trade].where(df[col_trade] > 0, 0)
    df = df.drop(columns=[col_trade])
    owid_details["co2_trade"] = df

    # 3.3 CO2 by fuel
    emissions_dtypes = {k: float for k in ("Oil", "Coal", "Cement", "Gas", "Flaring", "Other industry")}
    df = pd.read_csv(data_dir / "co2-emissions-by-fuel-line.csv", dtype=emissions_dtypes)
    df = df.rename(columns={"Year": "year", "Code": "iso_code", "Entity": "country"})
    df = df.loc[df["year"].between(YEAR_MIN, YEAR_MAX)]
    df = df.dropna(subset=["iso_code"]).reset_index(drop=True)
    keep_fuel_cols = ["country", "iso_code", "year", "Oil", "Coal", "Cement", "Gas", "Flaring"]
    df = df[[c for c in keep_fuel_cols if c in df.columns]]
    df = df.rename(columns={
        "Oil": "CO2_Oil", "Coal": "CO2_Coal", "Cement": "CO2_Cement",
        "Gas": "CO2_Gas", "Flaring": "CO2_Flaring",
    })
    owid_details["co2_fuel"] = df

    # 3.4 CH4 by sector
    df = _read_owid_detail(data_dir / "methane-emissions-by-sector.csv")
    df = df.rename(columns={
        "Agriculture": "CH4_Agriculture",
        "Industry": "CH4_Industry",
        "Other fuel combustion": "CH4_Other fuel combustion",
        "Waste": "CH4_Waste",
        "Land-use change and forestry": "CH4_Land-use change and forestry",
        "Fugitive emissions": "CH4_Fugitive emissions",
        "Buildings": "CH4_Buildings",
        "Electricity and heat": "CH4_Electricity and heat",
        "Manufacturing and construction": "CH4_Manufacturing and construction",
        "Transport": "CH4_Transport",
    })
    if "Aviation and shipping" in df.columns:
        df = df.drop(columns=["Aviation and shipping"])
    owid_details["ch4_sector"] = df

    # 3.5 N2O by sector
    df = _read_owid_detail(data_dir / "nitrous-oxide-emissions-by-sector.csv")
    df = df.rename(columns={
        "Agriculture": "N2O_Agriculture",
        "Industry": "N2O_Industry",
        "Other fuel combustion": "N2O_Other fuel combustion",
        "Waste": "N2O_Waste",
        "Land-use change and forestry": "N2O_Land-use change and forestry",
        "Fugitive emissions": "N2O_Fugitive emissions",
        "Buildings": "N2O_Buildings",
        "Electricity and heat": "N2O_Electricity and heat",
        "Manufacturing and construction": "N2O_Manufacturing and construction",
        "Transport": "N2O_Transport",
    })
    if "Aviation and shipping" in df.columns:
        df = df.drop(columns=["Aviation and shipping"])
    owid_details["n2o_sector"] = df

    # 3.6 CO2 by sector
    df = _read_owid_detail(data_dir / "co2-emissions-by-sector.csv")
    df = df.rename(columns={
        "Industry": "CO2_Industry",
        "Other fuel combustion": "CO2_Other fuel combustion",
        "Land-use change and forestry": "CO2_Land-use change and forestry",
        "Fugitive emissions": "CO2_Fugitive emissions",
        "Buildings": "CO2_Buildings",
        "Electricity and heat": "CO2_Electricity and heat",
        "Manufacturing and construction": "CO2_Manufacturing and construction",
        "Transport": "CO2_Transport",
        "Aviation and shipping": "CO2_Aviation and shipping",
    })
    owid_details["co2_sector"] = df

    return owid_details


def prepare_for_join(df):
    """Keep the join keys and numeric columns, one row per (country, year, iso_code)."""
    data_cols = [c for c in df.columns if c not in JOIN_KEYS]
    numeric_data_cols = df[data_cols].select_dtypes(include="number").columns.tolist()
    return df[JOIN_KEYS + numeric_data_cols].groupby(JOIN_KEYS, as_index=False)[numeric_data_cols].sum(min_count=1)


def merge_sources(base, frames_to_join):
    """Left-join every source on the OWID base, then set remaining missing values to 0."""
    # 5. Jointure en chaîne
    log.info("Jointure de %d sources…", len(frames_to_join))

    result = base.copy()
    result["year"] = result["year"].astype(int)
    for df in frames_to_join:
        df["year"] = df["year"].astype(int)
        result = result.merge(df, on=JOIN_KEYS, how="left")

    result = result.fillna(0)
    return result.sort_values(JOIN_KEYS[:2]).reset_index(drop=True)


def build_dataset(data_dir=DATA_DIR, edgar_source=EDGAR_SOURCE):
    """Run the full pipeline and return the cleaned dataset with the OWID base."""
    base = load_owid_base(data_dir)
    edgar = load_edgar(edgar_source)
    owid_details = load_owid_details(data_dir)

    # 4. Préparation des DataFrames pour la jointure
    log.info("Préparation des DataFrames pour la jointure…")
    sources = {"owid": owid_details, "edgar": edgar}
    frames_to_join = [prepare_for_join(sources[origin][key]) for origin, key in JOIN_ORDER]

    return merge_sources(base, frames_to_join), base


def main(output_csv=OUTPUT_CSV):
    df_final, base = build_dataset()

    # 6. Export CSV
    output_csv = Path(output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df_final.to_csv(str(output_csv), index=False)
    log.info("Fichier exporté → %s", output_csv)

    # 7. Vérification
    print(f"Nombre de lignes base : {base.shape[0]}")
    print(f"Nombre de lignes final : {df_final.shape[0]}")
    if base.shape[0] != df_final.shape[0]:
        print("Attention : Le nombre de lignes a changé")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%H:%M:%S",
    )
    main()
