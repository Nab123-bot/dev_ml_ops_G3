import json
import os
from datetime import date, timedelta

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from api_client import EnergyFlowClient
from history import InvalidHistoryError, read_history

st.set_page_config(page_title="EnergyFlow AI", layout="wide")
client = EnergyFlowClient()

# Adresses vues par le navigateur : différentes des adresses internes au réseau Docker.
MLFLOW_UI_URL = os.getenv("MLFLOW_PUBLIC_URL", "http://127.0.0.1:5000")
GRAFANA_UI_URL = os.getenv("GRAFANA_PUBLIC_URL", "")
MAX_BATCH_FILE = 5_000_000


def call(method, *args):
    """Appelle l'API. Une panne réseau devient un message, jamais une page d'erreur."""
    try:
        return method(*args)
    except httpx.TimeoutException:
        return 504, {"detail": "L'API n'a pas répondu à temps."}
    except httpx.HTTPError:
        return 0, {"detail": "Impossible de joindre l'API FastAPI."}


def show_error(code: int, body: dict) -> None:
    detail = body.get("detail")
    if isinstance(detail, list):  # erreurs de validation Pydantic
        detail = " ; ".join(f"{'.'.join(map(str, item['loc'][1:]))} : {item['msg']}" for item in detail[:3])
    st.error(f"Erreur HTTP {code} : {detail}" if code else detail)


def choose_building(key: str) -> tuple[str, dict]:
    code, body = call(client.buildings)
    known = {row["building_id"]: row for row in body.get("buildings", [])} if code == 200 else {}
    if known:
        name = st.selectbox("Bâtiment", list(known), key=key)
        return name, known[name]
    st.caption("Données BDG2 indisponibles : saisir l'identifiant du bâtiment.")
    return st.text_input("Identifiant du bâtiment", key=key), {}


def forecast_figure(rows: list[dict], title: str) -> go.Figure:
    data = pd.DataFrame(rows)
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(x=data["timestamp"], y=data["q90"], mode="lines", line={"width": 0}, showlegend=False,
                   hoverinfo="skip")
    )  # fmt: skip
    figure.add_trace(
        go.Scatter(x=data["timestamp"], y=data["q10"], mode="lines", name="Intervalle Q10-Q90",
                   fill="tonexty", line={"width": 0}, fillcolor="rgba(42,120,214,0.2)")
    )  # fmt: skip
    figure.add_trace(
        go.Scatter(x=data["timestamp"], y=data["prediction"], mode="lines+markers",
                   name="Prédiction centrale", line={"color": "rgb(42,120,214)"})
    )  # fmt: skip
    figure.update_layout(title=title, yaxis_title="kWh")
    return figure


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
    h_code, _ = call(client.health)
    r_code, r_data = call(client.ready)
    api_status = "Online" if h_code == 200 else (f"HTTP {h_code}" if h_code else "Hors ligne")
    c1, c2, c3 = st.columns(3)
    c1.metric("Statut API", api_status)
    c2.metric("Modèle Champion", r_data.get("model_version", "N/A") if r_code == 200 else "Indisponible")
    c3.metric("Horizon", "24h")
    b_code, b_data = call(client.buildings)
    if b_code == 200 and b_data["buildings"]:
        table = pd.DataFrame(b_data["buildings"])
        st.subheader(f"{len(table)} bâtiments, {int(table['observations'].sum())} heures mesurées")
        st.dataframe(table, hide_index=True)
    else:
        st.info("Données BDG2 indisponibles dans l'API.")

elif page == "Energy Analytics":
    st.title("Energy Analytics")
    building_id, info = choose_building("analytics")
    last = date.fromisoformat(info["last"][:10]) if info else date.today()
    c1, c2 = st.columns(2)
    start = c1.date_input("Du", last - timedelta(days=13))
    end = c2.date_input("Au", last)
    if st.button("Charger l'historique") and building_id:
        code, data = call(client.history, building_id, start, end, 5000)
        if code == 200 and data.get("data"):
            df = pd.DataFrame(data["data"])
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            st.line_chart(df.set_index("timestamp")["consumption"], y_label="kWh")
            st.caption(f"{len(df)} heures affichées sur {data['total']}.")
        elif code == 200:
            st.warning("Aucune mesure sur cette période.")
        else:
            show_error(code, data)

