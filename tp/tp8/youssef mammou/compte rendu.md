+
# Compte rendu · TP8, partie 1 : un LLM dans MaintAI, et la recherche par le sens

**Groupe :** à renseigner  ·  **Membres :** à renseigner  ·  **Date :** 10/12/2026

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP8.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `TP/TP8`)

Sortie de `ollama list` (les deux modèles) :

```
NAME                    ID              SIZE      MODIFIED
qwen3-embedding:0.6b    ac6da0dfba84    639 MB    2 hours ago
qwen2.5:1.5b            65ec06548149    986 MB    2 hours ago
```

La sortie initiale de `python -m pytest` est indisponible. Après correction, les 10 tests LLM et les 13 tests RAG passent. La suite complète donne 67 tests réussis, 5 échecs et 1 erreur. Les six problèmes viennent du chargement d'une DLL de SQLAlchemy bloqué par Windows.

## 2. Sprint 1 : du message du technicien à un incident vérifié

**Prédiction.** Sur les 5 messages de `messages.txt`, combien de réponses du LLM seront valides **sans** le schéma imposé ? Et avec ?

Prédiction préalable indisponible.

Votre classe `Incident` et votre fonction `extraire_incident` :

```python
class Incident(BaseModel):
    """Le formulaire que le LLM doit remplir."""

    machine: str
    symptome: Literal["surchauffe", "vibration", "bruit", "fuite", "arret", "autre"]
    urgence: int = Field(ge=1, le=3)
    temperature_c: float | None = Field(default=None, ge=-20, le=150)


def extraire_incident(message: str, llm: LLM) -> Incident:
    """Demande au LLM de remplir le formulaire ; vérifie ; renvoie l'erreur une fois ; abandonne."""
    consigne = (
        "Extrais l'incident de ce message de technicien. Réponds uniquement en JSON "
        "avec les champs machine, symptome, urgence (1 à 3) et temperature_c. "
        "Pour symptome, choisis parmi surchauffe, vibration, bruit, fuite, arret et autre. "
        "Si le message ne donne aucune température, utilise null pour temperature_c."
        f"\n\n{message}"
    )
    for tentative in range(2):
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)
        except ValidationError as erreur:
            if tentative == 0:
                consigne += f"\n\nRéponse invalide : {erreur}"

    raise ValueError("Le LLM n'a pas produit de JSON valide")
```

Sortie de `python -m maintai.llm "..."` pour deux messages, et le temps de réponse :

```
$ python -m maintai.llm "la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin"
{"machine": "Presse 3", "symptome": "vibration", "urgence": 2, "temperature_c": 85.0}
Durée : 4,48 s

$ python -m maintai.llm "Compresseur C2 : bruit métallique au démarrage, rien d'urgent"
{"machine": "Compresseur C2", "symptome": "bruit", "urgence": 1, "temperature_c": null}
Durée : 3,77 s
```

Un incident **valide mais faux** que vous avez obtenu : le message, la réponse, et ce qui est faux.

Message testé : « pompe P7 un peu chaude (62 degrés) mais tourne normalement »

```json
{"machine": "Pompe P7", "symptome": "surchauffe", "urgence": 1, "temperature_c": null}
```

Le schéma accepte `null`, mais la température est indiquée dans le message. Dans le contexte du TP, « 62 degrés » correspond à 62 °C.

## 3. Sprint 2 : chercher par le sens

**Prédiction.** Avec des morceaux de 30 mots, puis de 150 mots : lequel aura le meilleur hit@3 ? le meilleur hit@1 ? Pourquoi ?

Prédiction préalable indisponible.

Vos fonctions `decouper` et `chercher` :

```python
def decouper(texte: str, taille: int = 60, chevauchement: int = 15) -> list[str]:
    """Des morceaux de `taille` mots ; deux morceaux voisins partagent `chevauchement` mots."""
    if not 0 <= chevauchement < taille:
        raise ValueError("Il faut 0 <= chevauchement < taille")
    mots = texte.split()
    morceaux = []
    pas = taille - chevauchement
    for debut in range(0, len(mots), pas):
        fin = debut + taille
        morceau = " ".join(mots[debut:fin])
        morceaux.append(morceau)
        if fin >= len(mots):
            break
    return morceaux


def chercher(question: str, index: Index, embed: Embedder, k: int = 3) -> list[dict]:
    """Les k morceaux les plus proches de la question, du plus proche au moins proche."""
    if k <= 0:
        return []
    vecteur_question = normaliser(embed([question]))[0]
    scores = index.vecteurs @ vecteur_question
    meilleurs = np.argsort(-scores, kind="stable")[:k]
    return [
        {**index.morceaux[i], "score": round(float(scores[i]), 3)}
        for i in meilleurs
    ]
```

