"""
Reads Water Surface directly from HDF for a few already-computed plans
and prints them side by side, so we can see immediately -- with zero
recompute -- whether the data already on disk varies correctly by
scenario, independent of anything COM's live session is doing.

Usage:
    python compare_hdf_wsel.py "C:\\hec-automate\\models\\Lions\\Batch1"
"""
import sys
import os
import h5py

WS_PATH = "Results/Steady/Output/Output Blocks/Base Output/Steady Profiles/Cross Sections/Water Surface"
ATTR_PATH = "Results/Steady/Output/Geometry Info/Cross Section Attributes"


def read_wsel(hdf_path):
    with h5py.File(hdf_path, "r") as f:
        ws = f[WS_PATH][0]  # shape (127,) after dropping the profile dimension
        attrs = f[ATTR_PATH][:]
        stations = [a["Station"].decode().strip() for a in attrs]
    return stations, ws


def main():
    batch_dir = sys.argv[1] if len(sys.argv) > 1 else "."

    # compare a spread of scenarios: lowest sed/n, middle, highest sed/n
    candidates = ["LionsCreek.p02.hdf", "LionsCreek.p09.hdf", "LionsCreek.p17.hdf"]

    results = {}
    for fname in candidates:
        path = os.path.join(batch_dir, fname)
        if not os.path.exists(path):
            print(f"MISSING: {path}")
            continue
        stations, ws = read_wsel(path)
        results[fname] = (stations, ws)
        print(f"\n{fname}:")
        print(f"  first 5 stations = {stations[:5]}")
        print(f"  first 5 WSEL     = {list(ws[:5])}")

    if len(results) >= 2:
        names = list(results.keys())
        print(f"\n--- Comparing {names[0]} vs {names[-1]} ---")
        st_a, ws_a = results[names[0]]
        st_b, ws_b = results[names[-1]]
        if st_a != st_b:
            print("  WARNING: station lists differ, can't directly compare index-by-index")
        else:
            identical = all(a == b for a, b in zip(ws_a, ws_b))
            print(f"  All values identical? {identical}")
            diffs = [(i, a, b) for i, (a, b) in enumerate(zip(ws_a, ws_b)) if a != b]
            print(f"  Number of differing stations: {len(diffs)} / {len(ws_a)}")
            if diffs[:5]:
                print(f"  Sample differences (index, {names[0]}, {names[-1]}): {diffs[:5]}")


if __name__ == "__main__":
    main()