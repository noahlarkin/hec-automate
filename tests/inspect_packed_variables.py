"""
Inspects the packed "Cross Section Variables" dataset (shape 1, 34, 127)
specifically, including any attributes attached to it or its parent
group -- these commonly hold the per-row variable name labels that a
plain tree listing doesn't show.

Usage:
    python inspect_packed_variables.py "C:\\hec-automate\\models\\Lions\\Batch1\\LionsCreek.p02.hdf"
"""
import sys
import h5py

TARGET_PATH = (
    "Results/Steady/Output/Output Blocks/Base Output/Steady Profiles/"
    "Cross Sections/Cross Section Variables"
)
PARENT_PATH = (
    "Results/Steady/Output/Output Blocks/Base Output/Steady Profiles/"
    "Cross Sections"
)


def main():
    if len(sys.argv) < 2:
        print("Usage: python inspect_packed_variables.py <path_to_plan.hdf>")
        return

    hdf_path = sys.argv[1]

    with h5py.File(hdf_path, "r") as f:
        if TARGET_PATH in f:
            ds = f[TARGET_PATH]
            print(f"Dataset: {TARGET_PATH}")
            print(f"  shape={ds.shape}  dtype={ds.dtype}")
            print(f"  attrs on dataset itself:")
            for key, val in ds.attrs.items():
                print(f"    {key!r} = {val!r}")
        else:
            print(f"NOT FOUND: {TARGET_PATH}")

        print()
        if PARENT_PATH in f:
            parent = f[PARENT_PATH]
            print(f"Parent group: {PARENT_PATH}")
            print(f"  attrs on parent group:")
            for key, val in parent.attrs.items():
                print(f"    {key!r} = {val!r}")

        # also dump attrs on every dataset/group in the whole file, in case
        # the labels live somewhere else entirely
        print()
        print("=== All attrs found anywhere in the file ===")
        def check_attrs(name, obj):
            if len(obj.attrs) > 0:
                print(f"  {name}:")
                for key, val in obj.attrs.items():
                    print(f"    {key!r} = {val!r}")
        f.visititems(check_attrs)


if __name__ == "__main__":
    main()