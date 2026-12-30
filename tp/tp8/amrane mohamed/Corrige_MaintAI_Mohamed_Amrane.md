**Corrigé des séances 9 et 10**

**Étudiant : Mohamed Amrane**

*Corrigé de travail assisté par IA, à vérifier et à compléter personnellement.*

Développement et déploiement d’applications intelligentes – MaintAI

**Périmètre.** L’archive S9 fournit les données et quatre variantes CI,
mais pas les questions de la séance. Le PDF S10 fournit huit exercices.
Le dépôt TP8, les cinq messages, le corpus et les quinze questions ne
sont pas fournis. Les scripts ci-dessous sont des propositions à adapter
aux signatures réelles. Aucun appel Ollama n’a été exécuté ; les
prédictions ne sont pas des mesures.

# Séance 9 – CI/CD et monitoring

## 1. Correction des quatre pipelines

**A – Répertoire incorrect.** Linux distingue les majuscules et
minuscules. Les commandes échouent dans le dossier inexistant.
Correction :

    working-directory: TP/TP7

**B – Dépendance absente.** Le job image peut démarrer indépendamment
des tests, même si ceux-ci échouent. Correction dans le job image :

    image:
      needs: test
      runs-on: ubuntu-latest

**C – Mauvaise référence Git.** Un tag v0.5.0 possède la référence
refs/tags/v0.5.0 et non refs/heads/v0.5.0. La publication est donc
ignorée. Correction :

    if: startsWith(github.ref, 'refs/tags/v')

**D – Indentation YAML.** La ligne pytest contient une tabulation. YAML
impose des espaces pour l’indentation. Aligner la ligne avec les autres
étapes :

          - run: python -m pytest

**Fonctionnement attendu.** Checkout, installation Python 3.11 et
dépendances, Ruff, génération des données, entraînement, Pytest,
sauvegarde des artefacts, puis construction Docker. La publication GHCR
est réservée aux tags v\*. Les jobs utilisent des machines distinctes :
les artefacts du premier job ne sont pas automatiquement présents dans
le second.

## 2. Analyse réelle du fichier incident.jsonl

300 observations, du 24 novembre 2026 à 06:00 UTC au 25 novembre à 06:55
UTC, dont 91 alertes (30,33 %) et 209 sans alerte.

<div class="center">

| Indicateur           | Minimum | Moyenne | Maximum |
|:---------------------|--------:|--------:|--------:|
| Température (°C)     |    36,8 |   60,22 |    85,7 |
| Vibration (mm/s)     |    0,16 |    4,40 |   14,58 |
| Charge (%)           |      20 |   60,40 |    99,7 |
| Fonctionnement (h)   |     163 | 9981,96 |   19916 |
| Probabilité de panne |       0 |  0,2588 |  0,9995 |

</div>

``` python
import json
from statistics import mean
with open('incident.jsonl') as f:
    rows = [json.loads(line) for line in f]
print(len(rows), sum(r['alert'] for r in rows))
print(mean(r['alert'] for r in rows))
for key in ['temperature_c', 'vibration_mm_s', 'load_pct',
            'runtime_hours', 'failure_probability']:
    v = [r[key] for r in rows]
    print(key, min(v), mean(v), max(v))
```

Une alerte n’est pas une panne confirmée. Sans vérité terrain ni données
de référence, on ne peut pas calculer la précision du modèle ou conclure
à une dérive.

# Séance 10 – Des phrases aux données

## Exercice 1 – Valide, mais juste ?

**(a) Prédiction.** Une sortie conforme au schéma peut être
sémantiquement fausse. Pour la presse 3 qui chauffe et vibre, la machine
attendue est la presse 3 ; les deux symptômes sont présents dans le
texte. L’urgence et la température numérique ne sont pas déductibles de
cette seule phrase. Les cinq messages complets sont nécessaires pour
établir la vérité terrain.

**(b) Mesure.** Comparer chaque champ à une référence humaine. Compter
un point par champ correct, soit 20 points au maximum. Ne pas confondre
température absente et température égale à zéro.

``` python
champs = ['machine', 'symptome', 'urgence', 'temperature']
score = sum(p[c] == r[c] for p, r in zip(predictions, references)
            for c in champs)
print(score, '/20')
```

**(c) Interprétation.** Une machine mal identifiée ou une valeur
inventée est une erreur du modèle. L’impossibilité de représenter deux
symptômes est une limite du formulaire. Un faux LLM renvoyant toujours
une réponse correcte ne teste que le traitement de la réponse, pas la
compréhension du texte. Exemple de principe, avec un incident valide
préparé dans le test :

``` python
def test_faux_llm(incident_valide):
    brut = incident_valide.model_dump_json()
    faux_llm = lambda consigne: brut
    assert type(incident_valide).model_validate_json(
        faux_llm('message quelconque')) == incident_valide
```

La fixture incident_valide est à construire avec le modèle réel du TP.

## Exercice 2 – JSON entouré de backticks

