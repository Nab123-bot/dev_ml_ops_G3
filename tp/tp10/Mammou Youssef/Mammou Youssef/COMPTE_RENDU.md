# TP10 — MaintAI 1.0.0

**Mammou Youssef** | 24 décembre 2026 · MaintAI · Données synthétiques
## 1. État initial



~~~
27 failed, 106 passed, 4 warnings in 28.70s
~~~


## 2. Mesurer les erreurs

**Hypothèse avant exécution.** Le minimum devrait se situer sous 0,30. Une panne oubliée coûte environ 6,67 fois plus qu’une fausse alerte. La règle de décision donne un seuil théorique de 0,1304 si les probabilités sont calibrées. Voir [ADR 009](009-seuil-par-le-cout.md).

À chaque seuil, le nombre d’interventions vaut VP + FP et le nombre de pannes manquées vaut FN. La comparaison avec la stratégie sans alertes se fait en calculant le gain net de 10 000 × VP − 1 500 × FP en DH. L’AUC de 0,944 et la précision moyenne de 0,76 indiquées dans le cours décrivent la qualité du classement sans fixer le volume d’interventions.



~~~python
def matrice_confusion(y_vrai, proba, seuil: float) -> dict:
    """Les quatre cases : vrais positifs, faux positifs, faux négatifs, vrais négatifs."""
    m = {"vp": 0, "fp": 0, "fn": 0, "vn": 0}
    for y, p in zip(y_vrai, proba, strict=True):
        if p >= seuil:
            m["vp" if y == 1 else "fp"] += 1
        else:
            m["fn" if y == 1 else "vn"] += 1
    return m

def metriques(m: dict) -> dict:
    """Rappel, précision et F1 à partir de la matrice ; 0 quand la division est impossible."""
    vp, fp, fn = m["vp"], m["fp"], m["fn"]

    def ratio(a, b):
        return round(a / b, 3) if b else 0.0

    return {"rappel": ratio(vp, vp + fn), "precision": ratio(vp, vp + fp),
            "f1": ratio(2 * vp, 2 * vp + fp + fn)}

def cout(m: dict, cout_panne: float, cout_alerte: float) -> float:
    """Une panne ratée coûte cout_panne ; une fausse alerte coûte cout_alerte."""
    return m["fn"] * cout_panne + m["fp"] * cout_alerte

def meilleur_seuil(lignes: list[dict]) -> dict:
    """Le seuil de plus faible coût ; à coût égal, le plus haut (moins d'alertes)."""
    return min(lignes, key=lambda ligne: (ligne["cout"], -ligne["seuil"]))

def seuil_theorique(cout_panne: float, cout_alerte: float) -> float:
    """Le seuil qui minimise le coût si les probabilités du modèle sont justes (bien calibrées)."""
    return cout_alerte / (cout_panne + cout_alerte)
~~~


~~~
seuil   VP   FP   FN   VN  rappel précision     F1   coût (DH)
  0.05  132  229    4  635   0.971     0.366  0.531     383,500
  0.10  125  163   11  701   0.919     0.434  0.590     354,500
  0.15  119  119   17  745   0.875     0.500  0.636     348,500  <- le moins cher
  0.20  114   96   22  768   0.838     0.543  0.659     364,000
  0.25  108   78   28  786   0.794     0.581  0.671     397,000
  0.30  102   62   34  802   0.750     0.622  0.680     433,000
  0.35   98   53   38  811   0.721     0.649  0.683     459,500
  0.40   93   47   43  817   0.684     0.664  0.674     500,500
  0.45   87   37   49  827   0.640     0.702  0.669     545,500
  0.50   78   28   58  836   0.574     0.736  0.645     622,000
  0.55   72   22   64  842   0.529     0.766  0.626     673,000
  0.60   65   18   71  846   0.478     0.783  0.594     737,000
  0.65   62   15   74  849   0.456     0.805  0.582     762,500
  0.70   55   10   81  854   0.404     0.846  0.547     825,000
  0.75   49    5   87  859   0.360     0.907  0.516     877,500
  0.80   37    4   99  860   0.272     0.902  0.418     996,000
  0.85   33    2  103  862   0.243     0.943  0.386   1,033,000
  0.90   22    1  114  863   0.162     0.957  0.277   1,141,500
  0.95   13    0  123  864   0.096     1.000  0.174   1,230,000
Seuil théorique : 0.130 ; seuil mesuré le moins cher : 0.15
Pour l'adopter : python -m maintai.train --threshold 0.15
~~~

