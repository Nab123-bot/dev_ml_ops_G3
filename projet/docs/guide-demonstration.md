# Guide de démonstration pour la soutenance

Durée : 12 minutes. Chaque étape montre un comportement réel, sans donnée simulée.

## La veille

1. `.\scripts\start_all.ps1 -Build`, puis `python scripts/validate_project.py` : aucun échec attendu.
2. Vérifier que `/ready` annonce la version 2.
3. Remplir les graphiques : `python scripts/replay_predictions.py --start 2017-12-01 --end 2017-12-31`,
   puis `docker compose run --rm drift python -m monitoring.drift.report --current-start 2017-12-01`.
4. Garder les captures de `docs/images/` en cas de panne du PC.
5. Avec 8 Go de RAM, fermer les autres applications, ou démarrer avec `-CoreOnly` et présenter Grafana avec
   les captures.

## Le jour même, dix minutes avant

```powershell
.\scripts\start_all.ps1
.\scripts\check_services.ps1
```

Ouvrir les onglets Streamlit, `/docs`, MLflow, Prometheus `/alerts` et Grafana.

## Déroulé

| Minutes | À montrer | À dire |
|---|---|---|
| 0-1 | Schéma de [architecture-finale.md](architecture-finale.md) | Données BDG2, pipeline DVC, registre MLflow, API, interface, monitoring |
| 1-3 | Streamlit, Forecasting, données BDG2 de l'API | Prévision des 24 heures avec Q10, Q50 et Q90. L'interface ne charge jamais le modèle elle-même |
| 3-4 | `/docs` : `/model/info`, puis une demande invalide | Version et run du champion ; une entrée invalide donne une erreur 4xx explicite |
| 4-6 | MLflow : versions, alias `champion`, tags de décision | Gain de 15,07 % et couverture de 80,28 % sur le test. Promotion manuelle, liée au code et aux données |
| 6-8 | Grafana, API puis Model Monitoring | L'alerte `PerformanceDegradee` est active : voir ci-dessous |
| 8-10 | Panne : `docker compose stop mlflow` | L'API prévoit toujours. Puis `docker compose start mlflow` |
| 10-11 | `docker compose run --rm retrain` | Affiche le motif et le plan, n'entraîne rien sans accord |
| 11-12 | GitHub Actions, puis limites | Tests, couverture, images. Citer les limites avant qu'on les demande |

## Expliquer l'alerte de décembre

C'est le meilleur moment de la démonstration. Le champion satisfait les critères sur toute la période de test.
Sur décembre 2017 seul, il fait 3,5 % moins bien que la baseline saisonnière. Le détail par jour montre un gain
de 12,5 % jusqu'au 22, puis une perte de 52,7 % du 23 au 31. Le modèle ne connaît pas les vacances de fin d'année.
Le monitoring a donc trouvé une vraie faiblesse que la moyenne globale masquait. La réponse est une nouvelle
variable à étudier, pas un simple réentraînement.

## Questions probables

**La dérive prouve-t-elle que le modèle est mauvais ?** Non. En décembre, quatre variables sur dix-sept
dérivent, surtout la météo. La conclusion sur la performance vient seulement des mesures réelles.

**Pourquoi la promotion n'est-elle pas automatique ?** Un critère chiffré ne voit pas tout. La décision reste
humaine, et le programme refuse un candidat qui échoue à un seul contrôle.

**Que se passe-t-il si le nouveau modèle est mauvais ?** `monprojet.mlops.rollback --version N`, puis
rechargement de l'API. Seule une version déjà approuvée peut revenir.

**Pourquoi SQLite ?** Un seul serveur MLflow local écrit dans la base. PostgreSQL serait nécessaire à plusieurs.

**Est-ce prêt pour Internet ?** Non. Il manque une authentification des utilisateurs, HTTPS et une protection de
MLflow. Tous les ports sont limités au PC.

**Le trafic affiché est-il réel ?** Les prévisions et les mesures le sont. Les demandes sont un rejeu de jours
BDG2 passés, pas des utilisateurs.

## Si quelque chose échoue

| Problème | Réaction |
|---|---|
| Un service ne démarre pas | `docker compose logs --tail 50 <service>`, continuer avec les captures |
| Pas de modèle chargé | `docker compose restart mlflow api`, puis attendre `/ready` |
| Plus rien ne répond | captures, puis `reports/validation.json` de la veille |
