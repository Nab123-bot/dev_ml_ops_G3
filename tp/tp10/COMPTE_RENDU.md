# Compte rendu · TP10 : MaintAI 1.0, mesuré, expliqué, documenté

**Groupe :** g3 ·  **Membres :** RIZQY NABILA·  **Date :** 24/12/2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP10.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `TP/TP10`)

Dernière ligne de `python -m pytest` avant d'écrire le moindre code :

```
27 failed, 106 passed
```

Ce résultat correspond au starter TP10 : les échecs portent sur les fonctions d'évaluation, d'explication et les tests de comportement/de la fiche du modèle.

## 2. Sprint 1 : mesurer, puis choisir le seuil par le coût

**Prédiction.** Avec une panne ratée à 10 000 DH et une fausse alerte à 1 500 DH, le seuil le moins cher sera-t-il plus haut ou plus bas que 0,3 ? Pourquoi ?

Plus bas que 0,30 : une panne ratée coûte 10 000 DH contre 1 500 DH pour une fausse alerte, donc il vaut mieux augmenter le rappel plutôt que viser uniquement l'équilibre des classifications. Le seuil théorique calculé est 0,130.

Vos fonctions `matrice_confusion`, `metriques`, `cout`, `meilleur_seuil` et `seuil_theorique` :

```python
def matrice_confusion(y_vrai, proba, seuil):
    vp = fp = fn = vn = 0
    for vrai, probabilite in zip(y_vrai, proba):
        alerte = probabilite >= seuil
        if alerte and vrai == 1:
            vp += 1
        elif alerte:
            fp += 1
        elif vrai == 1:
            fn += 1
        else:
            vn += 1
    return {"vp": vp, "fp": fp, "fn": fn, "vn": vn}


def metriques(m):
    rappel = m["vp"] / (m["vp"] + m["fn"]) if m["vp"] + m["fn"] else 0.0
    precision = m["vp"] / (m["vp"] + m["fp"]) if m["vp"] + m["fp"] else 0.0
    f1 = 2 * rappel * precision / (rappel + precision) if rappel + precision else 0.0
    return {
        "rappel": round(rappel, 3),
        "precision": round(precision, 3),
        "f1": round(f1, 3),
    }


def cout(m, cout_panne, cout_alerte):
    return m["fn"] * cout_panne + m["fp"] * cout_alerte


def meilleur_seuil(lignes):
    return min(lignes, key=lambda ligne: (ligne["cout"], -ligne["seuil"]))


def seuil_theorique(cout_panne, cout_alerte):
    return cout_alerte / (cout_alerte + cout_panne)
```

Sortie de `python -m maintai.evaluation` :

```text
0.15 : VP=119, FP=119, FN=17, VN=745, rappel=0.875, précision=0.500, F1=0.636, coût=348500 DH
0.30 : VP=102, FP=62, FN=34, VN=802, rappel=0.750, précision=0.622, F1=0.680, coût=433000 DH
0.35 : VP=98, FP=53, FN=38, VN=811, rappel=0.721, précision=0.649, F1=0.683, coût=459500 DH
Seuil théorique : 0.130 ; seuil mesuré le moins cher : 0.15
```

| | Seuil 0,3 (avant) | Meilleur F1 | Le moins cher |
|---|---|---|---|
| seuil | 0,30 | 0,35 | 0,15 |
| rappel / précision | 0,750 / 0,622 | 0,721 / 0,649 | 0,875 / 0,500 |
| coût pour 1 000 relevés (DH) | 433 000 | 459 500 | 348 500 |

Pourquoi le seuil du meilleur F1 n'est-il pas le moins cher ?

Le meilleur F1 maximise un équilibre entre rappel et précision sans donner de prix aux erreurs. Ici, une panne ratée est beaucoup plus coûteuse qu'une fausse alerte : il faut donc un seuil plus bas que celui du meilleur F1.

## 3. Sprint 2 : expliquer le modèle

Sortie de `python -m maintai.explain` :

```text
Coefficients : temperature_c=1.370, vibration_mm_s=2.164, load_pct=1.248, runtime_hours=0.718
Permutation : temperature_c=0.171, vibration_mm_s=0.519, load_pct=0.162, runtime_hours=0.055
Relevé : 72,5 °C, 6,1 mm/s, 85 %, 15 000 h
base=-3.728 ; contributions vibration=+3.125, temperature=+1.733, charge=+1.313, heures=+0.619
logit=+3.062 ; probabilité=0.9553
```

