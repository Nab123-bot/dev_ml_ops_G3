# Compte rendu · TP10 : MaintAI 1.0, mesuré, expliqué, documenté

**Groupe :** à renseigner  ·  **Membres :** à renseigner  ·  **Date des essais :** 24/12/2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP10.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `TP/TP10`)

Dernière ligne de `python -m pytest` avant d'écrire le moindre code :

La sortie initiale n'a pas été relevée. Le polycopié indique `27 failed, 106 passed` comme résultat attendu à ce stade.

## 2. Sprint 1 : mesurer, puis choisir le seuil par le coût

**Prédiction.** Avec une panne ratée à 10 000 DH et une fausse alerte à 1 500 DH, le seuil le moins cher sera-t-il plus haut ou plus bas que 0,3 ? Pourquoi ?

Le seuil devrait être plus bas que 0,3 : une panne ratée coûte environ 6,7 fois plus cher qu'une fausse alerte. Il est donc économiquement préférable de déclencher davantage d'alertes afin de réduire les faux négatifs.

Vos fonctions `matrice_confusion`, `metriques`, `cout`, `meilleur_seuil` et `seuil_theorique` :

Les cinq fonctions sont implémentées dans `maintai/evaluation.py` et validées par les 9 tests de `tests/test_evaluation.py`.

Sortie de `python -m maintai.evaluation` :

```text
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
```

| | Seuil 0,3 (avant) | Meilleur F1 | Le moins cher |
|---|---|---|---|
| seuil | 0,30 | 0,35 | 0,15 |
| rappel / précision | 0,750 / 0,622 | 0,721 / 0,649 | 0,875 / 0,500 |
| coût pour 1 000 relevés (DH) | 433 000 | 459 500 | 348 500 |

Pourquoi le seuil du meilleur F1 n'est-il pas le moins cher ?

Le F1 donne la même importance aux faux négatifs et aux faux positifs. Or, une panne ratée coûte 10 000 DH contre 1 500 DH pour une fausse alerte. Le seuil 0,15 accepte donc plus de fausses alertes pour éviter davantage de pannes et réduire le coût total.

## 3. Sprint 2 : expliquer le modèle

**Prédiction avant exécution.** Je m'attends à l'ordre vibration, température, charge, heures de fonctionnement. En multipliant les coefficients de la règle de génération par les écarts-types approximatifs des capteurs, on obtient respectivement 1,27, 0,80, 0,69 et 0,46 par écart-type.

Sortie de `python -m maintai.explain` :

```text
Coefficients : température 1,370, vibration 2,164, charge 1,248, heures 0,718
Permutation : température 0,171, vibration 0,519, charge 0,162, heures 0,055
Base : -3,728
Contributions : vibration +3,125, température +1,733, charge +1,313, heures +0,619
Logit : +3,062
Probabilité calculée : 0,9553. Probabilité du modèle : 0,9553.
```

L'ordre des variables (coefficients, puis permutation) est-il le même ? Est-il celui que vous attendiez en lisant `maintai/dataset.py` ?

Oui. Les deux méthodes classent les variables dans l'ordre prévu : vibration, température, charge, heures de fonctionnement.

Vos fonctions `importance_globale`, `contributions` et la route `/v1/explain` :

Voir [les fonctions](maintai/explain.py) et [la route API](maintai/api/main.py).

Un relevé de votre choix envoyé à `/v1/explain` (dans `/docs`), et ce que vous diriez au chef d'équipe en une phrase :

```json
{"temperature_c":72.5,"vibration_mm_s":6.1,"load_pct":85,"runtime_hours":15000}
```

« Le modèle estime un risque de panne de 95,53 % pour ce relevé. La vibration contribue le plus à cette alerte, puis la température. »

## 4. Sprint 3 : tester le comportement, documenter, livrer

Vos tests de `tests/test_comportement.py` :

Les [tests de comportement](tests/test_comportement.py) vérifient la qualité minimale, la hausse du risque pour chaque capteur, l'invariance à l'ordre des champs et le déclenchement d'une alerte pour une machine très usée.

