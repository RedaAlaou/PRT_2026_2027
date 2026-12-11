
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parent.parent
SOURCE = RACINE / "BD_Entiere_Vierge.xlsx"
SORTIE = RACINE / "data"

# Taux d'actualisation -> feuille du classeur
FEUILLES = {
    "0pct": "Final Raw Sample(0%)",
    "3pct": "Final Raw Sample(3%)",
}

COLONNES = {
    "Year": "annee",
    "Company Name": "entreprise",
    "Country": "pays",
    "GICS Sub-Industry": "sous_industrie_gics",
    "Industry (Exiobase)": "industrie_exiobase",
    "Environmental Intensity (Sales)": "intensite_ventes",
    "Environmental Intensity (Op Inc)": "intensite_resultat_op",
    "Total Environmental Cost": "cout_env_total",
    "Working Capacity": "capacite_travail",
    "Fish Production Capacity": "production_poisson",
    "Crop Production Capacity": "production_cultures",
    "Meat Production Capacity": "production_viande",
    "Biodiversity": "biodiversite",
    "Abiotic Resources": "ressources_abiotiques",
    "Water production capacity (Drinking water & Irrigation Water)": "production_eau",
    "Wood Production Capacity": "production_bois",
    "SDG 1.5": "odd_1_5",
    "SDG 2.1": "odd_2_1",
    "SDG 2.2": "odd_2_2",
    "SDG 2.3": "odd_2_3",
    "SDG 2.4": "odd_2_4",
    "SDG 3.3": "odd_3_3",
    "SDG 3.4": "odd_3_4",
    "SDG 3.9": "odd_3_9",
    "SDG 6": "odd_6",
    "SDG 12.2": "odd_12_2",
    "SDG 14.1": "odd_14_1",
    "SDG 14.2": "odd_14_2",
    "SDG 14.3": "odd_14_3",
    "SDG 14.c": "odd_14_c",
    "SDG 15.1": "odd_15_1",
    "SDG 15.2": "odd_15_2",
    "SDG 15.5": "odd_15_5",
    "% Imputed": "part_imputee",
}
TEXTE = ["entreprise", "pays", "sous_industrie_gics", "industrie_exiobase"]
NUMERIQUES = [c for c in COLONNES.values() if c not in TEXTE + ["annee"]]
CATEGORIES = NUMERIQUES[3:11]  # les 8 « safeguard subjects »
ODD = [c for c in NUMERIQUES if c.startswith("odd_")]
CLE = ["entreprise", "annee"]

VENTES_AUTRE_DEVISE = {
    "GRUPO MEXICO SAB DE CV": range(2014, 2018),
    "NASPERS LTD": range(2016, 2018),
    "ROCKWOOL A/S": range(2014, 2019),
}
DOUBLE_COTATION = ["BHP GROUP LTD", "RIO TINTO GROUP"]
HOLDING_REDONDANTE = "HEINEKEN HOLDING NV"
SEUIL_RATIO_OP = 10


# ---------------------------------------------------------------- Extraction
def extraire(source: Path = SOURCE) -> dict[str, pd.DataFrame]:
    """Lit les deux feuilles de données et vérifie leurs colonnes."""
    feuilles = pd.read_excel(source, sheet_name=list(FEUILLES.values()))
    donnees = {}
    for taux, nom in FEUILLES.items():
        df = feuilles[nom]
        if list(df.columns) != list(COLONNES):
            raise ValueError(f"Colonnes inattendues dans la feuille « {nom} »")
        donnees[taux] = df
    return donnees


# ------------------------------------------------------------ Transformation
def normaliser(df: pd.DataFrame) -> pd.DataFrame:
    """Renomme les colonnes, nettoie les textes et impose les types."""
    df = df.rename(columns=COLONNES)
    for col in TEXTE:
        # \s couvre aussi les espaces insécables présents dans les libellés GICS
        df[col] = df[col].str.replace(r"\s+", " ", regex=True).str.strip()
    df["annee"] = df["annee"].astype(int)
    df[NUMERIQUES] = df[NUMERIQUES].apply(pd.to_numeric).astype(float)
    return df


def completer_pays(donnees: dict[str, pd.DataFrame]) -> None:
    """Complète les pays manquants grâce à l'autre feuille ou aux autres années."""
    ref = pd.concat(donnees.values()).dropna(subset=["pays"])
    ref = ref[["entreprise", "pays"]].drop_duplicates()
    if ref["entreprise"].duplicated().any():
        raise ValueError("Une entreprise est associée à plusieurs pays")
    ref = ref.set_index("entreprise")["pays"]
    for df in donnees.values():
        df["pays"] = df["pays"].fillna(df["entreprise"].map(ref))


def ajouter_ventes(df: pd.DataFrame) -> pd.DataFrame:
    """Retrouve ventes et résultat opérationnel à partir des intensités."""
    df["ventes_implicites"] = df["cout_env_total"] / df["intensite_ventes"]
    df["resultat_op_implicite"] = df["cout_env_total"] / df["intensite_resultat_op"]
    return df


