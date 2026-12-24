# Compte rendu · TP8, partie 1 : un LLM dans MaintAI, et la recherche par le sens

**Groupe :** G1 ·  **Membres :** …  ·  **Date :** …

> Remplissez chaque partie dans ce fichier, puis rendez-le avec la pull request du TP8.
> Collez les sorties du terminal entre les lignes ``` (trois accents graves).
> Quand une partie demande une **prédiction**, écrivez-la **avant** d'exécuter, et ne la corrigez pas ensuite.

---

## 1. Mise en place (dans `TP/TP8`)

Sortie de `ollama list` (les deux modèles) :

```
NAME                    ID              SIZE      MODIFIED
qwen3-embedding:0.6b    ac6da0dfba84    639 MB    2 minutes ago
qwen2.5:1.5b            65ec06548149    986 MB    12 minutes ago
```

## 2. Sprint 1 : du message du technicien à un incident vérifié

**Prédiction.** Sur les 5 messages de `messages.txt`, combien de réponses du LLM seront valides **sans** le schéma imposé ? Et avec ?

Sans : 1/5 (le petit modèle encadre souvent le JSON de ```json et peut inventer des valeurs hors liste)  ·  Avec : 5/5 (le schéma imposé par `format` empêche d'écrire autre chose)

**Mesuré** (qwen2.5:1.5b, température 0) : **sans schéma 0/5 valides, avec schéma 5/5 valides.**
Sans schéma, les 5 réponses sont encadrées de ```` ```json ```` (Pydantic refuse dès le premier caractère), et 4 sur 5 écrivent en plus les clés en anglais (`symptom`, `urgency`) ou un symptôme hors liste (« chauffe, 85 °C, et vibre fort… »). La prédiction (1/5) était donc trop optimiste pour le « sans ».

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
        f"avec les champs machine, symptome, urgence (1 à 3), temperature_c.\n\n{message}"
    )
    for _ in range(2):                                  # au plus deux essais
        brut = llm(consigne)
        try:
            return Incident.model_validate_json(brut)    # lire ET vérifier
        except ValidationError as erreur:
            # on renvoie au LLM sa réponse et l'erreur, pour qu'il se corrige
            consigne += (
                f"\n\nRéponse invalide : {brut}\nErreur : {erreur.errors()[0]['msg']}\n"
                "Corrige et réponds uniquement avec le JSON."
            )
    raise ValueError("Le LLM n'a pas produit de JSON valide")
```

`python -m pytest tests/test_llm.py` : `10 passed in 0.75s`

Sortie de `python -m maintai.llm "..."` pour les cinq messages, et le temps de réponse (CPU, modèle déjà chargé) :

```
[6.6 s] la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin
  -> {"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}
[5.8 s] Compresseur C2 : bruit métallique au démarrage, rien d'urgent
  -> {"machine": "Compresseur C2", "symptome": "bruit", "urgence": 1, "temperature_c": null}
[5.7 s] fuite d'huile sous le tour T1, la flaque grandit, j'ai arrêté la machine
  -> {"machine": "T1", "symptome": "fuite", "urgence": 2, "temperature_c": null}
[6.4 s] convoyeur 4 à l'arrêt complet, la ligne est bloquée
  -> {"machine": "Convoyeur 4", "symptome": "arret", "urgence": 3, "temperature_c": null}
[6.4 s] pompe P7 un peu chaude (62 degrés) mais tourne normalement
  -> {"machine": "Pompe P7", "symptome": "autre", "urgence": 2, "temperature_c": 62.0}
```

Un incident **valide mais faux** que vous avez obtenu : le message, la réponse, et ce qui est faux.

- **Message :** « la presse 3 chauffe, 85 °C, et vibre fort depuis ce matin »
- **Réponse :** `{"machine": "la presse 3", "symptome": "vibration", "urgence": 3, "temperature_c": 85.0}`
- **Ce qui est faux :** la presse chauffe **et** vibre, mais le formulaire n'a qu'une case `symptome` : la surchauffe disparaît de l'incident. Pydantic accepte, car « vibration » est bien dans la liste ; il vérifie la forme, pas le sens. Le défaut vient autant du formulaire (un seul symptôme possible) que du modèle.
- **Autre exemple :** « pompe P7 un peu chaude (62 degrés) mais tourne normalement » donne `urgence: 2`, alors que le technicien dit qu'elle tourne normalement (on attendrait 1). Le symptôme est rangé en « autre » au lieu de « surchauffe ».

## 3. Sprint 2 : chercher par le sens

**Prédiction.** Avec des morceaux de 30 mots, puis de 150 mots : lequel aura le meilleur hit@3 ? le meilleur hit@1 ? Pourquoi ?

hit@3 : **150 mots**. Un gros morceau contient presque sûrement la phrase attendue, et 3 gros morceaux couvrent une grande partie du bon document. hit@1 : **30 mots**. Un petit morceau parle d'une seule idée, donc son vecteur est plus précis et le premier résultat a plus de chances d'être le bon ; en revanche, la réponse risque d'être coupée entre deux morceaux.

Vos fonctions `decouper` et `chercher` :

```python
def decouper(texte: str, taille: int = 60, chevauchement: int = 15) -> list[str]:
    """Des morceaux de `taille` mots ; deux morceaux voisins partagent `chevauchement` mots."""
    if not 0 <= chevauchement < taille:
        raise ValueError("Il faut 0 <= chevauchement < taille")
    mots = texte.split()
    pas = taille - chevauchement
    morceaux = []
    for debut in range(0, len(mots), pas):
        morceaux.append(" ".join(mots[debut:debut + taille]))
        if debut + taille >= len(mots):          # le dernier morceau atteint la fin : aucun mot perdu
            break
    return morceaux


def chercher(question: str, index: Index, embed: Embedder, k: int = 3) -> list[dict]:
    """Les k morceaux les plus proches de la question, du plus proche au moins proche."""
    q = normaliser(embed([question]))[0]                 # 1. le vecteur de la question, longueur 1
    scores = index.vecteurs @ q                          # 2. tous les cosinus d'un coup
    meilleurs = np.argsort(scores)[::-1][:k]             # 3. du plus grand au plus petit
    return [                                             # 4. source, texte, score arrondi
        {"source": index.morceaux[i]["source"], "texte": index.morceaux[i]["texte"],
         "score": round(float(scores[i]), 3)}
        for i in meilleurs
    ]
```

`python -m pytest` : `5 failed, 68 passed`. Les 8 tests de `test_rag.py` passent. Les 5 échecs sont dans `test_ci.py` : le starter n'est pas encore dans le dépôt, donc `.github/workflows/ci.yml` n'est pas à la racine du dépôt. Dans `TP/TP8`, après le `move` de la mise en place, on attend `73 passed`.

Sorties de `python -m maintai.rag.index` et `python -m maintai.rag.evaluate` (et `-k 1`) pour vos deux tailles :

```
### 60/15 (par défaut)
55 morceaux de 60 mots (chevauchement 15), vecteurs de 1024 nombres, 87 s
> --question "Que faire si la vibration dépasse 15 mm/s ?"
0.666  procedure_vibration.md           # Procédure : vibration anormale Cette procédure s'applique à toutes l...
0.635  procedure_vibration.md           et 15 mm/s, la machine reste en service mais une inspection est progra...
0.577  procedure_vibration.md           dans le registre de maintenance. La remise en service n'est autorisée ...
hit@3 = 0.87 (13/15 questions)
  ratée : Le moteur de la presse est brûlant, faut-il l'arrêter ?
  ratée : Tous les combien faut-il vidanger l'huile de la presse hydraulique ?
hit@1 = 0.60 (9/15 questions)

### 30/10
118 morceaux de 30 mots (chevauchement 10), vecteurs de 1024 nombres, 88 s
hit@3 = 0.80 (12/15 questions)
  ratée : Tous les combien faut-il vidanger l'huile de la presse hydraulique ?
  ratée : Pourquoi la presse 3 est-elle tombée en panne en 2024 ?
  ratée : Quelle pression doit-on avoir aux prises d'air de l'atelier ?
hit@1 = 0.53 (8/15 questions)

### 150/30
22 morceaux de 150 mots (chevauchement 30), vecteurs de 1024 nombres, 62 s
hit@3 = 0.87 (13/15 questions)
  ratée : Où faut-il jeter les chiffons pleins d'huile ?
  ratée : Quand a-t-on changé la courroie du compresseur C1 ?
hit@1 = 0.67 (10/15 questions)
```

| Taille, chevauchement | Morceaux | Durée de l'index (s) | hit@1 | hit@3 |
|---|---|---|---|---|
| 30, 10 | 118 | 88 | 0,53 (8/15) | 0,80 (12/15) |
| 60, 15 | 55 | 87 | 0,60 (9/15) | 0,87 (13/15) |
| 150, 30 | 22 | 62 | 0,67 (10/15) | 0,87 (13/15) |

**Prédiction vs mesure :** hit@3 → 150 mots, juste (à égalité avec 60). hit@1 → 30 mots, faux : 30 mots est le pire des trois, aussi en hit@1.

Une question ratée : quel morceau la recherche a-t-elle rendu à la place, et pourquoi selon vous ?

**« Tous les combien faut-il vidanger l'huile de la presse hydraulique ? »** (30 mots ; réponse attendue « 4 000 heures », dans `notice_presse_hydraulique.md`). Top 3 rendu :

```
0.564 notice_presse_hydraulique.md | Groupe hydraulique de 30 kW, réservoir de 250 litres d'huile HLP 46. ## Entretien - Chaque jour : contrôle visuel des flexibles, recherche de fuites, niveau d'huile au voyant. -
0.549 manuel_atelier.md            | ... ## 7. Produits et stockage Les huiles neuves, le liquide de coupe et les graisses sont rangés
0.54  notice_presse_hydraulique.md | # Notice : presse hydraulique PH-200 (presses 1 à 4) ## Description ... réservoir de 250 litres d'huile
```

Le bon document arrive premier, mais le morceau s'arrête juste avant la ligne « Toutes les 4 000 heures : vidange complète de l'huile ». La recherche a trouvé les morceaux qui parlent le plus d'« huile » et de « presse hydraulique » (réservoir, niveau d'huile, stockage des huiles). Le morceau qui contient la réponse mélange l'entretien mensuel (filtre, pression) et la vidange, donc son vecteur est moins proche. Avec des morceaux trop petits, la section « Entretien » est coupée en plusieurs morceaux, et la question rencontre le mauvais.

