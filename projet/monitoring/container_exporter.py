"""CPU, memoire et etat des conteneurs du projet, lus dans l'API Docker comme `docker stats`.

Remplace cAdvisor, qui ne voit aucun conteneur avec le stockage d'images containerd de Docker 29
(verifie : voir docs/rapport-sprints-9-10.md). N'envoie que des requetes GET.
"""

from __future__ import annotations

import http.client
import json
import logging
import os
import socket
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import psutil
from prometheus_client import CollectorRegistry, start_http_server
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, Metric
from prometheus_client.registry import Collector

logger = logging.getLogger("energyflow.containers")
SERVICE = "com.docker.compose.service"


class DockerConnection(http.client.HTTPConnection):
    """HTTP sur le socket Unix de Docker."""

    def __init__(self, path: str) -> None:
        super().__init__("docker", timeout=5)
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def docker_get(url: str):
    connection = DockerConnection(os.getenv("DOCKER_SOCKET", "/var/run/docker.sock"))
    try:
        connection.request("GET", url)
        response = connection.getresponse()
        body = response.read()
    finally:
        connection.close()
    if response.status != 200:
        raise OSError(f"API Docker : HTTP {response.status}")
    return json.loads(body)


def usage(stats: dict) -> tuple[float, float, float]:
    """(secondes CPU cumulees, memoire utilisee, limite). Meme calcul que `docker stats`."""
    memory = stats.get("memory_stats", {})
    detail = memory.get("stats", {})
    cache = detail.get("inactive_file", detail.get("total_inactive_file", 0))  # cgroup v2, puis v1
    cpu = stats.get("cpu_stats", {}).get("cpu_usage", {}).get("total_usage", 0) / 1e9
    return cpu, max(memory.get("usage", 0) - cache, 0), memory.get("limit", 0)


class ContainerCollector(Collector):
    def __init__(self, project: str, get=docker_get) -> None:
        self.project, self.get = project, get

    def _stats(self, container: dict) -> dict:
        if container["State"] != "running":
            return {}
        try:
            return self.get(f"/containers/{container['Id']}/stats?stream=false&one-shot=true")
        except (OSError, ValueError):  # conteneur arrete entre les deux appels
            return {}

    def collect(self) -> Iterator[Metric]:
        machine = GaugeMetricFamily(
            "energyflow_machine_memory_bytes", "Memoire de la machine", labels=["kind"]
        )
        memory = psutil.virtual_memory()
        machine.add_metric(["total"], memory.total)
        machine.add_metric(["used"], memory.total - memory.available)
        yield machine
        yield GaugeMetricFamily("energyflow_machine_cores", "Coeurs de la machine", psutil.cpu_count() or 1)
        times = psutil.cpu_times()
        busy = sum(times) - times.idle - getattr(times, "iowait", 0) - getattr(times, "guest", 0)
        yield CounterMetricFamily("energyflow_machine_cpu_seconds", "Secondes CPU actives", busy)

        available = GaugeMetricFamily("energyflow_docker_up", "1 si l'API Docker repond")
        try:
            query = quote(json.dumps({"label": [f"com.docker.compose.project={self.project}"]}))
            containers = self.get(f"/containers/json?all=true&filters={query}")
        except (OSError, ValueError) as error:
            logger.warning("API Docker injoignable : %s", type(error).__name__)
            available.add_metric([], 0)
            yield available
            return
        available.add_metric([], 1)
        yield available
        # Les travaux ponctuels (docker compose run) ne sont pas des services.
        containers = [c for c in containers if c["Labels"].get("com.docker.compose.oneoff") != "True"]
        cpu = CounterMetricFamily("energyflow_container_cpu_seconds", "Secondes CPU", labels=["service"])
        used = GaugeMetricFamily("energyflow_container_memory_bytes", "Memoire utilisee", labels=["service"])
        limit = GaugeMetricFamily(
            "energyflow_container_memory_limit_bytes", "Limite memoire", labels=["service"]
        )
        running = GaugeMetricFamily("energyflow_container_running", "1 si demarre", labels=["service"])
        healthy = GaugeMetricFamily(
            "energyflow_container_healthy", "1 si le healthcheck passe", labels=["service"]
        )
        with ThreadPoolExecutor(max_workers=8) as pool:
            for container, stats in zip(containers, pool.map(self._stats, containers), strict=True):
                name = [container["Labels"].get(SERVICE, "inconnu")]
                running.add_metric(name, container["State"] == "running")
                if "(" in container["Status"] and container["State"] == "running":
                    healthy.add_metric(name, "(healthy)" in container["Status"])
                if stats:
                    seconds, bytes_used, bytes_limit = usage(stats)
                    cpu.add_metric(name, seconds)
                    used.add_metric(name, bytes_used)
                    limit.add_metric(name, bytes_limit)
        yield from (cpu, used, limit, running, healthy)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    registry = CollectorRegistry()
    registry.register(ContainerCollector(os.getenv("COMPOSE_PROJECT", "energyflow")))
    start_http_server(9101, registry=registry)
    threading.Event().wait()


if __name__ == "__main__":
    main()