def dedoublonner(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Garde une ligne par entreprise et par année : celle aux ventes les plus élevées.

    Seuls BHP et Rio Tinto sont concernés. Renvoie (conservées, écartées).
    """
    inconnus = set(df.loc[df.duplicated(CLE), "entreprise"]) - set(DOUBLE_COTATION)
    if inconnus:
        raise ValueError(f"Doublons non prévus : {sorted(inconnus)}")
    df = df.sort_values(CLE + ["ventes_implicites"], ascending=[True, True, False])
    doublon = df.duplicated(CLE)
    return df[~doublon].reset_index(drop=True), df[doublon].reset_index(drop=True)


def signaler(df: pd.DataFrame) -> pd.DataFrame:
    """Ajoute des indicateurs : les valeurs atypiques sont signalées, pas supprimées."""
    autre_devise = pd.Series(False, index=df.index)
    for entreprise, annees in VENTES_AUTRE_DEVISE.items():
        autre_devise |= df["entreprise"].eq(entreprise) & df["annee"].isin(annees)

    df["flag_ventes_suspectes"] = autre_devise | df["entreprise"].isin(DOUBLE_COTATION)
    df["flag_cout_positif"] = df["cout_env_total"] > 0
    df["flag_resultat_op_absent"] = df["intensite_resultat_op"].isna()
    df["flag_ratio_op_instable"] = (
        df["intensite_resultat_op"].abs().gt(SEUIL_RATIO_OP)
        | df["resultat_op_implicite"].le(0)
    )
    df["flag_holding_redondante"] = df["entreprise"].eq(HOLDING_REDONDANTE)
    return df


def controler(donnees: dict[str, pd.DataFrame]) -> None:
    """Arrête l'ETL si les données nettoyées sont incohérentes."""
    for taux, df in donnees.items():
        total = df["cout_env_total"]
        obligatoires = df.drop(columns=["intensite_resultat_op", "resultat_op_implicite"])
        tests = {
            "clé entreprise/année unique": not df.duplicated(CLE).any(),
            "aucune valeur manquante": not obligatoires.isna().any().any(),
            "années 2010-2019": df["annee"].between(2010, 2019).all(),
            "ventes positives": df["ventes_implicites"].gt(0).all(),
            "part imputée entre 0 et 25 %": df["part_imputee"].between(0, 0.25).all(),
            "somme des 8 catégories = total":
                (df[CATEGORIES].sum(axis=1) - total).abs().le(total.abs() * 1e-5).all(),
            "somme des ODD = total":
                (df[ODD].sum(axis=1) - total).abs().le(total.abs() * 1e-5).all(),
        }
        echecs = [nom for nom, ok in tests.items() if not ok]
        if echecs:
            raise ValueError(f"Contrôles échoués ({taux}) : {echecs}")

    # Les feuilles sources sont triées différemment : on compare après tri par clé.
    a, b = donnees.values()
    if not a[CLE + TEXTE[1:]].equals(b[CLE + TEXTE[1:]]):
        raise ValueError("Les deux feuilles ne décrivent pas les mêmes entreprises")
    if not (a["ventes_implicites"] / b["ventes_implicites"] - 1).abs().lt(1e-9).all():
        raise ValueError("Les ventes implicites diffèrent entre les deux feuilles")


def transformer(brut: dict[str, pd.DataFrame]):
    """Enchaîne le nettoyage. Renvoie (données nettoyées, lignes écartées)."""
    donnees = {taux: normaliser(df) for taux, df in brut.items()}
    completer_pays(donnees)
    propres, ecartees = {}, {}
    for taux, df in donnees.items():
        df, ecartees[taux] = dedoublonner(ajouter_ventes(df))
        propres[taux] = signaler(df)
    controler(propres)
    return propres, ecartees


# ---------------------------------------------------------------- Chargement
def charger(propres, ecartees, sortie: Path = SORTIE) -> None:
    """Écrit les CSV (UTF-8 avec BOM, lisibles par Excel et pandas)."""
    sortie.mkdir(exist_ok=True)
    for taux, df in propres.items():
        df.to_csv(sortie / f"impact_env_{taux}.csv", index=False, encoding="utf-8-sig")
    pd.concat(ecartees, names=["taux", None]).reset_index(level="taux").to_csv(
        sortie / "lignes_ecartees.csv", index=False, encoding="utf-8-sig"
    )


def main() -> None:
    print(f"Extraction : {SOURCE.name}")
    brut = extraire()
    propres, ecartees = transformer(brut)
    charger(propres, ecartees)
    for taux, df in propres.items():
        pays_manquants = brut[taux]["Country"].isna().sum()
        print(f"\n[{taux}] {len(brut[taux])} lignes lues, {len(ecartees[taux])} écartées, "
              f"{len(df)} conservées ({df['entreprise'].nunique()} entreprises)")
        print(f"  pays complétés : {pays_manquants}")
        for flag in df.filter(like="flag_"):
            print(f"  {flag} : {df[flag].sum()}")
    print(f"\nFichiers écrits dans {SORTIE}")


if __name__ == "__main__":
    main()