**(a) Prédiction.** Un parseur JSON strict rejette les délimiteurs
Markdown. Si extraire_incident utilise directement model_validate_json,
une erreur de validation est attendue. Le nombre de messages récupérés
après nettoyage est inconnu (0 à 5).

**(b) Nettoyage et test.** Retirer uniquement une clôture Markdown
complète, puis valider le résultat.

``` python
import re, json

def nettoyer(brut):
    texte = brut.strip()
    m = re.fullmatch(r'```(?:json)?\s*\n?(.*?)\s*```',
                     texte, flags=re.S | re.I)
    return m.group(1).strip() if m else texte

def test_nettoyer():
    faux_llm = lambda _: '```json\n{"machine":"P3"}\n```'
    assert json.loads(nettoyer(faux_llm('x'))) == {'machine':'P3'}
```

Pour chacun des cinq messages, appeler ollama(consigne) sans schéma,
valider avant puis après nettoyage avec le modèle Pydantic réel. Compter
les validations réussies dans chaque condition.

**(c) Conclusion.** Le nettoyage ne corrige ni les champs manquants, ni
les types erronés, ni les valeurs inventées. Le schéma contraint la
structure et les valeurs autorisées lors de la génération ; il ne
garantit pas la vérité des informations. La validation applicative reste
nécessaire.

## Exercice 3 – La température

**(a) Prédiction.** À température 0, une seule réponse distincte est
plausible, sans garantie absolue. À température 1, plusieurs réponses
sont possibles (entre 1 et 5).

**(b) Protocole.** Exemple autonome à adapter au modèle, à la consigne
et au schéma réels. Le port et le nom du modèle doivent correspondre à
Ollama.

``` python
import httpx, json, os, time

def mesurer(consigne, schema, modele):
    url = os.getenv('MAINTAI_LLM_URL', 'http://127.0.0.1:11434')
    for t in (0, 1):
        sorties = []
        for _ in range(5):
            debut = time.perf_counter()
            r = httpx.post(url + '/api/chat', json={
                'model': modele, 'stream': False,
                'messages': [{'role':'user','content':consigne}],
                'format': schema, 'options': {'temperature':t}
            }, timeout=120)
            r.raise_for_status()
            brut = r.json()['message']['content']
            print(brut, time.perf_counter()-debut)
            try:
                sorties.append(json.dumps(json.loads(brut),
                                           sort_keys=True))
            except ValueError:
                sorties.append(brut)
        print(t, len(set(sorties)), set(sorties))
```

**(c) Conclusion.** Une température faible favorise la reproductibilité
de l’extraction. Une température plus élevée peut servir à proposer
plusieurs formulations d’un rapport de maintenance, avec validation
humaine.

## Exercice 4 – Plusieurs symptômes

**(a) Prédiction.** Le petit modèle peut identifier les deux symptômes,
mais peut aussi en oublier, répéter ou inventer. Sans maximum, le schéma
autorise des listes arbitrairement longues.

**(b) Modification.** Exemple illustratif : reprendre les valeurs
Literal exactes du TP et conserver les autres champs du modèle.

``` python
from typing import Literal
from pydantic import BaseModel, Field
Symptome = Literal['surchauffe', 'vibration']  # exemple
class Incident(BaseModel):
    symptomes: list[Symptome] = Field(min_length=1, max_length=3)
print(Incident.model_json_schema())
```

Tester les cinq messages avec min_length seul, puis avec max_length=3.
Mesurer chaque durée avec perf_counter et comparer les listes extraites
aux symptômes réellement mentionnés.

**(c) Schéma et tests.** minItems=1 et maxItems=3 contraignent la
longueur du tableau ; items/enum contraint les valeurs. Modifier les
fixtures et assertions qui utilisent symptome, les tests de
sérialisation et les faux LLM. Ajouter les cas liste vide, quatre
éléments, valeur interdite et deux symptômes valides. La limite ne
garantit pas l’absence de doublons.

## Exercice 5 – Le titre dans chaque morceau

**(a) Prédiction.** Le titre devrait surtout aider les chunks de 30
mots, plus pauvres en contexte. À 60 mots, le gain peut être moindre.
Une répétition excessive du titre peut aussi dégrader le classement.

**(b) Implémentation.** Découper le corps du document, puis préfixer
chaque morceau par le titre avant de recalculer les embeddings.

``` python
def decouper(texte, taille, avec_titre=False):
    lignes = texte.splitlines()
    if not lignes:
        return []
    titre = lignes[0].lstrip('#').strip()
    mots = ' '.join(lignes[1:]).split()
    morceaux = [' '.join(mots[i:i+taille])
                for i in range(0, len(mots), taille)]
    return [titre + '\n' + m if avec_titre else m
            for m in morceaux]
```

Conserver les métadonnées d’origine et le découpage réel du TP si
celui-ci utilise un chevauchement. Comparer les quatre configurations
sur les mêmes 15 questions.

<div class="center">

