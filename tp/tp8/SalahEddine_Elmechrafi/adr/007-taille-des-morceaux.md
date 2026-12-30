# ADR 007 : taille des morceaux pour la recherche par le sens

Date : 10/12/2026 · Auteurs : [Salah eddine Elmechrafi]

## Contexte
La recherche découpe les 17 documents de `corpus/` en morceaux, puis rend les 3 plus proches d'une question. En séance 11, le LLM (qwen2.5:1.5b, sur CPU) lira ces 3 morceaux pour répondre. La taille des morceaux décide donc à la fois si le bon passage est trouvé, et combien de texte le LLM doit lire.

## Options étudiées
Mesures sur les 15 questions de `rag_eval/questions.jsonl`, avec qwen3-embedding:0.6b :

| Taille, chevauchement | Morceaux | Index (s) | hit@1 | hit@3 | Texte lu par le LLM (top 3) |
|---|---|---|---|---|---|
| 30, 10 | 118 | 88 | 0,53 | 0,80 | ~90 mots |
| 60, 15 | 55 | 87 | 0,60 | 0,87 | ~180 mots |
| 150, 30 | 22 | 62 | 0,67 | 0,87 | ~450 mots |

1. **30 mots, chevauchement 10** : le texte le plus court à lire, mais le pire des trois en hit@1 et en hit@3. Les réponses sont coupées entre deux morceaux (exemple : la vidange tous les 4 000 heures n'est pas trouvée).
2. **60 mots, chevauchement 15** : hit@3 de 0,87, égal au meilleur. Le LLM lit environ 2,5 fois moins de texte qu'avec 150 mots.
3. **150 mots, chevauchement 30** : le meilleur hit@1 (0,67) et l'index le plus rapide, mais chaque morceau mélange plusieurs sujets, et le LLM lit environ 450 mots par question.

## Décision
**60 mots, chevauchement 15.** En séance 11, le LLM lit les 3 premiers morceaux, pas seulement le premier. Le critère qui compte est donc hit@3, et 60 mots atteint le même hit@3 que 150 mots (0,87) avec environ 2,5 fois moins de texte à lire. Sur un portable sans carte graphique, chaque mot de consigne en plus rallonge la réponse. Un petit modèle se perd aussi plus facilement dans un contexte long qui mélange plusieurs sujets.

## Conséquences
- La consigne de la séance 11 reste courte (~180 mots de contexte), donc la réponse est plus rapide et le modèle a moins de chances de se perdre.
- On renonce au meilleur hit@1 (0,60 contre 0,67) : le bon passage n'est pas toujours en tête, et le LLM doit trouver lequel des 3 morceaux répond.
- 2 questions sur 15 restent ratées (« moteur brûlant », « vidange de la presse ») : le LLM n'aura pas la réponse et devra le dire au lieu d'inventer. À vérifier en séance 11.
- Toute modification de la taille impose de reconstruire l'index (`python -m maintai.rag.index`) avant de mesurer.
- À surveiller : refaire la mesure si le corpus grossit, avec 15 questions, une question vaut 0,07 de hit@k ; l'écart entre 60 et 150 mots en hit@1 (une seule question) n'est pas significatif.
