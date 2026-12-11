# Nettoyage des données d'impact environnemental

Ce projet part d'un classeur Excel sur le coût environnemental des entreprises entre 2010 et 2019, et en tire des fichiers CSV propres, prêts pour l'analyse.

Le nettoyage est fait par un script ETL : [Nettoyage/ETL/etl.py](Nettoyage/ETL/etl.py).

- **Extraction** : lire le fichier Excel.
- **Transformation** : nettoyer, compléter et vérifier les données.
- **Chargement** : écrire le résultat dans des fichiers CSV.

## En bref

Le classeur contient deux feuilles de données. Elles décrivent les mêmes entreprises, avec deux taux d'actualisation différents : 0 % et 3 %. Les deux passent par le même nettoyage.

| | Feuille 0 % | Feuille 3 % |
|---|---:|---:|
| Lignes lues | 14 035 | 14 035 |
| Doublons écartés | 20 | 20 |
| **Lignes conservées** | **14 015** | **14 015** |
| Entreprises | 2 485 | 2 485 |
| Pays manquants complétés | 21 | 0 |

Une ligne correspond à une entreprise pour une année.

## Les étapes du nettoyage

### 1. Vérifier les colonnes

Le script contrôle que chaque feuille contient exactement les 34 colonnes attendues, dans le bon ordre. Sinon, il s'arrête.

### 2. Renommer les colonnes

Les noms d'origine sont longs et en anglais. Ils sont remplacés par des noms courts en français, sans espaces.

| Avant | Après |
|---|---|
| `Company Name` | `entreprise` |
| `Total Environmental Cost` | `cout_env_total` |
| `SDG 2.1` | `odd_2_1` |

### 3. Nettoyer les textes

Certains textes contenaient des espaces en trop, parfois invisibles. Les espaces multiples sont réduits à un seul, et ceux du début et de la fin sont supprimés.

- Noms d'entreprises : 51 lignes corrigées par feuille. Exemple : `GREIF INC  -CL A` devient `GREIF INC -CL A`.
- Sous-industries GICS : 752 lignes corrigées par feuille. Exemple : `Office REITs` était suivi d'un espace insécable invisible.

### 4. Fixer les types

L'année est convertie en nombre entier et toutes les mesures en nombres décimaux. Une valeur qui n'est pas un nombre provoquerait une erreur.

### 5. Compléter les pays manquants

Dans la feuille 0 %, 21 lignes n'avaient pas de pays. Le script le retrouve grâce aux autres lignes de la même entreprise, dans l'une ou l'autre feuille. Il vérifie d'abord qu'une entreprise n'est jamais associée à deux pays différents. Il ne reste aucun pays manquant.

### 6. Recalculer les ventes et le résultat opérationnel

Ces deux montants ne sont pas dans le fichier d'origine, mais on peut les déduire :

- `ventes_implicites` = coût environnemental total ÷ intensité par rapport aux ventes
- `resultat_op_implicite` = coût environnemental total ÷ intensité par rapport au résultat opérationnel

Ils servent à choisir entre les doublons (étape 7) et à repérer les valeurs atypiques (étape 8).

### 7. Supprimer les doublons

BHP Group et Rio Tinto, des groupes à double cotation, apparaissaient deux fois chaque année. On garde une seule ligne par entreprise et par année : celle avec les ventes les plus élevées.

Cela écarte 20 lignes par feuille (2 entreprises × 10 ans). Elles ne sont pas perdues : elles sont enregistrées dans `lignes_ecartees.csv`. Si un doublon apparaît pour une autre entreprise, le script s'arrête.

### 8. Signaler les valeurs atypiques

Les valeurs étranges ne sont **ni supprimées ni modifiées**. Cinq colonnes valant `True` ou `False` permettent de les repérer, puis de les garder ou de les filtrer selon l'analyse.

| Colonne | Ce qu'elle signale | 0 % | 3 % |
|---|---|---:|---:|
| `flag_ventes_suspectes` | Ventes à prendre avec prudence : probablement dans une autre devise (Grupo Mexico 2014-2017, Naspers 2016-2017, Rockwool 2014-2018), ou double cotation (BHP, Rio Tinto) | 31 | 31 |
| `flag_cout_positif` | Coût environnemental supérieur à 0, alors qu'il est presque toujours négatif | 348 | 340 |
| `flag_resultat_op_absent` | Intensité par rapport au résultat opérationnel manquante | 762 | 762 |
| `flag_ratio_op_instable` | Cette intensité dépasse 10 en valeur absolue, ou le résultat opérationnel est négatif ou nul | 462 | 164 |
| `flag_holding_redondante` | Heineken Holding NV, qui fait double emploi avec Heineken | 10 | 10 |

Les 762 intensités manquantes restent vides : aucune valeur n'est inventée.

### 9. Contrôler le résultat

Avant d'écrire les fichiers, le script vérifie que :

- chaque couple entreprise/année est unique ;
- il n'y a aucune valeur manquante, sauf pour le résultat opérationnel ;
- les années vont de 2010 à 2019 ;
- les ventes sont positives ;
- la part de données imputées (estimées) est comprise entre 0 et 25 % ;
- la somme des 8 catégories d'impact est égale au coût total ;
- la somme des ODD (objectifs de développement durable) est égale au coût total ;
- les deux feuilles décrivent les mêmes entreprises, avec les mêmes ventes.

Si un seul contrôle échoue, aucun fichier n'est écrit. Avec les données actuelles, tous passent.

## Fichiers produits

Ils sont dans [Nettoyage/data/](Nettoyage/data/).

| Fichier | Contenu |
|---|---|
| `impact_env_0pct.csv` | Données nettoyées, taux de 0 % |
| `impact_env_3pct.csv` | Données nettoyées, taux de 3 % |
| `lignes_ecartees.csv` | Les 40 doublons écartés (20 par feuille) |

Les deux fichiers nettoyés ont 41 colonnes : les 34 d'origine, les 2 montants recalculés et les 5 colonnes de signalement.

## Lancer le script

Depuis la racine du projet :

```bash
pip install pandas openpyxl
python Nettoyage/ETL/etl.py
```

Le fichier d'origine, `Nettoyage/BD_Entiere_Vierge.xlsx`, n'est jamais modifié. Les CSV existants sont remplacés à chaque exécution.