| Seuil | Alertes | Pannes manquées | Rappel | Précision | F1 | Coût (DH) |
|---|---:|---:|---:|---:|---:|---:|
| 0,30 (ancien) | 164 | 34 | 0,750 | 0,622 | 0,680 | 433 000 |
| 0,35 (meilleur F1) | 151 | 38 | 0,721 | 0,649 | 0,683 | 459 500 |
| 0,15 (retenu) | 238 | 17 | 0,875 | 0,500 | 0,636 | 348 500 |

En passant de 0,30 à 0,15, l’atelier traite 74 alertes supplémentaires. Les 17 pannes supplémentaires détectées économisent 170 000 DH. Les 57 faux positifs supplémentaires coûtent 85 500 DH. Le gain net atteint 84 500 DH pour 1 000 relevés. Le F1 ignore cette différence de tarifs. Son optimum coûte 111 000 DH de plus que le seuil retenu.

## 3. Expliquer une alerte

**Hypothèse avant lecture du générateur.** Je m’attends à ce que les vibrations et la température soient les premiers indicateurs, suivis de la charge et des heures de fonctionnement. Le classement se vérifie en comparant les valeurs absolues des coefficients standardisés. Pour un relevé particulier, la contribution dépend aussi de la distance à la moyenne.

**Exemple reproduit localement.** À 72,5 °C, 6,1 mm/s, 85 % et 15 000 h, les contributions totalisent 6,790. Avec la base de −3,728, on retrouve un logit de 3,062 et une probabilité de 0,9553.

**Message au chef d’équipe.** « Le modèle estime le risque à environ 96 %. Les quatre mesures augmentent son estimation. Je recommande un contrôle prioritaire pour identifier l’origine du problème. »



