import os
from datetime import date
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st
from api_client import EnergyFlowClient

st.set_page_config(page_title="EnergyFlow AI", layout="wide")
client = EnergyFlowClient()

MLFLOW_UI_URL = os.getenv("MLFLOW_UI_URL", os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))

page = st.sidebar.radio(
    "Navigation",
    [
        "Overview",
        "Energy Analytics",
        "Forecasting",
        "Model Performance",
        "Batch Prediction",
        "Model Registry",
    ],
)

if page == "Overview":
    st.title("EnergyFlow AI — Overview")
    try:
        h_code, _ = client.health()
        r_code, r_data = client.ready()
        api_status = "Online" if h_code == 200 else f"HTTP {h_code}"
        version = r_data.get("model_version", "N/A") if r_code == 200 else "Indisponible"
    except Exception:
        api_status = "Hors ligne"
        version = "N/A"

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Statut API", api_status)
    c2.metric("Modèle Champion", version)
    c3.metric("Horizon", "24h")
    try:
        code, buildings = client.buildings()
        count = len(buildings.get("buildings", [])) if code == 200 else 0
    except Exception:
        count = 0
    c4.metric("Bâtiments connus", count)
    try:
        code, metrics = client.model_metrics()
        if code == 200:
            mae = metrics.get("test", {}).get("mae")
            coverage = metrics.get("test", {}).get("coverage")
            c1, c2 = st.columns(2)
            c1.metric("MAE test", "N/A" if mae is None else f"{mae:.3f}")
            c2.metric("Couverture test", "N/A" if coverage is None else f"{coverage:.1%}")
    except Exception:
        pass
    st.info("Les données historiques sont chargées exclusivement via l'API FastAPI.")

elif page == "Energy Analytics":
    st.title("Energy Analytics")
    try:
        code, building_data = client.buildings()
        buildings = building_data.get("buildings", []) if code == 200 else []
    except Exception:
        buildings = []
    building_id = st.selectbox("Bâtiment", buildings) if buildings else st.text_input("Identifiant du bâtiment")
    col1, col2 = st.columns(2)
    start_date = col1.date_input("Début", value=None)
    end_date = col2.date_input("Fin", value=None)
    granularity = st.selectbox("Granularité", ["Horaire", "Journalière", "Mensuelle"])
    if st.button("Analyser") and building_id:
        code, data = client.history(
            building_id,
            start_date.isoformat() if start_date else None,
            end_date.isoformat() if end_date else None,
            limit=5000,
        )
        if code == 200 and data.get("data"):
            df = pd.DataFrame(data["data"])
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df = df.set_index("timestamp")
            if granularity == "Journalière":
                df = df.resample("D").sum(numeric_only=True)
            elif granularity == "Mensuelle":
                df = df.resample("ME").sum(numeric_only=True)
            st.plotly_chart(
                px.line(df.reset_index(), x="timestamp", y="consumption", title="Consommation"),
                use_container_width=True,
            )
            c1, c2, c3 = st.columns(3)
            c1.metric("Total observé", f"{df['consumption'].sum():.2f} kWh")
            c2.metric("Moyenne", f"{df['consumption'].mean():.2f} kWh")
            c3.metric("Pic", f"{df['consumption'].max():.2f} kWh")
            if "temperature" in df:
                st.plotly_chart(
                    px.scatter(df.reset_index(), x="temperature", y="consumption",
                               title="Consommation vs température"),
                    use_container_width=True,
                )
        else:
            st.warning(f"Aucune donnée disponible (HTTP {code}).")

