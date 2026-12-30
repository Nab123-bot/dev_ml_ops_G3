"""Espaces d'optimisation limites pour les modèles coûteux."""
from sklearn.model_selection import RandomizedSearchCV

from monprojet import config


PARAM_GRIDS = {
    "random_forest": {
        "modele__n_estimators": [50, 100, 150],
        "modele__max_depth": [None, 8, 16],
        "modele__min_samples_split": [2, 5, 10],
        "modele__min_samples_leaf": [1, 2, 4],
    },
    "xgboost": {
        "modele__n_estimators": [50, 100, 150],
        "modele__learning_rate": [0.03, 0.1, 0.2],
        "modele__max_depth": [3, 6, 10],
        "modele__subsample": [0.7, 0.9, 1.0],
        "modele__colsample_bytree": [0.7, 0.9, 1.0],
    },
    "lightgbm": {
        "modele__n_estimators": [50, 100, 150],
        "modele__learning_rate": [0.03, 0.1, 0.2],
        "modele__max_depth": [3, 6, 10],
        "modele__subsample": [0.7, 0.9, 1.0],
        "modele__colsample_bytree": [0.7, 0.9, 1.0],
    },
}


def randomized_search(pipeline, parameter_grid, X, y, cv):
    search = RandomizedSearchCV(
        pipeline,
        parameter_grid,
        n_iter=config.TUNING_ITERATIONS,
        scoring="neg_mean_absolute_error",
        cv=cv,
        random_state=config.SEED,
        n_jobs=1,
        error_score="raise", refit=False,
    )
    search.fit(X, y)
    return search


def folds(days):
    import numpy as np
    from sklearn.model_selection import TimeSeriesSplit
    unique = np.unique(days)
    for train, valid in TimeSeriesSplit(n_splits=3).split(unique):
        yield np.flatnonzero(days.isin(unique[train])), np.flatnonzero(days.isin(unique[valid]))
