"""
Prints every Water Surface Elevation value, for every cross-section,
across every already-computed plan .hdf file in a batch folder -- laid
out as one row per station, one column per plan, so real differences
(and their magnitude) are visible directly, not just a 5-value sample.

Usage:
    python full_wsel_table.py "C:\\hec-automate\\models\\Lions\\Batch1"

Optional: restrict to specific plans instead of scanning the whole folder:
    python full_wsel_table.py "C:\\hec-automate\\models\\Lions\\Batch1" p02 p05 p09 p13 p17
"""
import sys
import os
import glob
import h5py

WS_PATH = "Results/Steady/Output/Output Blocks/Base Output/Steady Profiles/Cross Sections/Water Surface"
ATTR_PATH = "Results/Steady/Output/Geometry Info/Cross Section Attributes"


def read_wsel(hdf_path):
    with h5py.File(hdf_path, "r") as f:
        ws = f[WS_PATH][0]  # shape (127,) after dropping the profile dimension
        attrs = f[ATTR_PATH][:]
        stations = [a["Station"].decode().strip() for a in attrs]
    return stations, [float(v) for v in ws]


def main():
    if len(sys.argv) < 2:
        print("Usage: python full_wsel_table.py <batch_dir> [plan_ext plan_ext ...]")
        return

    batch_dir = sys.argv[1]

    if len(sys.argv) > 2:
        plan_exts = sys.argv[2:]
        hdf_files = []
        for ext in plan_exts:
            matches = glob.glob(os.path.join(batch_dir, f"*.{ext}.hdf"))
            hdf_files.extend(matches)
    else:
        hdf_files = sorted(
            glob.glob(os.path.join(batch_dir, "*.p*.hdf")),
            key=lambda p: int(''.join(filter(str.isdigit, os.path.splitext(os.path.splitext(p)[0])[1])) or 0)
        )

    if not hdf_files:
        print(f"No plan .hdf files found in {batch_dir}")
        return

    print(f"Found {len(hdf_files)} plan .hdf file(s):")
    for f in hdf_files:
        print(f"  {os.path.basename(f)}")
    print()

    # read all files, keyed by plan label (e.g. "p02")
    plan_data = {}
    station_ref = None
    for path in hdf_files:
        fname = os.path.basename(path)
        plan_label = os.path.splitext(os.path.splitext(fname)[0])[1].lstrip('.')  # ".p02" -> "p02"
        stations, ws = read_wsel(path)
        plan_data[plan_label] = ws
        if station_ref is None:
            station_ref = stations
        elif station_ref != stations:
            print(f"WARNING: {fname} has a different station list than the first file -- "
                  f"results below may not align correctly for this file.")

    plan_labels = list(plan_data.keys())

    # print full table: one row per station, one column per plan
    header = "River_Sta".rjust(12) + "".join(p.rjust(14) for p in plan_labels)
    print(header)
    print("-" * len(header))
    for i, station in enumerate(station_ref):
        row = station.rjust(12)
        for label in plan_labels:
            row += f"{plan_data[label][i]:14.5f}"
        print(row)


if __name__ == "__main__":
    main()