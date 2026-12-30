"""Exécuter depuis projet avec l'interpréteur de l'environnement ML."""
from pathlib import Path
import nbformat
from nbclient import NotebookClient

path = Path("notebooks/01_energy_eda.ipynb")
nb = nbformat.read(path, as_version=4)
NotebookClient(nb, timeout=300, kernel_name="python3").execute()
nbformat.write(nb, path)
