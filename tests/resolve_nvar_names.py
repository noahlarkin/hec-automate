"""
Resolves every nVar code in config.NVAR_LIST to its real HEC-RAS
variable name, using the static Output_Variables() lookup table.

This is safe to use even though we've moved extraction to reading
.hdf files directly -- Output_Variables() is just a name lookup, not
per-plan computed output, so it isn't affected by the stale-results
bug that Output_ReachOutput had.

Usage:
    python resolve_nvar_names.py "C:\\hec-automate\\models\\Lions\\Batch1\\LionsCreek.prj"
"""
import sys
import win32com.client

NVAR_LIST = [1, 2, 4, 5, 9, 10, 14, 29, 32, 47, 62, 150, 151, 152, 153,
             196, 199, 200, 201, 202, 205, 206, 207, 226]


def main():
    if len(sys.argv) < 2:
        print("Usage: python resolve_nvar_names.py <path_to_any_valid.prj>")
        return

    prj_path = sys.argv[1]

    RC = win32com.client.Dispatch("RAS60.HECRASController")
    print(f"Opening: {prj_path}")
    RC.Project_Open(prj_path)

    var_result = RC.Output_Variables(0, None, None)
    var_names = var_result[1]

    print(f"\nTotal variable names returned: {len(var_names)}\n")
    print(f"{'nVar':>6}  {'Variable Name':<30}")
    print("-" * 40)
    for nvar in NVAR_LIST:
        try:
            name = var_names[nvar - 1].strip()
        except (IndexError, TypeError):
            name = "*** NOT FOUND ***"
        print(f"{nvar:>6}  {name:<30}")

    RC.QuitRAS()


if __name__ == "__main__":
    main()