elif page == "Forecasting":
    st.title("Forecasting — Prévision 24h")
    building_id, info = choose_building("forecast")
    last = date.fromisoformat(info["last"][:10]) if info else date.today()
    forecast_date = st.date_input("Date de prévision", last)
    sources = ["Données BDG2 de l'API", "Fichier CSV"] if info else ["Fichier CSV"]
    source = st.radio("Historique", sources, horizontal=True)
    uploaded = None
    if source == "Fichier CSV":
        uploaded = st.file_uploader("Historique CSV (timestamp, consumption ou meter_reading)", type=["csv"])

    if st.button("Lancer la prévision") and building_id:
        payload = {"building_id": building_id, "forecast_date": str(forecast_date), "unit": "kWh"}
        try:
            if source == "Fichier CSV":
                if uploaded is None:
                    raise InvalidHistoryError("Choisir d'abord un fichier CSV.")
                payload["history"], building = read_history(uploaded, building_id)
                if building:
                    payload["building"] = building
            else:
                code, data = call(client.history, building_id, forecast_date - timedelta(days=14),
                                  forecast_date - timedelta(days=1), 500)  # fmt: skip
                if code != 200:
                    raise InvalidHistoryError(str(data.get("detail")))
                if not data["data"]:
                    raise InvalidHistoryError("Aucune mesure dans les 14 jours précédents.")
                payload["history"] = data["data"]
        except InvalidHistoryError as error:
            st.error(str(error))
        else:
            code, resp = call(client.predict, payload)
            if code == 200:
                for note in resp.get("warnings", []):
                    st.warning(note)
                df_pred = pd.DataFrame(resp["predictions"])
                st.plotly_chart(forecast_figure(resp["predictions"], f"Prévision 24h — {building_id}"))
                st.dataframe(df_pred, hide_index=True)
                st.download_button(
                    "Exporter CSV",
                    df_pred.to_csv(index=False).encode("utf-8"),
                    file_name=f"forecast_{building_id}_{forecast_date}.csv",
                )
            else:
                show_error(code, resp)

elif page == "Model Performance":
    st.title("Model Performance")
    code, metrics = call(client.model_metrics)
    if code == 200:
        test, gain = metrics["test"], metrics["baseline_improvement"].get("test")
        c1, c2, c3 = st.columns(3)
        c1.metric("MAE test", f"{test['mae']:.3f} kWh" if "mae" in test else "N/A")
        c2.metric("Gain vs baseline", f"{gain:.2%}" if gain is not None else "N/A")
        c3.metric("Couverture Q10-Q90", f"{test['coverage']:.2%}" if "coverage" in test else "N/A")
        st.subheader("Détail")
        st.dataframe(pd.DataFrame({"validation": metrics["validation"], "test": test}))
    else:
        show_error(code, metrics)
    if GRAFANA_UI_URL:
        st.markdown(f"[Suivi en production dans Grafana]({GRAFANA_UI_URL})")

elif page == "Batch Prediction":
    st.title("Batch Prediction")
    st.write("Importez un fichier JSON conforme à `BatchPredictRequest` (max 50 demandes).")
    batch = st.file_uploader("Demandes JSON", type=["json"])
    if st.button("Lancer le lot") and batch is not None:
        try:
            if batch.size > MAX_BATCH_FILE:
                raise ValueError("fichier trop volumineux (limite : 5 Mo)")
            payload = json.load(batch)
            if not isinstance(payload, dict):
                raise ValueError("objet JSON attendu")
        except ValueError as error:
            st.error(f"JSON invalide : {error}")
        else:
            code, resp = call(client.predict_batch, payload)
            if code == 200:
                st.write(f"{resp['succeeded']} réussies, {resp['failed']} refusées sur {resp['total']}.")
                st.dataframe(
                    pd.DataFrame(resp["results"])[
                        ["index", "building_id", "forecast_date", "status", "error"]
                    ],
                    hide_index=True,
                )
                rows = [
                    row for item in resp["results"] if item["data"] for row in item["data"]["predictions"]
                ]
                if rows:
                    st.download_button(
                        "Exporter CSV", pd.DataFrame(rows).to_csv(index=False).encode("utf-8"), "lot.csv"
                    )
            else:
                show_error(code, resp)

elif page == "Model Registry":
    st.title("Model Registry")
    st.markdown(f"[Ouvrir l'interface MLflow]({MLFLOW_UI_URL})")
    code, info = call(client.model_info)
    if code == 200:
        st.json(info)
    else:
        show_error(code, info)