elif page == "Forecasting":
    st.title("Forecasting — Prévision 24h")
    try:
        code, building_data = client.buildings()
        buildings = building_data.get("buildings", []) if code == 200 else []
    except Exception:
        buildings = []
    building_id = st.selectbox("Bâtiment", buildings) if buildings else st.text_input("Bâtiment")
    forecast_date = st.date_input("Date de prévision")
    uploaded = st.file_uploader("Historique CSV (timestamp, meter_reading)", type=["csv"])

    if st.button("Vérifier l'historique") and building_id:
        code, history = client.history(building_id, limit=5000)
        if code == 200:
            st.success(f"{history.get('total', len(history.get('data', [])))} observations disponibles")
            st.dataframe(pd.DataFrame(history.get("data", [])))
        else:
            st.warning(f"Historique indisponible (HTTP {code}).")

    if st.button("Lancer la prévision") and building_id:
        if uploaded is not None:
            df_hist = pd.read_csv(uploaded)
            history = df_hist.to_dict(orient="records")
        else:
            code, history_response = client.history(building_id, limit=5000)
            if code != 200:
                st.error("L'historique réel n'est pas disponible via l'API.")
                history = None
            else:
                history = history_response.get("data", [])
        if not history:
            st.error("Aucune donnée historique disponible.")
            st.stop()
        payload = {
            "building_id": building_id,
            "forecast_date": str(forecast_date),
            "unit": "kWh",
            "history": history,
        }
        code, resp = client.predict(payload)
        if code == 200:
            df_pred = pd.DataFrame(resp["predictions"])
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=df_pred["timestamp"], y=df_pred["q90"], mode="lines", name="Q90", line=dict(width=0)))
            fig.add_trace(go.Scatter(x=df_pred["timestamp"], y=df_pred["q10"], mode="lines", name="Q10–Q90", fill="tonexty", line=dict(width=0)))
            fig.add_trace(go.Scatter(x=df_pred["timestamp"], y=df_pred["prediction"], mode="lines+markers", name="Prédiction centrale"))
            fig.update_layout(title=f"Prévision 24h — {building_id}", yaxis_title="kWh")
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(df_pred)
            st.download_button(
                "Exporter CSV",
                df_pred.to_csv(index=False).encode("utf-8"),
                file_name=f"forecast_{building_id}_{forecast_date}.csv",
            )
        else:
            st.error(f"Erreur HTTP {code}: {resp.get('detail')}")

elif page == "Model Performance":
    st.title("Model Performance")
    try:
        code, metrics = client.model_metrics()
        if code == 200:
            st.subheader("Validation")
            st.json(metrics.get("validation", {}))
            st.subheader("Test")
            st.json(metrics.get("test", {}))
            st.subheader("Amélioration vs Baseline")
            st.json(metrics.get("baseline_improvement", {}))
            test_metrics = metrics.get("test", {})
            labels = [key for key in ("mae", "rmse", "r2", "pinball_loss", "coverage") if key in test_metrics]
            if labels:
                fig = px.bar(
                    x=labels,
                    y=[test_metrics[label] for label in labels],
                    title="Métriques test disponibles",
                )
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning(f"Modèle indisponible (HTTP {code}).")
    except Exception:
        st.error("Impossible de joindre l'API FastAPI.")

elif page == "Batch Prediction":
    st.title("Batch Prediction")
    st.write("Importez jusqu'à 50 demandes au format JSON ou CSV.")
    uploaded = st.file_uploader("Fichier batch", type=["csv", "json"])
    if uploaded is not None:
        try:
            if uploaded.name.lower().endswith(".csv"):
                batch_df = pd.read_csv(uploaded)
                requests = batch_df.to_dict(orient="records")
            else:
                import json
                requests = json.load(uploaded)
            if isinstance(requests, dict) and "requests" in requests:
                requests = requests["requests"]
            if not isinstance(requests, list):
                st.error("Le fichier doit contenir une liste de demandes.")
            elif len(requests) > 50:
                st.error("Le lot dépasse la limite de 50 demandes.")
            else:
                st.dataframe(pd.DataFrame(requests))
                if st.button("Valider et prédire"):
                    code, response = client.predict_batch({"requests": requests})
                    if code == 200:
                        rows = []
                        for item in response["results"]:
                            if item["status"] == "ok":
                                for prediction in item["data"]["predictions"]:
                                    rows.append({"index": item["index"], **prediction})
                            else:
                                rows.append({"index": item["index"], "error": item["error"]})
                        result_df = pd.DataFrame(rows)
                        st.dataframe(result_df)
                        st.download_button(
                            "Exporter les résultats",
                            result_df.to_csv(index=False).encode("utf-8"),
                            file_name="energyflow_batch_predictions.csv",
                        )
                    else:
                        st.error(f"Erreur HTTP {code}: {response.get('detail')}")
        except Exception as exc:
            st.error(f"Import invalide: {exc}")

elif page == "Model Registry":
    st.title("Model Registry")
    st.markdown(f"[Ouvrir l'interface MLflow]({MLFLOW_UI_URL})")
    try:
        code, info = client.model_info()
        if code == 200:
            st.json(info)
        else:
            st.warning(f"Modèle champion indisponible (HTTP {code}).")
    except Exception:
        st.error("Impossible de joindre l'API FastAPI.")
