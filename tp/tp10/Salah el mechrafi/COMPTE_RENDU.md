# Compte rendu · TP10 : MaintAI 1.0, mesuré, expliqué, documenté

**Groupe :** G3  ·  **Membres :** Salah Eddine Elmechrafi  ·  **Date :** 24/12/2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP10.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `TP/TP10`)

Dernière ligne de `python -m pytest` avant d'écrire le moindre code (après `python -m maintai.dataset` et
`python -m maintai.train`, le `ci.yml` du TP10 à la racine du dépôt) :

```
27 failed, 106 passed, 4 warnings in 50.91s
```

Les 27 échecs : 9 dans `test_evaluation.py`, 7 dans `test_explain.py` et `test_explain_api.py`, 11 dans
`test_comportement.py` et `test_model_card.py`. (Sans le `ci.yml` à la racine, on obtient 32 échecs : les 5
tests de `test_ci.py` en plus.)

## 2. Sprint 1 : mesurer, puis choisir le seuil par le coût

**Prédiction.** Avec une panne ratée à 10 000 DH et une fausse alerte à 1 500 DH, le seuil le moins cher sera-t-il plus haut ou plus bas que 0,3 ? Pourquoi ?

Plus **bas** que 0,3. Une panne ratée coûte environ 6,7 fois une fausse alerte : il vaut mieux alerter plus
souvent, quitte à avoir des fausses alertes, pour rater moins de pannes. Si les probabilités étaient justes,
alerter vaut la peine dès que p × 10 000 > (1 − p) × 1 500, soit p > 1 500 / 11 500 ≈ 0,13. Je m'attends à un
seuil mesuré autour de 0,10 à 0,15.

Vos fonctions `matrice_confusion`, `metriques`, `cout`, `meilleur_seuil` et `seuil_theorique` :

```python
def matrice_confusion(y_vrai, proba, seuil: float) -> dict:
    m = {"vp": 0, "fp": 0, "fn": 0, "vn": 0}
    for y, p in zip(y_vrai, proba):
        alerte = p >= seuil
        if alerte and y == 1:
            m["vp"] += 1
        elif alerte:
            m["fp"] += 1
        elif y == 1:
            m["fn"] += 1
        else:
            m["vn"] += 1
    return m


def metriques(m: dict) -> dict:
    vp, fp, fn = m["vp"], m["fp"], m["fn"]
    rappel = vp / (vp + fn) if vp + fn else 0.0
    precision = vp / (vp + fp) if vp + fp else 0.0
    f1 = 2 * rappel * precision / (rappel + precision) if rappel + precision else 0.0
    return {"rappel": round(rappel, 3), "precision": round(precision, 3), "f1": round(f1, 3)}


def cout(m: dict, cout_panne: float, cout_alerte: float) -> float:
    return m["fn"] * cout_panne + m["fp"] * cout_alerte


def meilleur_seuil(lignes: list[dict]) -> dict:
    # d'abord le coût le plus bas ; à coût égal, le seuil le plus haut (d'où le signe moins)
    return min(lignes, key=lambda ligne: (ligne["cout"], -ligne["seuil"]))


def seuil_theorique(cout_panne: float, cout_alerte: float) -> float:
    # p × cout_panne > (1 - p) × cout_alerte  <=>  p > cout_alerte / (cout_alerte + cout_panne)
    return cout_alerte / (cout_alerte + cout_panne)
```

`python -m pytest tests/test_evaluation.py` : 9 passed.

Sortie de `python -m maintai.evaluation` :

```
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
```

| | Seuil 0,3 (avant) | Meilleur F1 | Le moins cher |
|---|---|---|---|
| seuil | 0,30 | 0,35 | 0,15 |
| rappel / précision | 0,750 / 0,622 | 0,721 / 0,649 | 0,875 / 0,500 |
| coût pour 1 000 relevés (DH) | 433 000 | 459 500 | 348 500 |

Le seuil 0,15 est maintenant la valeur par défaut de `MAINTAI_THRESHOLD` dans `maintai/config.py` ; après
`python -m maintai.train` donne rappel 0,875, précision 0,500 et exactitude 0,864 au seuil 0,15 (baseline :
exactitude 0,864, rappel 0). Note : j'ai écrit les tests de comportement avant de finir le sprint 1, donc mes
comptes intermédiaires ne sont pas exactement ceux du polycopié (17 failed puis 10 failed) ; le compte final
est le même (133 passed).

Pourquoi le seuil du meilleur F1 n'est-il pas le moins cher ?