## 4. Décision : l'ADR 007 « taille des morceaux »

Copiez `docs/adr/000-modele.md` en `docs/adr/007-taille-des-morceaux.md` et remplissez-le avec **vos** mesures.

Fait : [docs/adr/007-taille-des-morceaux.md](docs/adr/007-taille-des-morceaux.md). Décision : **60 mots, chevauchement 15**. Même hit@3 que 150 mots (0,87), et le LLM de la séance 11 lit environ 2,5 fois moins de texte.

## 5. Questions de compréhension

1. Pourquoi `extraire_incident` reçoit-elle le LLM en paramètre ? Que se passerait-il dans la CI de GitHub sinon ?
2. Votre test `test_une_reponse_invalide_est_renvoyee_une_fois_avec_l_erreur` passe. Prouve-t-il que le vrai modèle corrige ses erreurs ?
3. Pourquoi faut-il le même modèle d'embedding pour l'index et pour les questions ?
4. Un score de 0,40 entre une question et un morceau : est-ce une bonne correspondance ?

**Réponses**

1. `extraire_incident` ne dépend que d'une fonction « texte → texte » (`LLM = Callable[[str], str]`), pas d'Ollama. En service, on lui passe `ollama_incident`. Dans les tests, on lui passe un faux LLM qui rend des réponses choisies à l'avance (une valide, une invalide, du JSON encadré de ```` ```json ````). Ces tests sont rapides (10 tests en 0,75 s), sans réseau, et donnent le même résultat à chaque fois. Sans ce paramètre, la CI de GitHub devrait appeler un vrai Ollama, qui n'existe pas sur le runner : les tests échoueraient tous sur une `ConnectError`. Même s'il existait, ils seraient lents (environ 6 s par appel, 40 s au chargement) et pas reproductibles. Le paramètre permet aussi de passer d'Ollama à une API payante en ne changeant qu'une fonction.

