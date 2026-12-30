from monprojet import config


def candidates() -> dict:
    if config.TASK == "classification":
        from sklearn.dummy import DummyClassifier
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.linear_model import LogisticRegression
        from sklearn.tree import DecisionTreeClassifier

        return {
            "baseline": DummyClassifier(strategy="most_frequent"),
            "logistic_regression": LogisticRegression(
                random_state=config.SEED, max_iter=1000
            ),
            "decision_tree": DecisionTreeClassifier(random_state=config.SEED),
            "random_forest": RandomForestClassifier(random_state=config.SEED),
        }

    if config.TASK == "regression":
        from sklearn.dummy import DummyRegressor
        from sklearn.ensemble import (
            GradientBoostingRegressor,
            RandomForestRegressor,
        )
        from sklearn.linear_model import LinearRegression, Ridge
        from sklearn.tree import DecisionTreeRegressor

        result = {
            "baseline": DummyRegressor(strategy="mean"),
            "median": DummyRegressor(strategy="median"),
            "linear_regression": LinearRegression(),
            "ridge": Ridge(random_state=config.SEED),
            "decision_tree": DecisionTreeRegressor(random_state=config.SEED),
            "random_forest": RandomForestRegressor(
                max_samples=.2, n_estimators=50, random_state=config.SEED, n_jobs=1
            ),
            "gradient_boosting": GradientBoostingRegressor(subsample=.35, random_state=config.SEED),
        }
        from lightgbm import LGBMRegressor
        from xgboost import XGBRegressor

        result["xgboost"] = XGBRegressor(n_jobs=2, random_state=config.SEED)
        result["lightgbm"] = LGBMRegressor(n_jobs=2, random_state=config.SEED,
                                            verbosity=-1, subsample_freq=1)
        return result
    raise ValueError(config.TASK)


def quantile_candidates():
    from lightgbm import LGBMRegressor
    return {q: LGBMRegressor(objective="quantile", alpha=q, n_estimators=200,
                            random_state=config.SEED, n_jobs=2, verbosity=-1)
            for q in (.1, .5, .9)}
