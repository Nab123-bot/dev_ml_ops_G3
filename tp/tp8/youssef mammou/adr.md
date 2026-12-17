# ADR 000 — Taille des morceaux pour la recherche RAG

Date : 12/10/2026 · Auteurs : mammouyoussef

## Contexte

MaintAI découpe les documents de maintenance pour retrouver les passages qui répondent aux questions des techniciens. La taille des morceaux doit fournir assez de contexte pour retrouver la réponse tout en limitant le temps de construction de l’index.

## Options étudiées

1. **30 mots avec 6 mots de chevauchement.** Les passages sont courts et rapides à lire, mais une information peut être coupée entre deux morceaux. L’index contient 103 morceaux et sa construction a pris 13 s. La réponse attendue est trouvée pour 10 questions sur 15 en première position et dans les trois premières positions.
2. **150 mots avec 30 mots de chevauchement.** Les passages conservent davantage de contexte, mais demandent plus de lecture. L’index contient 22 morceaux et sa construction a pris 3 s. La réponse attendue est trouvée pour 10 questions sur 15 en première position et pour 13 sur 15 dans les trois premières positions.

## Décision

Retenir des morceaux de **150 mots avec 30 mots de chevauchement**. Sur le jeu d’évaluation du TP, cette configuration retrouve trois réponses supplémentaires parmi les trois premiers résultats et réduit le temps de construction mesuré de 13 à 3 s.

## Conséquences

Les techniciens disposent de passages plus complets, avec davantage de texte à parcourir. Il faut reconstruire l’index pour appliquer ce réglage. Les scores en première position et dans les trois premiers résultats devront être vérifiés quand le corpus ou les questions d’évaluation évolueront.
