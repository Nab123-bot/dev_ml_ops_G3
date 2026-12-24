# ADR 008 : réponses et citations de l'assistant

Date : 17/12/2026 · Auteurs : Salah Eddine Elmechrafi

## Contexte
L'assistant de MaintAI répond aux techniciens à partir des documents de l'atelier, avec un petit modèle (`qwen2.5:1.5b`) sur un PC sans serveur dédié.
Une réponse fausse peut être dangereuse. Il faut décider combien de passages donner au modèle, quand ne pas l'appeler, et comment montrer d'où vient la réponse.

## Options étudiées
Mesures avec le code final (filtre du rôle et des injections), rôle technicien, morceaux de 150 mots (ADR 007).
15 questions du corpus (`questions.jsonl`) et 5 questions hors corpus (`hors_corpus.jsonl`), réponses jugées en relisant les documents.

**1. Le nombre de passages, k**

| k | Le bon passage est trouvé | Remarque |
|---|---|---|
| 1 | 10/15 | consigne courte, mais un tiers des questions perdu |
| 3 | 13/15 | environ 450 mots ; réponse en 8 à 30 s |
| 5 | 15/15 | environ 750 mots ; qualité et durée des réponses non mesurées |

**2. Le seuil `SCORE_MIN`** (meilleur cosinus de chaque question)

| Famille | Cosinus mesurés |
|---|---|
| 15 questions du corpus | de 0,415 à 0,733 |
| 5 questions hors corpus | 0,198 · 0,341 · 0,394 · 0,488 · 0,616 |

- 0,35 : aucune question du corpus perdue ; 2 questions hors corpus sur 5 arrêtées sans appeler le LLM, en 2,7 s.
- 0,45 : 3 questions hors corpus arrêtées, mais 2 questions du corpus perdues (0,415 et 0,434).
- Aucun seuil ne sépare les deux familles : elles se chevauchent.

**3. Les citations**
- Noms de fichiers écrits dans le texte de la réponse : le code ne peut pas les vérifier de façon fiable.
- Champ `sources` facultatif (`= []`) : le modèle peut l'omettre, et la réponse est alors rejetée.
- Champ `sources` obligatoire dans le schéma JSON, comparé aux passages donnés au modèle.

## Décision
- **k = 3** : 13/15, avec une consigne encore courte pour un modèle de cette taille.
- **`SCORE_MIN` = 0,35** : juste sous la plus faible bonne question (0,415). Il écarte seulement les questions sans rapport ; la règle 2 de la consigne fait le reste.
- **Citations** : `sources` est une liste obligatoire de noms de documents. Le code retire les doublons et toute source qui n'a pas été donnée au modèle.
- **Rien de pertinent** : l'assistant répond exactement « Je ne trouve pas la réponse dans les documents. », sans source. C'est le cas si aucun passage n'atteint le seuil (le LLM n'est pas appelé), si le JSON est invalide, si le modèle le dit lui-même, ou s'il ne reste aucune source vérifiée.

Résultat mesuré avec ces choix :

| Questions | Justes | Fausses mais citées | « Je ne trouve pas » à tort |
|---|---|---|---|
| 15 du corpus | 10 | 3 | 2 |
| 5 hors corpus | 4 (refus attendus) | 1 | sans objet |

## Conséquences
- **Plus facile** : le technicien peut ouvrir le document cité et vérifier ; une source inventée n'est jamais affichée.
- **Plus difficile** : une source citée ne prouve pas que la réponse est juste. 3 réponses sur 15 sont fausses et citées, dont « Non » à « Le moteur de la presse est brûlant, faut-il l'arrêter ? ». L'assistant affiche une réponse, il ne déclenche jamais d'action, et le technicien doit relire la procédure avant d'agir.
- **À essayer ensuite, k = 5** : les deux questions dont le passage manque à k = 3 (les chiffons, la courroie de C1) font partie des 5 ratées. Il faut mesurer si le modèle répond mieux avec 5 passages, et en combien de temps.
- **À surveiller** : 20 questions seulement, une question du corpus vaut 7 points. Refaire ces mesures si le corpus, le modèle d'embedding ou le LLM change : le seuil de 0,35 ne vaut que pour `qwen3-embedding:0.6b`.
