import re

from hec_1Dsteady_pipeline.project_files import HEC_ENCODING


def parse_flow_profiles(flow_path):
    """
    Reads a HEC-RAS steady flow file (.f##) and returns a list of
    (profile_index, profile_name) tuples, 1-indexed, matching the order
    HEC-RAS uses internally for profile numbering.

    Expects:
        Number of Profiles= N
        Profile Names=Name1,Name2,...,NameN
    """
    with open(flow_path, 'r', encoding=HEC_ENCODING) as f:
        lines = f.readlines()

    num_profiles = None
    profile_names = None

    for line in lines:
        if line.startswith('Number of Profiles='):
            num_profiles = int(line.strip().split('=')[1].strip())
        elif line.startswith('Profile Names='):
            names_str = line.strip().split('=', 1)[1]
            profile_names = [n.strip() for n in names_str.split(',')]

    if num_profiles is None or profile_names is None:
        raise ValueError(
            f"Could not find 'Number of Profiles=' and/or 'Profile Names=' in {flow_path}"
        )

    if len(profile_names) != num_profiles:
        raise ValueError(
            f"Profile count mismatch in {flow_path}: 'Number of Profiles=' says "
            f"{num_profiles}, but 'Profile Names=' lists {len(profile_names)} names."
        )

    return [(i + 1, name) for i, name in enumerate(profile_names)]


_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_for_filename(name):
    """Spaces and characters Windows doesn't allow in file names become '_'."""
    cleaned = _INVALID_FILENAME_CHARS.sub('_', name.strip()).replace(' ', '_')
    return cleaned.rstrip('. ') or '_'
