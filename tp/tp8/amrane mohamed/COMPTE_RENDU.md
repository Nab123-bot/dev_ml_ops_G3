# Compte rendu · TP8, partie 1 : un LLM dans MaintAI et la recherche par le sens

**Groupe :** à renseigner · **Membres :** à renseigner · **Date :** 10/12/2026

## 1. Mise en place (dans `TP/TP8`)

Sortie de `ollama list` :

```text
NAME                    ID              SIZE
qwen3-embedding:0.6b    ac6da0dfba84    639 MB
qwen2.5:1.5b            65ec06548149    986 MB
```

Le premier lancement de `pytest` fourni a été interrompu pendant le nettoyage (`KeyboardInterrupt`) et ne permet donc pas de donner honnêtement une dernière ligne initiale. Après implémentation et correction des répertoires temporaires Windows, la suite complète donne :

```text
73 passed, 4 warnings in 42.54s
```

Les avertissements viennent de dépendances tierces (Starlette, SQLAlchemy et MLflow) et ne provoquent aucun échec.

## 2. Sprint 1 : du message du technicien à un incident vérifié

**Prédiction.** Aucune prédiction n'a été consignée avant l'exécution ; il serait incorrect d'en inventer une après avoir observé les résultats. L'attente théorique était toutefois que le schéma imposé augmente nettement le nombre de réponses syntaxiquement valides.

Classe `Incident` et fonction `extraire_incident` :

```python
class Incident(BaseModel):
    machine: str
    symptome: Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
    urgence: int = Field(ge=1, le=3)
    temperature_c: float | None = Field(default=None, ge=-20, le=150)


def extraire_incident(message: str, llm: LLM) -> Incident:
    consigne = (
        "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
        f"avec les champs machine, symptome, urgence (1 à 3), temperature_c.\n\n{message}"
    )
    for _ in range(2):
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)
        except ValidationError as erreur:
            consigne += (
                "\n\nRéponse invalide. Corrige le JSON en respectant exactement le schéma. "
                f"Erreur de validation :\n{erreur}"
            )
    raise ValueError("Le LLM n'a pas produit de JSON valide")
```

Deux appels réels à `qwen2.5:1.5b` avec le schéma imposé :

```text
Message : la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin
Réponse : {"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}
Durée : 6,17 s

Message : Le convoyeur C2 fait un bruit anormal depuis dix minutes
Réponse : {"machine": "C2", "symptome": "bruit", "urgence": 2, "temperature_c": null}
Durée : 6,65 s
```

Un incident valide mais incomplet a été obtenu pour le premier message. Le JSON respecte le schéma, mais il ne conserve que `vibration` alors que le technicien signale aussi une surchauffe à 85 °C. Le schéma garantit la forme et les bornes, pas la fidélité sémantique.

## 3. Sprint 2 : chercher par le sens

**Prédiction.** Aucune prédiction n'a été écrite avant les mesures. L'hypothèse théorique était que 30 mots donneraient un meilleur `hit@1`, tandis que 150 mots conserveraient davantage de contexte et favoriseraient le `hit@3`. Les résultats ont contredit la première partie : 150 mots obtient aussi le meilleur `hit@1`.

Fonctions `decouper` et `chercher` :

```python
def decouper(texte: str, taille: int = 60, chevauchement: int = 15) -> list[str]:
    if not 0 <= chevauchement < taille:
        raise ValueError("Il faut 0 <= chevauchement < taille")
    mots = texte.split()
    if not mots:
        return []
    pas = taille - chevauchement
    dernier_debut_exclus = max(1, len(mots) - chevauchement)
    return [" ".join(mots[d:d + taille]) for d in range(0, dernier_debut_exclus, pas)]


def chercher(question: str, index: Index, embed: Embedder, k: int = 3) -> list[dict]:
    if k < 0:
        raise ValueError("k doit être positif ou nul")
    if not index.morceaux or k == 0:
        return []
    vecteur_question = normaliser(embed([question]))[0]
    scores = index.vecteurs @ vecteur_question
    meilleurs = np.argsort(scores)[::-1][:k]
    return [
        {"source": index.morceaux[i]["source"], "texte": index.morceaux[i]["texte"],
         "score": round(float(scores[i]), 3)}
        for i in meilleurs
    ]
```

Mesures avec `qwen3-embedding:0.6b` :

```text
30 mots, chevauchement 10 : 118 morceaux, index construit en 10 s
hit@3 = 0.73 (11/15 questions)
hit@1 = 0.53 (8/15 questions)

60 mots, chevauchement 15 : 55 morceaux, index construit en 192 s (premier chargement)
hit@3 = 0.87 (13/15 questions)
hit@1 = 0.60 (9/15 questions)

150 mots, chevauchement 30 : 22 morceaux, index construit en 1 s (modèle déjà chargé)
hit@3 = 0.87 (13/15 questions)
hit@1 = 0.67 (10/15 questions)
```

| Taille, chevauchement | Morceaux | Durée de l'index | hit@1 | hit@3 |
|---|---:|---:|---:|---:|
| 30, 10 | 118 | 10 s | 0,53 | 0,73 |
| 60, 15 | 55 | 192 s* | 0,60 | 0,87 |
| 150, 30 | 22 | 1 s | **0,67** | **0,87** |

\* Les 192 s incluent vraisemblablement le premier chargement du modèle. Les durées ne constituent donc pas un benchmark strictement comparable.

Question ratée avec 150 mots : « Où faut-il jeter les chiffons pleins d'huile ? ». Le premier résultat est `manuel_atelier.md` (score 0,435), qui parle des poubelles et des huiles usagées sans donner la consigne exacte sur les chiffons. Les termes proches rendent ce passage sémantiquement plausible, mais incorrect.

## 4. Décision : ADR 007 « taille des morceaux »

La décision est documentée dans [`docs/adr/007-taille-des-morceaux.md`](docs/adr/007-taille-des-morceaux.md). La configuration retenue est 150 mots avec un chevauchement de 30 mots.

## 5. Questions de compréhension

1. `extraire_incident` reçoit le LLM en paramètre pour permettre l'injection d'un faux LLM déterministe dans les tests. Sinon, la CI devrait joindre Ollama, télécharger un modèle volumineux et accepter des réponses variables ; elle serait lente et fragile.

2. Non. Le test prouve uniquement que la fonction renvoie l'erreur au faux LLM puis accepte sa deuxième réponse. Il ne prouve pas que le vrai modèle comprendra et corrigera toujours son erreur.

3. Les vecteurs ne sont comparables que dans l'espace appris par le même modèle. Avec deux modèles, les axes n'ont pas la même signification (et parfois pas la même dimension), donc le produit scalaire ne mesure plus une similarité valide.

4. Un score de 0,40 n'est pas bon ou mauvais de façon absolue. Il faut le comparer aux autres résultats de la requête et mesurer la qualité sur un jeu annoté. Ici, un score de 0,435 a produit un mauvais premier résultat.

## 6. Le rendu Git

**Branche :** à renseigner · **Commits :** à renseigner · **Pull request :** à renseigner · **CI :** à renseigner après le push.

Validation locale : `73 passed, 4 warnings`.

## 7. Ce qui reste flou

- Il faudrait séparer le temps de chargement initial du modèle du temps de calcul des embeddings.
- Pydantic garantit la structure, pas l'exactitude factuelle ni la conservation de plusieurs symptômes.
- Quinze questions constituent un petit jeu d'évaluation ; le choix devra être revérifié sur davantage de cas.
- Un découpage suivant les sections Markdown ou une recherche hybride lexicale/sémantique pourrait corriger certains échecs.
