from hec_1Dsteady_pipeline.project_files import file_number
from hec_1Dsteady_pipeline.settings import MAX_FILE_NUMBER


def calc_available_slots(base_geom_path, base_plan_path):
    """
    Returns (available_slots, highest_base_number). Every scenario needs
    one new geometry number AND one new plan number, each numbered after
    its base file and capped at 99 -- so the limit comes from whichever
    base file has the higher number.
    """
    highest = max(file_number(base_geom_path), file_number(base_plan_path))
    return MAX_FILE_NUMBER - highest, highest


def make_batches(reach_specs, available_slots):
    """
    Packs reaches into batches so each batch's TOTAL scenario count
    (sed_depths x n_values, summed across every reach in that batch)
    stays within available_slots.
    """
    batches = []
    current_batch = []
    current_count = 0

    for reach in reach_specs:
        scenario_count = len(reach['sed_depths']) * len(reach['n_values'])

        if scenario_count > available_slots:
            raise ValueError(
                f"Reach '{reach['mg_reach_name']}' needs {scenario_count} scenarios "
                f"({len(reach['sed_depths'])} sediment x {len(reach['n_values'])} roughness), "
                f"which exceeds the {available_slots} available geometry/plan slots in a "
                f"single batch. Reduce the number of sediment or roughness values for "
                f"this reach."
            )

        if current_count + scenario_count > available_slots:
            batches.append(current_batch)
            current_batch = []
            current_count = 0

        current_batch.append(reach)
        current_count += scenario_count

    if current_batch:
        batches.append(current_batch)

    return batches
