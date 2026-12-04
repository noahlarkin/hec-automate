"""
Tests whether Output_NodeOutput stays correct across MULTIPLE plans in
one continuous session -- not just for one isolated plan (already
confirmed working). This is the specific failure mode that made us
switch to HDF-based extraction in the first place (Output_ReachOutput
returning stale results from a previous plan).

Usage:
    python test_node_output_multiplan.py "C:\\...\\Batch1\\LionsCreek.prj" PLAN_TITLE_1 PLAN_TITLE_2
"""
import sys
import win32com.client

WSEL = 2

# a handful of node codes spanning the reach, including one of the
# previously-missing tail stations, to check across both plans
CHECK_CODES = [1, 50, 91, 127, 130, 138]


def get_wsel_for_codes(RC, river_id, reach_id, codes):
    results = {}
    for code in codes:
        try:
            value_result = RC.Output_NodeOutput(river_id, reach_id, code, 0, 1, WSEL)
            wsel = value_result[0] if isinstance(value_result, tuple) else value_result
        except Exception as e:
            wsel = f"ERROR: {e}"
        results[code] = wsel
    return results


def main():
    if len(sys.argv) < 4:
        print("Usage: python test_node_output_multiplan.py <path_to_.prj> <plan_title_1> <plan_title_2>")
        return

    prj_path = sys.argv[1]
    plan_a = sys.argv[2]
    plan_b = sys.argv[3]

    river_id = 1
    reach_id = 1

    RC = win32com.client.Dispatch("RAS60.HECRASController")
    print(f"Opening: {prj_path}")
    RC.Project_Open(prj_path)

    print(f"\n--- Plan A: {plan_a} ---")
    RC.Plan_SetCurrent(plan_a)
    RC.PlanOutput_SetCurrent(plan_a)
    results_a = get_wsel_for_codes(RC, river_id, reach_id, CHECK_CODES)
    for code, wsel in results_a.items():
        print(f"  code {code}: WSEL = {wsel}")

    print(f"\n--- Plan B: {plan_b} (same session, no reopen) ---")
    RC.Plan_SetCurrent(plan_b)
    RC.PlanOutput_SetCurrent(plan_b)
    results_b = get_wsel_for_codes(RC, river_id, reach_id, CHECK_CODES)
    for code, wsel in results_b.items():
        print(f"  code {code}: WSEL = {wsel}")

    print(f"\n=== Comparison ===")
    identical_count = 0
    for code in CHECK_CODES:
        same = results_a[code] == results_b[code]
        if same:
            identical_count += 1
        print(f"  code {code}: A={results_a[code]}  B={results_b[code]}  {'SAME' if same else 'different'}")

    print(f"\n{identical_count} / {len(CHECK_CODES)} codes returned identical values across the two plans.")
    if identical_count == len(CHECK_CODES):
        print("WARNING: all identical -- this may mean Output_NodeOutput has the same stale-plan issue.")
    else:
        print("At least some values differ -- Output_NodeOutput appears to track plan switches correctly.")

    RC.QuitRAS()


if __name__ == "__main__":
    main()