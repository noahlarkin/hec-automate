"""
Tests whether PlanOutput_SetMultiple -- built for multi-plan comparison
views -- actually forces a fresh reload of each plan's results, unlike
Plan_SetCurrent/PlanOutput_SetCurrent which have been confirmed to
return stale results across plans in one session.

Exact signature is undocumented publicly, so this tries a couple of
plausible calling conventions and reports what actually happens with
each, rather than assuming one is correct.

Usage:
    python test_setmultiple.py "C:\\...\\Batch1\\LionsCreek.prj" PLAN_TITLE_1 PLAN_TITLE_2
"""
import sys
import win32com.client

WSEL = 2


def try_get_wsel(RC, river_id, reach_id, code, label):
    try:
        value_result = RC.Output_NodeOutput(river_id, reach_id, code, 0, 1, WSEL)
        wsel = value_result[0] if isinstance(value_result, tuple) else value_result
    except Exception as e:
        wsel = f"ERROR: {e}"
    print(f"    [{label}] code {code}: WSEL = {wsel}")
    return wsel


def main():
    if len(sys.argv) < 4:
        print("Usage: python test_setmultiple.py <path_to_.prj> <plan_title_1> <plan_title_2>")
        return

    prj_path = sys.argv[1]
    plan_a = sys.argv[2]
    plan_b = sys.argv[3]
    river_id = 1
    reach_id = 1
    check_code = 91  # station 7783/similar mid-reach node, arbitrary but consistent

    RC = win32com.client.Dispatch("RAS60.HECRASController")
    print(f"Opening: {prj_path}\n")
    RC.Project_Open(prj_path)

    # --- Attempt 1: array of plan names ---
    print("=== Attempt 1: PlanOutput_SetMultiple([plan_a]) then query ===")
    try:
        result = RC.PlanOutput_SetMultiple((plan_a,), None)
        print(f"  PlanOutput_SetMultiple result: {result}")
    except Exception as e:
        print(f"  PlanOutput_SetMultiple RAISED: {e}")
    RC.Plan_SetCurrent(plan_a)
    wsel_a1 = try_get_wsel(RC, river_id, reach_id, check_code, "Plan A, attempt 1")

    print("\n=== Attempt 1: PlanOutput_SetMultiple([plan_b]) then query ===")
    try:
        result = RC.PlanOutput_SetMultiple((plan_b,), None)
        print(f"  PlanOutput_SetMultiple result: {result}")
    except Exception as e:
        print(f"  PlanOutput_SetMultiple RAISED: {e}")
    RC.Plan_SetCurrent(plan_b)
    wsel_b1 = try_get_wsel(RC, river_id, reach_id, check_code, "Plan B, attempt 1")

    print(f"\n--- Attempt 1 comparison: A={wsel_a1}  B={wsel_b1}  "
          f"{'SAME (no improvement)' if wsel_a1 == wsel_b1 else 'DIFFERENT (this worked!)'} ---\n")

    # --- Attempt 2: both plans passed together, then switch current within that set ---
    print("=== Attempt 2: PlanOutput_SetMultiple([plan_a, plan_b]) together, then switch between them ===")
    try:
        result = RC.PlanOutput_SetMultiple((plan_a, plan_b), None)
        print(f"  PlanOutput_SetMultiple result: {result}")
    except Exception as e:
        print(f"  PlanOutput_SetMultiple RAISED: {e}")

    RC.PlanOutput_SetCurrent(plan_a)
    wsel_a2 = try_get_wsel(RC, river_id, reach_id, check_code, "Plan A, attempt 2")

    RC.PlanOutput_SetCurrent(plan_b)
    wsel_b2 = try_get_wsel(RC, river_id, reach_id, check_code, "Plan B, attempt 2")

    print(f"\n--- Attempt 2 comparison: A={wsel_a2}  B={wsel_b2}  "
          f"{'SAME (no improvement)' if wsel_a2 == wsel_b2 else 'DIFFERENT (this worked!)'} ---")

    RC.QuitRAS()


if __name__ == "__main__":
    main()