Le F1 est la moyenne harmonique du rappel et de la précision : il traite une panne ratée et une fausse alerte
comme deux erreurs de même poids. Pour l'atelier, une panne ratée (10 000 DH) coûte presque sept fois une
fausse alerte (1 500 DH). Le seuil du meilleur F1 (0,35) rate 38 pannes pour économiser des fausses alertes :
38 × 10 000 + 53 × 1 500 = 459 500 DH. À 0,15, on accepte 66 fausses alertes de plus (+99 000 DH) mais on
rate 21 pannes de moins (−210 000 DH), soit 111 000 DH d'économie. Le seuil mesuré (0,15) est proche du seuil
théorique (0,13) : les probabilités du modèle sont à peu près calibrées.

## 3. Sprint 2 : expliquer le modèle

**Prédiction** (écrite avant d'exécuter, en lisant `maintai/dataset.py`). La règle est
`0,08 × (température − 60) + 0,6 × (vibration − 3) + 0,03 × (charge − 60) + 0,00008 × (heures − 10 000)`.
Ce qui compte sur des variables standardisées, c'est le poids multiplié par l'écart-type de la variable :
vibration 0,6 × 2,12 (gamma forme 2, échelle 1,5) ≈ 1,27 ; température 0,08 × 10 = 0,80 ; charge
0,03 × 23,1 (uniforme 20 à 100) ≈ 0,69 ; heures 0,00008 × 5 774 (uniforme 0 à 20 000) ≈ 0,46.
Ordre attendu : **vibration, température, charge, heures**, avec la température et la charge assez proches.

Sortie de `python -m maintai.explain` :

```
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
```

L'ordre des variables (coefficients, puis permutation) est-il le même ? Est-il celui que vous attendiez en lisant `maintai/dataset.py` ?

Oui, le même ordre par les deux méthodes : vibration (2,164 ; 0,519), température (1,370 ; 0,171), charge
(1,248 ; 0,162), heures (0,718 ; 0,055). C'est l'ordre prédit. Les coefficients sont environ 1,7 fois plus
grands que mes calculs, car le bruit (écart-type 1) et le seuil de 2,2 rendent la frontière plus raide sur
l'échelle du logit, mais les rapports entre variables sont conservés (vibration / heures ≈ 3 dans les deux
cas). La permutation creuse davantage les écarts : sans la vibration, l'AP chute de 0,52 ; sans les heures,
de seulement 0,055.

Vos fonctions `importance_globale`, `contributions` et la route `/v1/explain` :

```python
def importance_globale(model) -> dict:
    clf = model.named_steps["clf"]
    return {f: round(float(c), 3) for f, c in zip(FEATURES, clf.coef_[0])}


def contributions(model, releve: dict) -> dict:
    clf = model.named_steps["clf"]
    z = model.named_steps["scale"].transform(pd.DataFrame([releve])[FEATURES])[0]
    brutes = {f: float(c) * float(v) for f, c, v in zip(FEATURES, clf.coef_[0], z)}
    base = float(clf.intercept_[0])
    logit = base + sum(brutes.values())
    probabilite = 1 / (1 + math.exp(-logit))
    triees = dict(sorted(brutes.items(), key=lambda kv: abs(kv[1]), reverse=True))
    return {
        "base": round(base, 3),
        "contributions": {f: round(v, 3) for f, v in triees.items()},
        "logit": round(logit, 3),
        "probabilite": round(probabilite, 4),
    }


@router.post("/explain", response_model=ExplicationOut)
def explain(reading: SensorReading) -> ExplicationOut:
    """TP10 : la probabilité, et ce que chaque variable y a contribué."""
    predictor = state.get("predictor")
    if predictor is None:
        raise HTTPException(
            status_code=503,
            detail="Modèle non chargé : lancez python -m maintai.train puis redémarrez l'API",
        )
    e = contributions(predictor.model, reading.model_dump())
    return ExplicationOut(probabilite=e["probabilite"], base=e["base"], contributions=e["contributions"])
```

Les contributions sont calculées sans arrondi puis arrondies à la fin, pour que le logit et la probabilité
soient exacts. Après le sprint 2, `tests/test_explain.py` et `tests/test_explain_api.py` passent (10 tests) ;
il ne restait que la fiche du modèle (4 tests).

Un relevé de votre choix envoyé à `/v1/explain` (dans `/docs`), et ce que vous diriez au chef d'équipe en une phrase :

Une machine récente et peu chargée, mais qui vibre : 66 °C, 5,2 mm/s, 55 %, 4 000 h.

```
POST /v1/predict  -> {"failure_probability": 0.154, "alert": true, "threshold": 0.15, "model_version": "2026-12-24T10:26:34Z"}
POST /v1/explain  -> {
  "probabilite": 0.154,
  "base": -3.728,
  "contributions": {
    "vibration_mm_s": 2.214,
    "temperature_c": 0.842,
    "runtime_hours": -0.746,
    "load_pct": -0.286
  }
}
```

