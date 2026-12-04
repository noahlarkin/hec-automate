"""
Compares the full Node Info list (every node: cross-sections AND
structures) against Cross Section Attributes (the filtered list our
extraction reads), to see exactly which stations are excluded and
what type of node they actually are.

Usage:
    python compare_node_info.py "C:\\hec-automate\\models\\Lions\\Batch1\\LionsCreek.p02.hdf"
"""
import sys
import h5py

NODE_INFO_PATH = "Results/Steady/Output/Geometry Info/Node Info"
ATTRIBUTES_PATH = "Results/Steady/Output/Geometry Info/Cross Section Attributes"


def main():
    if len(sys.argv) < 2:
        print("Usage: python compare_node_info.py <path_to_plan.hdf>")
        return

    hdf_path = sys.argv[1]

    with h5py.File(hdf_path, "r") as f:
        node_info_raw = f[NODE_INFO_PATH][:]
        attrs = f[ATTRIBUTES_PATH][:]

    xs_stations = set(a["Station"].decode().strip() for a in attrs)

    print(f"Node Info entries: {len(node_info_raw)}")
    print(f"Cross Section Attributes entries: {len(attrs)}")
    print()

    print("=== Full Node Info decoded (raw string per node) ===")
    print("(Looking for a Station value and a Type/Node-Type indicator in each)\n")

    excluded = []
    for i, raw in enumerate(node_info_raw):
        decoded = raw.decode(errors="replace").strip()
        print(f"[{i}] {decoded}")

    print()
    print("=== Stations in Node Info but NOT in Cross Section Attributes ===")
    # Node Info's exact field layout is unknown -- print everything above,
    # then also try a naive substring check against known XS stations so
    # we can eyeball which raw entries correspond to the missing ones.
    for i, raw in enumerate(node_info_raw):
        decoded = raw.decode(errors="replace").strip()
        found_station = None
        for st in xs_stations:
            if st and st in decoded:
                found_station = st
                break
        if found_station is None:
            print(f"  [{i}] NOT MATCHED to any Cross Section Attributes station: {decoded}")


if __name__ == "__main__":
    main()