2. Non. Le test prouve que **notre code** renvoie la consigne avec « Réponse invalide » et l'erreur, puis accepte la seconde réponse. Mais cette seconde réponse valide, c'est nous qui l'avons écrite dans le faux LLM. Le test ne dit rien sur ce que ferait qwen2.5:1.5b : il pourrait répéter la même erreur, ou se corriger. Pour le savoir, il faut le mesurer avec le vrai modèle. Sans schéma, nos 5 premières réponses étaient toutes invalides ; avec le schéma imposé, la seconde chance n'a jamais servi (5/5 valides du premier coup).

3. Chaque modèle d'embedding range les textes dans son propre espace de 1024 dimensions : la case n°12 de l'un n'a aucun rapport avec la case n°12 de l'autre. Le cosinus entre un vecteur de question et un vecteur de morceau n'a de sens que s'ils viennent du même modèle. Avec deux modèles différents, les scores seraient du bruit et la recherche rendrait des morceaux au hasard. En conséquence, changer de modèle d'embedding oblige à reconstruire tout l'index.

4. Non, c'est une correspondance faible. Le polycopié donne 0,38 pour une phrase **sans rapport** avec la question, et dans nos mesures les bons morceaux ont des scores de 0,56 à 0,67 (0,666 pour la procédure vibration). Un score de 0,40 est donc au niveau du bruit. Un cosinus ne se lit pas dans l'absolu : il se compare aux autres scores du même modèle. En séance 11, si le meilleur morceau n'a que 0,40, il faudra plutôt que le LLM réponde « je ne trouve pas dans les documents » au lieu d'inventer.

## 6. Le rendu Git

Branche, commits, lien de la pull request, état de la CI (verte ?) :

…

## 7. Ce qui reste flou

…
