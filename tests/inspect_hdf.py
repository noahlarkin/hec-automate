"""
Standalone diagnostic: prints the full internal structure of a HEC-RAS
plan output .hdf file (groups, datasets, shapes, dtypes).

Usage:
    python inspect_hdf.py "C:\\hec-automate\\models\\Lions\\Batch1\\LionsCreek.p02.hdf"

Run this against ONE already-computed plan's .hdf file first. Paste the
full output back so we can see the real group/dataset paths and write
the actual extraction code against them, instead of guessing.
"""
import sys
import h5py


def print_tree(name, obj):
    if isinstance(obj, h5py.Dataset):
        print(f"  DATASET  {name}   shape={obj.shape}   dtype={obj.dtype}")
    else:
        print(f"  GROUP    {name}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python inspect_hdf.py <path_to_plan.hdf>")
        return

    hdf_path = sys.argv[1]
    print(f"Opening: {hdf_path}\n")

    with h5py.File(hdf_path, "r") as f:
        print("=== Top-level groups ===")
        for key in f.keys():
            print(f"  {key}")
        print()

        print("=== Full tree ===")
        f.visititems(print_tree)


if __name__ == "__main__":
    main()