Vérification : −3,728 + 2,214 + 0,842 − 0,746 − 0,286 = −1,704, et 1 / (1 + e^1,704) = 0,154, la même
probabilité que `/v1/predict`.

Au chef d'équipe : « Cette machine est signalée presque uniquement à cause de sa vibration (5,2 mm/s), un peu
aidée par la température ; son âge et sa charge faibles jouent au contraire en sa faveur, donc l'alerte est
limite (0,154 pour un seuil de 0,15) : faites contrôler l'équilibrage et les roulements à la prochaine
tournée, sans arrêt d'urgence. »

## 4. Sprint 3 : tester le comportement, documenter, livrer

Vos tests de `tests/test_comportement.py` :

```python
@pytest.mark.parametrize("variable", FEATURES)
def test_plus_d_usure_ne_fait_jamais_baisser_le_risque(model, variable):
    # Partir de NORMAL, augmenter seulement `variable` de HAUSSES[variable] : la probabilité doit monter.
    plus_use = {**NORMAL, variable: NORMAL[variable] + HAUSSES[variable]}
    assert proba(model, plus_use) > proba(model, NORMAL)


def test_l_ordre_des_champs_ne_change_rien(model):
    # Le même relevé, avec ses champs dans l'ordre inverse : la même probabilité (pytest.approx).
    inverse = dict(reversed(list(NORMAL.items())))
    assert list(inverse) != list(NORMAL)
    assert proba(model, inverse) == pytest.approx(proba(model, NORMAL))


def test_une_machine_tres_usee_declenche_une_alerte(model):
    # 85 °C, 9 mm/s, 95 % de charge, 19 000 h : la probabilité doit atteindre le seuil de get_settings().
    use = {"temperature_c": 85.0, "vibration_mm_s": 9.0, "load_pct": 95.0, "runtime_hours": 19000}
    assert proba(model, use) >= get_settings().threshold
```

Remarque : `proba()` passe par `pd.DataFrame([releve])[FEATURES]`, qui remet les colonnes dans l'ordre du
contrat ; le test d'invariance vérifie justement que cette remise en ordre existe, et qu'elle ne disparaîtra pas
lors d'un changement de code.

Classez les fichiers de `tests/` par niveau (un fichier peut apparaître deux fois) :

