import json
from pathlib import Path


def read_json(json_path: Path) -> dict:
    """Lee un archivo JSON y devuelve su contenido como diccionario."""
    with json_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def find_project_root(start: Path | None = None) -> Path:
    """Sube por los directorios hasta encontrar pyproject.toml.

    Devuelve la carpeta que lo contiene (la raíz del proyecto).
    """
    if start is None:
        try:
            # En un script .py: partimos de la carpeta del propio archivo
            start = Path(__file__).resolve().parent
        except NameError:
            # En Jupyter / REPL __file__ no existe: partimos del directorio de trabajo
            start = Path.cwd().resolve()

    # Probamos el directorio de partida y luego todos sus padres, de abajo hacia arriba
    for candidate in (start, *start.parents):
        if (candidate / "pyproject.toml").exists():
            return candidate

    # Si llegamos a la raíz del disco sin encontrarlo, falla con un error claro
    raise FileNotFoundError("Could not find project root")


def load_paths(root: Path) -> dict[str, Path]:
    """Carga paths.json y convierte cada ruta en un Path absoluto.

    Las rutas relativas se interpretan respecto a la raíz del proyecto.
    """
    raw = read_json(root / "paths.json")  # {"NOMBRE": "ruta como string", ...}
    paths = {}
    for key, value in raw.items():
        p = Path(value)  # el JSON solo guarda strings: los pasamos a Path
        # Si ya es absoluta se deja tal cual; si es relativa se ancla a la raíz
        # y se normaliza (resuelve ".." y similares)
        paths[key] = p if p.is_absolute() else (root / p).resolve()
    return paths