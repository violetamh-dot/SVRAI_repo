############################ Libraries ############################
from pathlib import Path
import unicodedata
import re
from SVRAI_utils.utils import find_project_root, load_paths

############################ Functions ############################

def generate_report_structure(report_directory, sections):
    """
    Generate the directory structure for a report.
    """

    # Create the report directory if it does not exist
    if not report_directory:
        report_directory.mkdir(parents=True, exist_ok=True)

    # Create the main figures directory
    figures_directory = report_directory / "figures"
    figures_directory.mkdir(exist_ok=True)

    # Generate the .tex files and figures subdirectories
    for index, section in enumerate(sections):

        # Add a two-digit number to the section name
        # Example: 00_introduction
        numbered_name = f"{index:02d}_{section}"

        # Create the empty LaTeX section file
        tex_file = report_directory / f"{numbered_name}.tex"

        if not tex_file.exists():
            # Create an empty .tex file without overwriting existing files
            tex_file.touch()
            print(f"[CREATED] {tex_file.name}")
        else:
            print(f"[SKIPPED] {tex_file.name} already exists.")

        # Create the corresponding figures directory
        section_figures_directory = figures_directory / numbered_name
        if not section_figures_directory.exists():
            section_figures_directory.mkdir()
            print(f"[CREATED] figures/{numbered_name}/")
        else:
            print(f"[SKIPPED] figures/{numbered_name}/ already exists.")

############################ Main ############################

if __name__ == "__main__":

    ROOT = find_project_root()
    paths = load_paths(ROOT)

    REPORT_PATH = ROOT / paths["REPORT_PATH"]
    SECTIONS = ["introduccion", "marco_teorico", "diseño_sistema", "implementacion", "experimentos", "resultados_discusion", " conclusiones", "referencias_repositorio"]

    generate_report_structure(REPORT_PATH, SECTIONS)