Classez les fichiers de `tests/` par niveau (un fichier peut apparaître deux fois) :

| Niveau | Fichiers |
|---|---|
| données | `test_data.py` |
| modèle | `test_train.py`, `test_evaluation.py`, `test_comportement.py`, `test_explain.py`, `test_tracking.py`, `test_monitoring.py` |
| API | `test_api.py`, `test_explain_api.py`, `test_assistant_api.py`, `test_security.py`, `test_monitoring.py` |
| client et interface | `test_client.py`, `test_ui.py`, `test_cli.py` |
| RAG et LLM | `test_rag.py`, `test_llm.py`, `test_answer.py`, `test_securite_rag.py`, `test_assistant_api.py` |
| livraison | `test_package.py`, `test_docker.py`, `test_ci.py`, `test_model_card.py` |

La [fiche du modèle](docs/model_card.md) est remplie.

La suite complète a donné `133 passed, 3 warnings` avec une installation locale de MaintAI 1.0.0. La dernière exécution reproduite dans le terminal utilisateur a donné `131 passed, 2 failed`. Les deux échecs concernent les métadonnées du paquet et la déclaration de la commande `maintai-predict`.

Le tag `v1.0.0` et l'image publiée sur `ghcr.io` (lien) :

Publication en attente du dépôt Git de livraison.

## 5. Décision : l'ADR 009 « le seuil par le coût »

Le seuil 0,15 minimise le coût parmi les 19 seuils testés, soit 348 500 DH pour 1 000 relevés. Par rapport au seuil 0,30, les alertes passent de 164 à 238 et les pannes ratées de 34 à 17. Voir l'[ADR 009](docs/adr/009-seuil-par-le-cout.md).

## 6. Questions de compréhension

1. Le modèle a une exactitude de 0,864, exactement comme la méthode qui ne prédit jamais de panne. Est-il inutile ?
2. Un collègue propose le seuil 0,5 « parce que c'est le milieu ». Que lui répondez-vous, chiffres à l'appui ?
3. Pour ce modèle, base + contributions = logit. Pourquoi ce calcul exact ne marcherait-il pas tel quel pour une forêt aléatoire ?
4. Un test de comportement échoue après un nouvel entraînement, alors que tous les tests unitaires passent. Que s'est-il probablement passé ?

   **Réponses**

1. Le modèle détecte 119 des 136 pannes du jeu de test, tandis que la référence « jamais de panne » en détecte zéro. L'exactitude identique de 0,864 masque cette différence parce que les relevés sans panne sont majoritaires.
2. Au seuil 0,50, on rate 58 pannes et on déclenche 28 fausses alertes, soit 622 000 DH. Au seuil 0,15, on rate 17 pannes et on déclenche 119 fausses alertes, soit 348 500 DH. Le seuil 0,15 économise 273 500 DH pour 1 000 relevés selon les coûts retenus.
3. La régression logistique additionne un intercept et des termes coefficient × valeur standardisée. Une forêt combine des décisions d'arbres qui dépendent de seuils et d'interactions entre variables. Il faut donc une méthode d'explication adaptée, comme TreeSHAP.
4. Le nouvel entraînement a pu modifier les scores ou les décisions du modèle, par exemple après un changement de données ou de paramètres. Le test de comportement signale que le modèle appris ne respecte plus une propriété attendue, même si les fonctions testées isolément restent correctes.

## 7. Le rendu Git

Ce dossier de travail est hors d'un dépôt Git. La branche, les commits, la pull request, le résultat de la CI et le tag de livraison restent à renseigner depuis le dépôt de l'équipe.

## 8. Ce qui reste flou

Il reste à reproduire l'installation de MaintAI 1.0.0 dans le terminal de l'équipe et à confirmer les deux tests de packaging. Pour un usage en atelier, il reste aussi à valider la calibration et le coût du seuil sur des données réelles.