L'ordre des variables (coefficients, puis permutation) est-il le même ? Est-il celui que vous attendiez en lisant `maintai/dataset.py` ?

Dans les deux méthodes, vibration_mm_s arrive en tête, puis temperature_c. L'ordre des deux autres variables reste cohérent : load_pct devant runtime_hours pour les coefficients comme pour la permutation. Cet ordre correspond à la règle du jeu de données, où vibration contribue fortement au risque.

Vos fonctions `importance_globale`, `contributions` et la route `/v1/explain` :

```python
def importance_globale(model):
    coefficients = model.named_steps["clf"].coef_[0]
    return {
        feature: round(float(coefficient), 3)
        for feature, coefficient in zip(FEATURES, coefficients)
    }


def contributions(model, releve):
    standardized = model.named_steps["scale"].transform(
        pd.DataFrame([releve])[FEATURES]
    )[0]
    coefficients = model.named_steps["clf"].coef_[0]
    values = {
        feature: float(coefficient * value)
        for feature, coefficient, value in zip(FEATURES, coefficients, standardized)
    }
    values = dict(sorted(values.items(), key=lambda item: abs(item[1]), reverse=True))
    base = float(model.named_steps["clf"].intercept_[0])
    logit = base + sum(values.values())
    probability = 1 / (1 + math.exp(-logit))
    return {
        "base": round(base, 3),
        "contributions": {feature: round(value, 3) for feature, value in values.items()},
        "logit": round(logit, 3),
        "probabilite": round(probability, 4),
    }


@router.post("/explain", response_model=ExplicationOut)
def explain(reading: SensorReading) -> ExplicationOut:
    predictor = state.get("predictor")
    if predictor is None:
        raise HTTPException(status_code=503, detail="Modèle non chargé")
    return ExplicationOut(**contributions(predictor.model, reading.model_dump()))
```

Un relevé de votre choix envoyé à `/v1/explain` (dans `/docs`), et ce que vous diriez au chef d'équipe en une phrase :

```json
{"probabilite":0.9553,"base":-3.728,"contributions":{"vibration_mm_s":3.125,"temperature_c":1.733,"load_pct":1.313,"runtime_hours":0.619},"logit":3.062}
```

Je dirais au chef d'équipe : « Cette machine présente une alerte très élevée principalement à cause de sa vibration, puis de sa température ; il faut la faire inspecter, sans considérer ces contributions comme la cause physique certifiée. »

## 4. Sprint 3 : tester le comportement, documenter, livrer

Vos tests de `tests/test_comportement.py` :

```python
@pytest.mark.parametrize("variable", FEATURES)
def test_plus_d_usure_ne_fait_jamais_baisser_le_risque(model, variable):
    releve_augmente = dict(NORMAL)
    releve_augmente[variable] += HAUSSES[variable]
    assert proba(model, releve_augmente) > proba(model, NORMAL)


def test_l_ordre_des_champs_ne_change_rien(model):
    normal_inverse = dict(reversed(list(NORMAL.items())))
    assert proba(model, normal_inverse) == pytest.approx(proba(model, NORMAL))


def test_une_machine_tres_usee_declenche_une_alerte(model):
    machine_usee = {
        "temperature_c": 85.0,
        "vibration_mm_s": 9.0,
        "load_pct": 95.0,
        "runtime_hours": 19000,
    }
    assert proba(model, machine_usee) >= get_settings().threshold
```

Classez les fichiers de `tests/` par niveau (un fichier peut apparaître deux fois) :

