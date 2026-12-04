"""
Tests whether Output_NodeOutput (per-node access) can retrieve output
for the 11 stations missing from the bulk Output_ReachOutput array /
HDF Cross Section Attributes -- specifically the tail stations that
were confirmed missing: 997, 736, 614, 445, 437, 423, 404, 370, 351,
342, 161.

Opens ONE already-computed plan fresh and walks every node (XS and
structures together) via Geometry_GetNodes, instead of relying on a
bulk array sized only for XS count.

Usage:
    python test_node_output.py "C:\\...\\Batch1\\LionsCreek.prj" LIONS_CREEK_REACH1_sed0.0ft_n0.035
"""
import sys
import win32com.client

WSEL = 2  # matches nVar=2 = "W.S. Elev", confirmed earlier via Output_Variables

MISSING_STATIONS = {"997", "736", "614", "445", "437", "423", "404", "370", "351", "342", "161"}


def main():
    if len(sys.argv) < 3:
        print("Usage: python test_node_output.py <path_to_.prj> <plan_title>")
        return

    prj_path = sys.argv[1]
    plan_title = sys.argv[2]

    RC = win32com.client.Dispatch("RAS60.HECRASController")
    print(f"Opening: {prj_path}")
    RC.Project_Open(prj_path)

    print(f"Setting current plan: {plan_title}")
    success = RC.Plan_SetCurrent(plan_title)
    print(f"  Plan_SetCurrent result: {success}")

    output_success = RC.PlanOutput_SetCurrent(plan_title)
    print(f"  PlanOutput_SetCurrent result: {output_success}")

    # get the river/reach numbers -- assuming one river, one reach, as
    # already confirmed for this project
    river_id = 1
    reach_result = RC.Geometry_GetReaches(river_id, None, None)
    print(f"\nGeometry_GetReaches raw result: {reach_result}")
    reach_id = 1  # single reach confirmed earlier

    node_result = RC.Geometry_GetNodes(river_id, reach_id, None, None, None)
    print(f"\nGeometry_GetNodes raw result length: {len(node_result)}")
    # expected: (success, n_nodes, ?, node_ids, node_types)
    node_ids = node_result[3]
    node_types = node_result[4]
    print(f"Total nodes from Geometry_GetNodes: {len(node_ids)}")

    print(f"\n{'Code':>5}  {'Station':>10}  {'Type':>6}  {'WSEL':>12}  {'Note':<20}")
    print("-" * 65)

    found_missing = []
    for i, (node_id, node_type) in enumerate(zip(node_ids, node_types)):
        code = i + 1  # node codes are 1-based
        station = str(node_id).strip()
        ntype = str(node_type).strip() or "XS"

        try:
            value_result = RC.Output_NodeOutput(river_id, reach_id, code, 0, 1, WSEL)
            wsel = value_result[0] if isinstance(value_result, tuple) else value_result
        except Exception as e:
            wsel = f"ERROR: {e}"

        note = ""
        if station in MISSING_STATIONS:
            note = "*** PREVIOUSLY MISSING ***"
            found_missing.append((station, wsel))

        print(f"{code:>5}  {station:>10}  {ntype:>6}  {str(wsel):>12}  {note:<20}")

    print(f"\n=== Summary: previously-missing stations ===")
    for station, wsel in found_missing:
        print(f"  Station {station}: WSEL = {wsel}")

    RC.QuitRAS()


if __name__ == "__main__":
    main()