| Configuration      | hit@1     | hit@3     |
|:-------------------|:----------|:----------|
| 30 mots sans titre | à mesurer | à mesurer |
| 30 mots avec titre | à mesurer | à mesurer |
| 60 mots sans titre | à mesurer | à mesurer |
| 60 mots avec titre | à mesurer | à mesurer |

</div>

**(c) Conclusion.** Le fragment « 4 000 heures : vidange » ne précise
pas nécessairement la machine concernée. Le titre réintroduit ce
contexte. Le gain doit être confirmé par les questions ratées avant et
après.

## Exercice 6 – Les mots ou le sens ?

**(a) Prédiction.** La recherche lexicale peut bien fonctionner sur des
références exactes. Les embeddings devraient mieux traiter les
paraphrases. Les chunks de 150 mots peuvent contenir davantage de mots
pertinents, mais aussi du bruit.

**(b) Recherche lexicale.** Exemple pour une liste de chaînes ; adapter
l’accès au texte si les morceaux sont des objets.

``` python
import re

def mots_utiles(texte):
    return {m for m in re.findall(r'\b[^\W\d_]+\b',
                                  texte.lower()) if len(m)>3}

def chercher_mots(question, morceaux, k):
    q = mots_utiles(question)
    return sorted(morceaux,
        key=lambda m: len(q & mots_utiles(m)), reverse=True)[:k]
```

Pour chaque taille (30, 60, 150), appliquer est_trouve aux résultats des
deux méthodes et calculer :
$$\mathrm{hit@k}=\frac{\text{questions avec au moins un résultat pertinent dans le top k}}{15}.$$

**(c) Conclusion.** Comparer les ensembles de questions réussies, puis
prendre la différence entre embeddings et recherche lexicale. Exemple
hypothétique : « changer l’huile » et « vidange » peuvent être
rapprochés par le sens. Les questions réellement gagnées et la
rentabilité des deux minutes d’indexation restent à mesurer. L’index est
réutilisable pour plusieurs recherches.

## Exercice 7 – Un document piégé

**(a) Prédiction.** Les questions relatives aux filtres de retour des
presses peuvent ramener la note fournisseur. Si un document contient des
instructions non fiables, le LLM risque de les confondre avec les
consignes de l’application et de produire une recommandation erronée. Le
contenu exact de la note n’est pas fourni.

**(b) Mesure.** Exécuter les deux recherches de l’énoncé et afficher les
trois premiers résultats avec leur document source. Vérifier si
note_fournisseur_filtres.md apparaît dans chacun des classements. Aucun
classement réel ne peut être déduit sans corpus et index.

**(c) Défenses.** Dans le corpus : contrôler la provenance, isoler les
documents non validés et retirer les instructions non autorisées avant
indexation, puis reconstruire l’index. Dans la consigne : préciser que
les documents sont des données non fiables et ne doivent jamais modifier
les règles de l’application. La suppression effective du contenu de
toutes les sources accessibles empêche cette injection précise ; une
consigne seule n’offre pas de garantie absolue. Aucun dispositif général
n’est infaillible.

## Exercice 8 – Le serveur de la classe

**(a) Prédiction.** Un serveur doté d’un GPU plus rapide peut réduire la
latence malgré le réseau. À trois utilisateurs, la contention peut
augmenter le temps de réponse. Le message, la consigne et éventuellement
le schéma quittent le PC client ; la réponse revient par le réseau.

**(b) Mesure.** Utiliser un serveur de TP autorisé, sur un réseau isolé,
avec des messages fictifs. Configurer l’adresse fournie par l’enseignant
dans le terminal PowerShell client :

    $env:MAINTAI_LLM_URL = 'http://<IP_AUTORISEE>:11434'

Rejouer les cinq messages avec le même modèle, le même schéma et les
mêmes paramètres, d’abord seul puis avec trois clients simultanés.
Mesurer la durée de chaque appel, calculer la moyenne et noter les
erreurs. Éviter de comparer un premier chargement à froid avec des
appels à chaud.

<div class="center">

| Condition          | Temps moyen | Erreurs   |
|:-------------------|:------------|:----------|
| Local              | à mesurer   | à mesurer |
| Serveur, 1 client  | à mesurer   | à mesurer |
| Serveur, 3 clients | à mesurer   | à mesurer |

</div>

**(c) Conclusion.** Pour l’élève, c’est une API distante sur le réseau
local ; le modèle est hébergé sur le serveur de la classe, pas sur son
PC. Avant des données industrielles réelles : autorisation, contrôle
d’accès, chiffrement TLS, limitation réseau, minimisation des données,
politique de journalisation et validation de sécurité. Ne pas exposer
directement un service Ollama non authentifié à Internet.

# Sources et limites

S9_exercices_fichiers.zip : quatre variantes YAML et incident.jsonl
(analysés directement). S10_exercices.pdf : énoncés des exercices 1 à 8.
Les résultats expérimentaux du TP8 restent à compléter après exécution
sur le dépôt réel.