| Niveau | Fichiers |
|---|---|
| données (colonnes attendues, fichier refusé, découpage stratifié) | `test_data.py` (3), `test_monitoring.py` (6 : dérive et journal des prédictions) |
| modèle (meilleur que la baseline, qualité minimale, direction, invariance, explications) | `test_train.py` (3), `test_tracking.py` (5), `test_evaluation.py` (9), `test_explain.py` (6), `test_comportement.py` (7 avec la paramétrisation) |
| API (une requête HTTP, son code et sa réponse : 200, 401, 403, 422, 503) | `test_api.py` (7), `test_security.py` (5), `test_assistant_api.py` (9), `test_explain_api.py` (4) |
| client et interface (le client Python, l'application Streamlit) | `test_client.py` (3), `test_ui.py` (3), `test_cli.py` (2) |
| RAG et LLM (recherche, réponses citées, injections, avec un faux LLM) | `test_rag.py` (13), `test_answer.py` (8), `test_llm.py` (8), `test_securite_rag.py` (10) ; aussi `test_assistant_api.py` côté API |
| livraison (paquet, Docker, CI, fiche du modèle) | `test_package.py` (2), `test_docker.py` (6), `test_ci.py` (6), `test_model_card.py` (5) |

Total, en comptant chaque cas paramétré : données 9, modèle 30, API 26, client et interface 8, RAG et LLM 41, livraison 19, soit 133 tests.

La fiche `docs/model_card.md` est remplie (`tests/test_model_card.py` passe) : **oui** (5 passed). Version
1.0.0 dans `maintai/__init__.py` et dans la fiche, `pip install -e .` relancé (`maintai 1.0.0` installé).

Résultat final, dans le dépôt (`TP/TP10`, `ci.yml` du TP10 à la racine) :

```
ruff check maintai tests ui   ->  All checks passed!
python -m pytest              ->  133 passed, 4 warnings in 56.40s
```

Le tag `v1.0.0` et l'image publiée sur `ghcr.io` (lien) :

À compléter après le push : `ghcr.io/<compte>/maintai:v1.0.0` (publiée par le job `image` de la CI sur le tag).

## 5. Décision : l'ADR 009 « le seuil par le coût »

Voir `docs/adr/009-seuil-par-le-cout.md`. En résumé :

- **Coûts retenus** : panne ratée 10 000 DH, fausse alerte 1 500 DH.
- **Seuil choisi** : 0,15 (le moins cher des 19 seuils mesurés ; théorique 0,13).
- **Ce qu'il coûte** : 348 500 DH pour 1 000 relevés (17 × 10 000 + 119 × 1 500), contre 433 000 DH à 0,30
  et 459 500 DH au meilleur F1 (0,35) : −84 500 DH (−19,5 %) par rapport à l'ancien seuil.
- **Pour l'atelier**, sur 1 000 relevés : 238 alertes au lieu de 164 ; 17 pannes encore ratées au lieu de 34
  (deux fois moins) ; en échange, 119 fausses alertes au lieu de 62 (une alerte sur deux est fausse).
- **Garde-fou dans la CI** : rappel ≥ 0,85 et précision ≥ 0,45 au seuil choisi (`test_qualite_minimale_au_seuil_choisi`).

## 6. Questions de compréhension

1. **Le modèle a une exactitude de 0,864, exactement comme la méthode qui ne prédit jamais de panne. Est-il inutile ?**
   Non. Les pannes ne font que 13,6 % des relevés : « jamais de panne » obtient 0,864 d'exactitude avec un
   rappel de 0 (il rate les 136 pannes, 1 360 000 DH pour 1 000 relevés). Au seuil 0,15, le modèle a la même
   exactitude mais voit 119 pannes sur 136 (rappel 0,875) pour 348 500 DH ; son AUC (0,944) et son AP (0,76,
   contre 0,136 pour un modèle au hasard) montrent qu'il sépare bien les pannes. L'exactitude ne mesure pas
   ce qui compte quand la classe utile est rare.

2. **Un collègue propose le seuil 0,5 « parce que c'est le milieu ». Que lui répondez-vous, chiffres à l'appui ?**
   0,5 n'est le bon seuil que si les deux erreurs coûtent pareil. À 0,5, le modèle rate 58 pannes sur 136
   (rappel 0,574) et coûte 58 × 10 000 + 28 × 1 500 = 622 000 DH pour 1 000 relevés, contre 348 500 DH à 0,15 :
   273 500 DH de plus, pour 132 alertes en moins. Comme une panne ratée coûte 6,7 fois une fausse alerte, le
   seuil rentable est vers 1 500 / 11 500 ≈ 0,13 ; la mesure donne 0,15.

3. **Pour ce modèle, base + contributions = logit. Pourquoi ce calcul exact ne marcherait-il pas tel quel pour une forêt aléatoire ?**
   La régression logistique est additive sur l'échelle du logit : logit = intercept + Σ coefᵢ × zᵢ, donc la
   contribution de chaque variable se lit directement et ne dépend pas des autres. Une forêt aléatoire n'a ni
   coefficients ni intercept : elle découpe l'espace en règles imbriquées (si vibration > 5 et charge > 80…),
   avec des interactions entre variables. L'effet d'une variable dépend alors des valeurs des autres, et il faut
   estimer les valeurs SHAP en moyennant sur des coalitions de variables (TreeSHAP, KernelSHAP) ou approcher
   localement avec LIME ; ce n'est plus « coefficient × valeur standardisée ».

4. **Un test de comportement échoue après un nouvel entraînement, alors que tous les tests unitaires passent. Que s'est-il probablement passé ?**
   Le code est correct, mais le modèle appris a changé : de nouvelles données (dérive, autre version du jeu,
   autre graine), des étiquettes erronées, un autre hyperparamètre (par exemple une régularisation `C` plus
   forte qui écrase un coefficient), ou des colonnes mélangées à l'entraînement. Le modèle peut alors donner un
   coefficient négatif à une variable (plus de vibration → moins de risque) ou passer sous la qualité minimale
   au seuil choisi. Les tests unitaires vérifient le code ; les tests de comportement vérifient ce que le modèle
   a appris, c'est pour cela qu'ils bloquent la livraison dans la CI.

## 7. Le rendu Git

- Branche : `tp10`, à partir de `main`.
- Commits : le starter (« TP10 : starter »), puis le travail des sprints 1 à 3 (évaluation et seuil 0,15 ;
  explications et `/v1/explain` ; tests de comportement, fiche du modèle, ADR 009, version 1.0.0).
- Pull request `tp10 → main` : à compléter (lien).
- CI : en local, `ruff check` sans erreur et `133 passed` dans la structure du dépôt ; état sur GitHub à
  compléter après le push.
- Tag : `v1.0.0`, après la fusion.

## 8. Ce qui reste flou

- La calibration : le seuil mesuré (0,15) est proche du seuil théorique (0,13), mais je ne sais pas encore
  vérifier proprement que les probabilités sont bien calibrées (courbe de calibration, score de Brier).
- Les coûts de 10 000 et 1 500 DH sont donnés ; sur un vrai projet, il faudrait les estimer avec l'atelier, et
  le seuil change dès qu'ils changent.
- Comment présenter les valeurs SHAP au chef d'équipe sans qu'il les prenne pour la cause physique de la panne.
