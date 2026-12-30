# ADR 008 : réponses RAG structurées et citations vérifiables

Date : 17/12/2026 · Auteurs : groupe MaintAI

## Contexte

L'assistant doit répondre uniquement depuis le corpus, citer ses sources et ne jamais
exposer un document réservé à un technicien. Les mesures montrent qu'une citation valide
ne garantit pas la fidélité : une réponse sur les chiffons était fausse tout en citant
`manuel_atelier.md`.

## Options étudiées

1. Renvoyer directement le texte libre du LLM : simple, mais les sources peuvent être
   absentes ou inventées et les réponses hors corpus ne sont pas contrôlées.
2. Utiliser une réponse JSON structurée, une recherche limitée et une validation côté
   application : davantage de code, mais le format, les droits et les sources sont vérifiables.

## Décision

Nous retenons l'option 2 avec `k=3`, `SCORE_MIN=0.35` et le schéma JSON
`{"reponse": str, "sources": list[str]}` où les deux champs sont obligatoires. Les sources
inventées sont retirées et une réponse sans source valide devient exactement
« Je ne trouve pas la réponse dans les documents. » avec une liste de sources vide.

Le seuil reste à 0,35 : sur cinq questions hors corpus, les meilleurs cosinus mesurés
étaient 0,617, 0,392, 0,197, 0,493 et 0,341. Un seuil à 0,45 éliminerait certaines erreurs,
mais ferait aussi perdre des questions légitimes d'après les mesures du cours. Le seuil
ne suffit donc pas ; il est complété par les rôles, le filtrage des injections et la
validation des citations.

## Conséquences

Le client reçoit toujours une structure stable et ne voit jamais un document admin avant
l'appel au LLM. Les quatre attaques testées passent de 1/4 réussite avant filtrage à 0/4
après filtrage. En contrepartie, une réponse peut encore être fausse malgré une source
authentique : les réponses restent informatives, affichées à un humain et jamais exécutées
automatiquement. Les taux d'abandon, les réponses fausses citées et les distributions de
similarité devront être surveillés lors des évolutions du corpus ou des modèles.