Sorties de `python -m maintai.rag.index` et `python -m maintai.rag.evaluate` (et `-k 1`) pour vos deux tailles :

```
$ python -m maintai.rag.index --taille 30 --chevauchement 6
103 morceaux de 30 mots (chevauchement 6), vecteurs de 1024 nombres, 13 s -> index\compte-rendu-30
$ python -m maintai.rag.evaluate
hit@3 = 0.67 (10/15 questions)
$ python -m maintai.rag.evaluate -k 1
hit@1 = 0.67 (10/15 questions)

$ python -m maintai.rag.index --taille 150 --chevauchement 30
22 morceaux de 150 mots (chevauchement 30), vecteurs de 1024 nombres, 3 s -> index\compte-rendu-150
$ python -m maintai.rag.evaluate
hit@3 = 0.87 (13/15 questions)
$ python -m maintai.rag.evaluate -k 1
hit@1 = 0.67 (10/15 questions)
```

| Taille, chevauchement | Morceaux | Durée de l'index (s) | hit@1 | hit@3 |
|---|---|---|---|---|
| 30 mots, 6 mots | 103 | 13 | 0,67 (10/15) | 0,67 (10/15) |
| 150 mots, 30 mots | 22 | 3 | 0,67 (10/15) | 0,87 (13/15) |

Une question ratée : quel morceau la recherche a-t-elle rendu à la place, et pourquoi selon vous ?

Pour « Le moteur de la presse est brûlant, faut-il l'arrêter ? », le classement avec des morceaux de 30 mots place en tête un passage de `notice_pompe.md` (score 0,589) sur une pompe qui chauffe et qu'il faut arrêter si le débit chute. Le passage attendu vient de `procedure_surchauffe.md` et contient le seuil de 85 °C. Les notions de chauffe et d'arrêt sont communes aux deux passages, ce qui peut expliquer la confusion entre les équipements.

## 4. Décision : l'ADR 000 « taille des morceaux »

Voir [ADR 000 — Taille des morceaux](adr.md).

## 5. Questions de compréhension

1. Pourquoi `extraire_incident` reçoit-elle le LLM en paramètre ? Que se passerait-il dans la CI de GitHub sinon ?
2. Votre test `test_une_reponse_invalide_est_renvoyee_une_fois_avec_l_erreur` passe. Prouve-t-il que le vrai modèle corrige ses erreurs ?
3. Pourquoi faut-il le même modèle d'embedding pour l'index et pour les questions ?
4. Un score de 0,40 entre une question et un morceau : est-ce une bonne correspondance ?

1. Le LLM est injecté pour que les tests puissent fournir des réponses déterministes avec un faux modèle. Un appel direct à Ollama ferait dépendre la CI d'un serveur et d'un modèle disponibles.
2. Le test vérifie que le code renvoie l'erreur au LLM et accepte ensuite la réponse valide fournie par le faux modèle. Il faut mesurer le taux de correction avec Ollama pour évaluer le modèle réel.
3. Le même modèle encode les morceaux et les questions dans le même espace vectoriel. Deux modèles peuvent donner des vecteurs de même dimension dont les coordonnées ont des sens différents.
4. La similarité de 0,40 est un score relatif. Il faut comparer les autres résultats et mesurer la pertinence sur des questions annotées avant de choisir un seuil.

## 6. Le rendu Git

Branche, commits, lien de la pull request, état de la CI (verte ?) :

Branche locale `master`, aucun commit, aucun dépôt distant, aucune pull request. L'état de la CI GitHub est donc indisponible.

## 7. Ce qui reste flou

Le choix du symptôme principal reste ambigu quand un message en décrit plusieurs. Il faudrait définir une priorité ou adapter le formulaire si le suivi doit conserver tous les symptômes.