| Niveau | Fichiers |
|---|---|
| données (colonnes attendues, fichier refusé, découpage stratifié) | test_data.py |
| modèle (meilleur que la baseline, qualité minimale, direction, invariance, explications) | test_evaluation.py, test_train.py, test_comportement.py, test_explain.py |
| API (une requête HTTP, son code et sa réponse : 200, 401, 403, 422, 503) | test_api.py, test_assistant_api.py, test_explain_api.py, test_security.py |
| client et interface (le client Python, l'application Streamlit) | test_client.py, test_cli.py, test_ui.py |
| RAG et LLM (recherche, réponses citées, injections, avec un faux LLM) | test_answer.py, test_rag.py, test_securite_rag.py, test_llm.py |
| livraison (paquet, Docker, CI, fiche du modèle) | test_package.py, test_docker.py, test_ci.py, test_model_card.py |

La fiche `docs/model_card.md` est remplie (`tests/test_model_card.py` passe) : oui.

Le tag `v1.0.0` et l'image publiée sur `ghcr.io` n'ont pas pu être créés dans ce compte rendu local, car le répertoire fourni n'était pas initialisé comme dépôt Git. Les artefacts du modèle sont prêts pour la livraison. Le tag attendu est `v1.0.0` et l'image attendue suit le format `ghcr.io/<compte>/maintai:v1.0.0`.

## 5. Décision : l'ADR 009 « le seuil par le coût »

Le document [ADR 009](/Users/macbookair/Desktop/maintai-starter-tp10/docs/adr/009-seuil-par-le-cout.md) est créé.

Les coûts retenus sont 10 000 DH pour une panne ratée et 1 500 DH pour une fausse alerte. Le seuil choisi est 0,15. Sur 1 000 relevés du jeu de test, ce seuil entraîne 119 faux positifs, 119 vrais positifs, 17 faux négatifs et 745 vrais négatifs, pour un coût de 348 500 DH. Il améliore le rappel, mais augmente le nombre d'inspections liées aux fausses alertes : une alerte sur deux est approximativement une vraie panne.

## 6. Questions de compréhension

1. Le modèle a une exactitude de 0,864, exactement comme la méthode qui ne prédit jamais de panne. Est-il inutile ?
   
   Non. Dans les données, l'exactitude est trompeuse : 86,4 % des relevés sont sains. La baseline obtient la même exactitude en ne détectant aucune panne, avec un rappel de 0. MaintAI atteint un rappel de 0,875 au seuil 0,15 et identifie réellement une grande partie des pannes.

2. Un collègue propose le seuil 0,5 « parce que c'est le milieu ». Que lui répondez-vous, chiffres à l'appui ?
   
   0,5 n'est pas le seuil optimal pour ces coûts. Au seuil 0,50, le rappel tombe à 0,574 et 58 pannes sont ratées. Le coût atteint 622 000 DH pour 1 000 relevés. Le seuil 0,15 garde 119 vraies alertes sur 136 pannes, ratant 17 pannes, pour 348 500 DH.

3. Pour ce modèle, base + contributions = logit. Pourquoi ce calcul exact ne marcherait-il pas tel quel pour une forêt aléatoire ?
   
   Une régression logistique additionne directement un intercept et des effets linéaires sur des variables standardisées. Une forêt aléatoire combine les résultats de nombreux arbres par partition, majorité ou moyenne de feuilles ; elle n'a ni coefficients globaux ni une somme additive comparable sur l'échelle du logit.

4. Un test de comportement échoue après un nouvel entraînement, alors que tous les tests unitaires passent. Que s'est-il probablement passé ?
   
   Le nouvel entraînement a probablement changé les données, les coefficients ou les seuils malgré un code qui reste correct. Les tests unitaires vérifient surtout les fonctions isolément ; les tests de comportement vérifient les propriétés attendues du modèle entier et peuvent détecter une dérive ou un seuil incompatible.

## 7. Le rendu Git

Branche, commits, lien de la pull request, état de la CI (verte ?), tag :
   
Le dépôt fourni n'était pas un dépôt Git lors de la réalisation, donc aucune branche `tp10`, aucun commit, aucune pull request, aucun état de CI et aucun tag n'ont pu être produits. Dans un dépôt Git configuré, il faut committer les changements, ouvrir une pull request `tp10 -> main`, obtenir une CI verte, puis créer et pousser `git tag v1.0.0`.

## 8. Ce qui reste flou

Avant la soutenance, il reste à vérifier les étapes GitHub du tag et de la publication GHCR, à préciser les noms exacts des membres du groupe, à confirmer les résultats sur une copie propre du dépôt et à répéter la démonstration en 8 minutes. Il reste également à relancer le modèle dans l'environnement propre exigé par Docker Compose.
