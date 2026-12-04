import os

from hec_1Dsteady_pipeline.project_files import HEC_ENCODING
from hec_1Dsteady_pipeline.settings import MAX_FILE_NUMBER


def _register_file_in_prj(prj_path, key, letter, label):
    """
    Adds the next free '<key><letter>##' entry to the .prj, dropping
    references to files that don't exist in the folder. Returns the new
    extension (e.g. 'g05').
    """
    with open(prj_path, 'r', newline='', encoding=HEC_ENCODING) as f:
        lines = f.readlines()

    project_dir = os.path.dirname(prj_path)
    prj_base = os.path.splitext(os.path.basename(prj_path))[0]

    numbers = []
    clean_lines = []

    for line in lines:
        if line.startswith(key):
            ext = line.split('=', 1)[1].strip()
            if os.path.exists(os.path.join(project_dir, f"{prj_base}.{ext}")):
                try:
                    numbers.append(int(ext[1:]))
                except ValueError:
                    pass
                clean_lines.append(line)
            else:
                print(f"    Removing missing {label} reference: {ext}")
        else:
            clean_lines.append(line)

    next_num = max(numbers) + 1 if numbers else 1
    if next_num > MAX_FILE_NUMBER:
        raise ValueError(
            f"{os.path.basename(prj_path)} already uses {label} number {next_num - 1}; "
            f"HEC-RAS allows at most {MAX_FILE_NUMBER}."
        )
    new_ext = f'{letter}{next_num:02d}'

    insert_idx = 0
    for idx, line in enumerate(clean_lines):
        if line.startswith(key):
            insert_idx = idx

    clean_lines.insert(insert_idx + 1, f'{key}{new_ext}\r\n')

    with open(prj_path, 'w', newline='', encoding=HEC_ENCODING) as f:
        f.writelines(clean_lines)

    print(f"    Registered new {label} file: {new_ext}")
    return new_ext


def register_geometry_in_prj(prj_path):
    return _register_file_in_prj(prj_path, 'Geom File=', 'g', 'geometry')


def register_plan_in_prj(prj_path):
    return _register_file_in_prj(prj_path, 'Plan File=', 'p', 'plan')


def set_current_plan_in_prj(prj_path, plan_ext):
    with open(prj_path, 'r', newline='', encoding=HEC_ENCODING) as f:
        lines = f.readlines()

    for idx, line in enumerate(lines):
        if line.startswith('Current Plan='):
            lines[idx] = f'Current Plan={plan_ext}\r\n'
            break
    else:
        lines.insert(0, f'Current Plan={plan_ext}\r\n')

    with open(prj_path, 'w', newline='', encoding=HEC_ENCODING) as f:
        f.writelines(lines)
