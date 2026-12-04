from hec_1Dsteady_pipeline.project_files import HEC_ENCODING, numbered_files, read_key


def create_plan_file(base_plan_path, out_plan_path, plan_title, geom_ext):
    short_id = plan_title[-16:].strip() if len(plan_title) > 16 else plan_title

    with open(base_plan_path, 'r', newline='', encoding=HEC_ENCODING) as f:
        lines = f.readlines()

    with open(out_plan_path, 'w', newline='', encoding=HEC_ENCODING) as f:
        for line in lines:
            if line.startswith('Plan Title='):
                f.write(f'Plan Title={plan_title}\r\n')
            elif line.startswith('Short Identifier='):
                f.write(f'Short Identifier={short_id}\r\n')
            elif line.startswith('Program Version='):
                f.write('Program Version=6.00\r\n')
            elif line.startswith('Geom File='):
                f.write(f'Geom File={geom_ext}\r\n')
            elif line.startswith('Run HTab='):
                # Force hydraulic table rebuild from the current geometry on
                # every compute. Without this, HEC-RAS can compute against
                # cached hydraulic property tables carried over from the
                # base geometry, silently ignoring edited roughness/sediment
                # values even though the geometry file itself is correct.
                f.write('Run HTab= 1 \r\n')
            elif line.startswith('HDF Fixed Rows='):
                # With this enabled, HEC-RAS pre-allocates the results array
                # at a fixed size, silently truncating cross sections added
                # after that size was locked in. Force dynamic sizing.
                f.write('HDF Fixed Rows= 0 \r\n')
            else:
                f.write(line)

    print(f"    Plan file written to: {out_plan_path}")


def get_scenario_plans(batch_dir, prj_base):
    """Returns [(plan_ext, plan_title), ...] sorted by plan number."""
    plans = []
    for ext, path in numbered_files(batch_dir, prj_base, 'p'):
        title = read_key(path, 'Plan Title=')
        if title is not None:
            plans.append((ext, title))
    return plans


def get_existing_geometry_titles(batch_dir, prj_base):
    """Returns {geom_title: geom_ext} for every geometry file in batch_dir."""
    titles = {}
    for ext, path in numbered_files(batch_dir, prj_base, 'g'):
        title = read_key(path, 'Geom Title=')
        if title is not None and title not in titles:
            titles[title] = ext
    return titles


def find_unexpected_scenario_titles(batch_dir, prj_base, expected_titles):
    """
    Returns a sorted list of geometry titles present in batch_dir that the
    CURRENT HECSPECS would not produce -- files left over from a different
    run reusing the same folder.
    """
    existing = set(get_existing_geometry_titles(batch_dir, prj_base))
    return sorted(existing - set(expected_titles))