~~~
Coefficients (effet d'un écart-type sur le logit) : {'temperature_c': 1.37, 'vibration_mm_s': 2.164, 'load_pct': 1.248, 'runtime_hours': 0.718}
Importance par permutation (baisse de l'average precision) : {'temperature_c': 0.171, 'vibration_mm_s': 0.519, 'load_pct': 0.162, 'runtime_hours': 0.055}
Relevé : {'temperature_c': 72.5, 'vibration_mm_s': 6.1, 'load_pct': 85.0, 'runtime_hours': 15000}
  base (relevé moyen) : -3.728
  vibration_mm_s   +3.125
  temperature_c    +1.733
  load_pct         +1.313
  runtime_hours    +0.619
  logit = +3.062  ->  probabilité 0.9553
  le modèle donne : 0.9553
~~~
Les deux classements confirment la prédiction. La règle du générateur attribue un poids positif aux quatre mesures. La standardisation permet de comparer leurs effets malgré leurs unités différentes. Les vibrations dominent également cette alerte.

~~~python
def importance_globale(model) -> dict:
    """Le coefficient de chaque variable standardisée : l'effet d'un écart-type sur le logit."""
    return {f: round(float(c), 3) for f, c in zip(FEATURES, model.named_steps["clf"].coef_[0])}

def contributions(model, releve: dict) -> dict:
    """Valeurs SHAP exactes d'un relevé, sur l'échelle du logit."""
    clf = model.named_steps["clf"]
    z = model.named_steps["scale"].transform(pd.DataFrame([releve])[FEATURES])[0]
    effets = dict(zip(FEATURES, clf.coef_[0] * z))
    base = float(clf.intercept_[0])
    logit = base + math.fsum(effets.values())
    ordre = sorted(effets, key=lambda f: abs(effets[f]), reverse=True)
    return {
        "base": round(base, 3),
        "contributions": {f: round(float(effets[f]), 3) for f in ordre},
        "logit": round(logit, 3),
        "probabilite": round(1 / (1 + math.exp(-logit)), 4),
    }
~~~


~~~python
@router.post("/explain", response_model=ExplicationOut)
def explain(reading: SensorReading) -> ExplicationOut:
    """TP10 : la probabilité, et ce que chaque variable y a contribué."""
    predictor = state.get("predictor")
    if predictor is None:
        raise HTTPException(status_code=503, detail="Modèle absent, lancez python -m maintai.train")
    return ExplicationOut(**contributions(predictor.model, reading.model_dump()))
~~~
Requête et réponse HTTP 200 avec FastAPI TestClient pour POST /v1/explain. La probabilité concorde avec POST /v1/predict à 0,001 près.

~~~json
[
  {
    "temperature_c": 72.5,
    "vibration_mm_s": 6.1,
    "load_pct": 85,
    "runtime_hours": 15000
  },
  {
    "probabilite": 0.9553,
    "base": -3.728,
    "contributions": {
      "vibration_mm_s": 3.125,
      "temperature_c": 1.733,
      "load_pct": 1.313,
      "runtime_hours": 0.619
    }
  }
]
~~~

## 4. Classement des tests

Classement des fichiers de tests, en omettant le préfixe `test_` et l’extension `.py`.

| Niveau | Modules |
| --- | --- |
| Données | data |
| Modèle et suivi | train, evaluation, explain, comportement, monitoring, tracking |
| API | api, explain_api, assistant_api, security |
| Client et interface | client, cli, ui |
| RAG et LLM | rag, answer, llm, securite_rag |
| Livraison | ci, docker, package, model_card |


~~~python
"""TP10 · sprint 3 : tester le comportement du modèle, et pas seulement le code.

Trois familles :
  - la qualité minimale : le modèle doit rester au-dessus d'un niveau convenu, sinon la CI est rouge ;
  - les tests de direction : plus de vibration ne doit jamais faire baisser le risque ;
  - les tests d'invariance : ce qui ne doit rien changer ne change rien.
"""
import joblib
import pandas as pd
import pytest

from maintai.config import FEATURES, get_settings
from maintai.evaluation import matrice_confusion, metriques

NORMAL = {"temperature_c": 60.0, "vibration_mm_s": 3.0, "load_pct": 60.0, "runtime_hours": 10000}
HAUSSES = {"temperature_c": 10, "vibration_mm_s": 2, "load_pct": 20, "runtime_hours": 5000}


@pytest.fixture
def model(trained_model):
    return joblib.load(trained_model / "models" / "model.joblib")


def proba(model, releve: dict) -> float:
    return float(model.predict_proba(pd.DataFrame([releve])[FEATURES])[0, 1])


def test_qualite_minimale_au_seuil_choisi(model, trained_model):
    from maintai.data import load_data, split

    _, X_test, _, y_test = split(load_data(trained_model / "sensors.csv"))
    p = model.predict_proba(X_test)[:, 1]
    m = metriques(matrice_confusion(list(y_test), list(p), get_settings().threshold))
    assert m["rappel"] >= 0.85        # au plus 15 % des pannes ratées (ADR 009)
    assert m["precision"] >= 0.45     # au moins une alerte sur deux est une vraie panne, à peu près



@pytest.mark.parametrize("variable", FEATURES)
def test_plus_d_usure_ne_fait_jamais_baisser_le_risque(model, variable):
    modifie = {**NORMAL, variable: NORMAL[variable] + HAUSSES[variable]}
    assert proba(model, modifie) > proba(model, NORMAL)


def test_l_ordre_des_champs_ne_change_rien(model):
    inverse = dict(reversed(list(NORMAL.items())))
    assert proba(model, inverse) == pytest.approx(proba(model, NORMAL))


def test_une_machine_tres_usee_declenche_une_alerte(model):
    usee = {"temperature_c": 85, "vibration_mm_s": 9, "load_pct": 95, "runtime_hours": 19000}
    assert proba(model, usee) >= get_settings().threshold
~~~
La fiche du modèle passe les cinq contrôles. Ruff ne relève aucune erreur.

~~~
133 passed, 4 warnings in 27.59s
~~~

## 5. Décision

L’[ADR 009](009-seuil-par-le-cout.md) retient 0,15. Le rappel de 87,5 % et la précision de 50 % dépassent les minima de 85 % et 45 %.

## 6. Questions de compréhension

1. À exactitude égale, MaintAI identifie 119 pannes sur 136. Le coût baisse de 1 360 000 à 348 500 DH par rapport à la stratégie sans alerte.
2. À 0,50, les 58 pannes manquées et 28 fausses alertes coûtent 622 000 DH. Choisir 0,15 économise 273 500 DH.
3. La régression logistique additionne des effets linéaires sur le logit. Une forêt agrège les prédictions d’arbres dont les branches dépendent de combinaisons de variables. Elle exige une autre méthode d’attribution, par exemple TreeSHAP.
4. Les fonctions peuvent rester correctes tandis que les coefficients appris changent. Comparer les distributions, le découpage, le prétraitement et le seuil entre les deux entraînements, puis reproduire le cas qui échoue.

## 7. Livraison Git

Branche locale `tp10`, commit `93fc84a`, tag `v1.0.0`. Les contrôles ci-dessus sont locaux. Aucun dépôt distant associé à cette copie, donc aucune pull request, exécution GitHub Actions ou image GHCR vérifiée.

## 8. Point à approfondir

Combien de relevés récents faut-il pour confirmer que l’écart de 6 000 DH entre 0,10 et 0,15 se maintient sur un autre lot ?