"""
Finds the HEC-RAS project and its base plan/geometry/flow files inside a
folder the user picks.
"""
import glob
import os
import re
from collections import namedtuple

ProjectFiles = namedtuple("ProjectFiles", "prj geom flow plan river_reaches")

# HEC-RAS text files are plain ANSI; latin-1 reads/writes every byte
# unchanged, so an unusual character in a title can never crash a run.
HEC_ENCODING = "latin-1"


def numbered_files(folder, prj_base, letter):
    """
    Returns [(ext, path), ...] for files named exactly <prj_base>.<letter>##
    (e.g. MyProject.g01), sorted by number. Ignores look-alikes such as
    MyProject.g01.hdf or MyProject.prj.
    """
    pattern = re.compile(rf"^{re.escape(prj_base)}\.{letter}(\d{{2}})$", re.IGNORECASE)
    found = []
    for filename in os.listdir(folder):
        match = pattern.match(filename)
        if match:
            found.append((f"{letter}{match.group(1)}", os.path.join(folder, filename)))
    found.sort(key=lambda pair: int(pair[0][1:]))
    return found


def file_number(path):
    """'C:/x/Proj.g07' -> 7"""
    ext = os.path.splitext(path)[1]
    return int(re.sub(r"\D", "", ext))


def read_key(path, key):
    """Returns the value of the first line starting with key (e.g. 'Plan Title='), or None."""
    try:
        with open(path, "r", encoding=HEC_ENCODING) as f:
            for line in f:
                if line.startswith(key):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return None


def read_river_reaches(geom_path):
    """Returns the distinct 'River / Reach' names defined in a geometry file."""
    reaches = []
    try:
        with open(geom_path, "r", encoding=HEC_ENCODING) as f:
            for line in f:
                if line.startswith("River Reach="):
                    parts = [p.strip() for p in line.split("=", 1)[1].split(",")]
                    name = " / ".join(p for p in parts if p)
                    if name not in reaches:
                        reaches.append(name)
    except OSError:
        pass
    return reaches


def _is_hecras_prj(path):
    # GIS projection files also use .prj -- a HEC-RAS project file always
    # starts with a "Proj Title=" line.
    try:
        with open(path, "r", encoding=HEC_ENCODING) as f:
            return "Proj Title=" in f.read(4000)
    except OSError:
        return False


def detect_project_files(project_folder):
    """
    Returns a ProjectFiles tuple. The base plan is the lowest-numbered
    plan (.p##); the base geometry and flow are the files that plan uses.
    Raises ValueError with a plain-English message if anything is off.
    """
    if not project_folder or not os.path.isdir(project_folder):
        raise ValueError("The project folder does not exist.")

    all_prj = glob.glob(os.path.join(project_folder, "*.prj"))
    prj_files = [p for p in all_prj if _is_hecras_prj(p)]
    if not prj_files:
        hint = " (GIS projection .prj files were found and ignored.)" if all_prj else ""
        raise ValueError(f"No HEC-RAS project (.prj) file found in this folder.{hint}")
    if len(prj_files) > 1:
        names = ", ".join(os.path.basename(p) for p in prj_files)
        raise ValueError(
            f"Found {len(prj_files)} HEC-RAS projects in this folder ({names}). "
            "Please select a folder containing exactly one project."
        )
    prj_path = prj_files[0]
    prj_base = os.path.splitext(os.path.basename(prj_path))[0]

    plans = numbered_files(project_folder, prj_base, "p")
    if not plans:
        raise ValueError(f"No plan file ({prj_base}.p##) found in this folder.")
    plan_path = plans[0][1]
    plan_name = os.path.basename(plan_path)

    def resolve(key, letter, label):
        ext = read_key(plan_path, key)
        if ext:
            if not ext.lower().startswith(letter):
                raise ValueError(
                    f"Base plan {plan_name} uses {label} file '{ext}', which isn't a steady "
                    f"{label} file. This tool only supports steady flow plans."
                )
            path = os.path.join(project_folder, f"{prj_base}.{ext}")
            if not os.path.exists(path):
                raise ValueError(
                    f"Base plan {plan_name} uses {prj_base}.{ext}, but that file is not "
                    f"in the project folder."
                )
            return path
        candidates = numbered_files(project_folder, prj_base, letter)
        if not candidates:
            raise ValueError(f"No {label} file ({prj_base}.{letter}##) found in this folder.")
        return candidates[0][1]

    geom_path = resolve("Geom File=", "g", "geometry")
    flow_path = resolve("Flow File=", "f", "flow")

    return ProjectFiles(
        prj=prj_path,
        geom=geom_path,
        flow=flow_path,
        plan=plan_path,
        river_reaches=read_river_reaches(geom_path),
    )
