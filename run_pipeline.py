"""
HEC-AUTOMATE pipeline: builds scenario geometry/plan files, computes them
in HEC-RAS through its COM interface, and writes combined results CSVs.

Normally started by the GUI (app.py / HEC-AUTOMATE.exe) as a separate
process, so a run can be stopped without freezing the window:

    HEC-AUTOMATE.exe --pipeline --run-name NAME --project-folder DIR
                     --hecspecs FILE.csv [--output DIR] [--stop-file FILE]

It can also be run directly during development:

    python run_pipeline.py --run-name NAME --project-folder DIR --hecspecs FILE.csv
"""
import argparse
import csv
import itertools
import os
import sys
import time
import traceback

_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from hec_1Dsteady_pipeline import settings
from hec_1Dsteady_pipeline.batching import calc_available_slots, make_batches
from hec_1Dsteady_pipeline.com_extract import FIELDNAMES, extract_and_write_scenario_table
from hec_1Dsteady_pipeline.flow_parser import parse_flow_profiles, sanitize_for_filename
from hec_1Dsteady_pipeline.folder_setup import setup_batch_folder
from hec_1Dsteady_pipeline.geometry_editor import modify_geometry_scenario
from hec_1Dsteady_pipeline.hecspecs import load_reach_specs, scenario_title
from hec_1Dsteady_pipeline.plan_editor import (
    create_plan_file, find_unexpected_scenario_titles,
    get_existing_geometry_titles, get_scenario_plans,
)
from hec_1Dsteady_pipeline.prj_editor import (
    register_geometry_in_prj, register_plan_in_prj, set_current_plan_in_prj,
)
from hec_1Dsteady_pipeline.project_files import detect_project_files, read_key

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_STOPPED = 2


class StopRequested(Exception):
    """The user pressed Stop in the GUI."""


def _stop_requested(stop_file):
    return bool(stop_file) and os.path.exists(stop_file)


def _interpret_compute_result(result):
    """
    Compute_CurrentPlan(nmsg, msgs, blocking) comes back from pywin32 as
    (success, nmsg, messages). Returns (success, [message, ...]).
    """
    if isinstance(result, tuple):
        success = bool(result[0]) if result else False
        messages = result[2] if len(result) > 2 and result[2] else ()
    else:
        success = bool(result)
        messages = ()
    if isinstance(messages, str):
        messages = [messages]
    return success, [str(m).strip() for m in messages if str(m).strip()]


def _write_results_csv(path, fieldnames, rows):
    """
    Writes the combined CSV. If the file is open in Excel (locked), writes
    a timestamped copy next to it instead of losing the results.
    """
    try:
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(rows)
        return path
    except PermissionError:
        stem, ext = os.path.splitext(path)
        alt_path = f"{stem}_{time.strftime('%Y%m%d_%H%M%S')}{ext}"
        print(f"WARNING: {os.path.basename(path)} is open in another program (Excel?). "
              f"Writing to {os.path.basename(alt_path)} instead.")
        with open(alt_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(rows)
        return alt_path


def build_scenarios(batches, project, output_dir, stop_file):
    """
    PHASE 1: create each Batch folder and its scenario geometry/plan files.
    Already-built scenarios (from an earlier, interrupted run into the
    same output folder) are reused. Returns (scenario_metadata,
    titles_by_batch_dir).
    """
    reach_order = {}
    for batch in batches:
        for reach in batch:
            reach_order[reach['mg_reach_name']] = len(reach_order)

    scenario_metadata = {}
    titles_by_batch_dir = {}
    total_created = 0
    total_skipped = 0

    for batch_idx, batch in enumerate(batches, start=1):
        if _stop_requested(stop_file):
            raise StopRequested()

        batch_name = f"Batch{batch_idx}"
        batch_dir = os.path.join(output_dir, batch_name)

        print(f"\n{'=' * 60}")
        print(f"Setting up {batch_name} with {len(batch)} reach(es).")

        dest_prj, dest_geom, _dest_flow, dest_plan = setup_batch_folder(
            batch_dir, project.prj, project.geom, project.flow, project.plan
        )
        prj_base = os.path.splitext(os.path.basename(dest_prj))[0]

        # Every scenario title this batch should contain, worked out
        # before creating anything so leftovers from a different run can
        # be caught first.
        batch_titles = []
        for reach in batch:
            for sed_depth, n_value in itertools.product(reach['sed_depths'], reach['n_values']):
                title = scenario_title(reach['creek_name'], reach['mg_reach_name'], sed_depth, n_value)
                batch_titles.append(title)
                scenario_metadata[title] = {
                    'reach_order': reach_order[reach['mg_reach_name']],
                    'reach': reach['mg_reach_name'],
                    'sed_depth': sed_depth,
                    'n_value': n_value,
                    'top_of_bank': reach['top_of_bank'],
                    'rep_xs_station': reach['rep_xs_station'],
                }
        titles_by_batch_dir[batch_dir] = set(batch_titles)

        allowed_titles = set(batch_titles)
        base_geom_title = read_key(dest_geom, 'Geom Title=')
        if base_geom_title:
            allowed_titles.add(base_geom_title)

        unexpected = find_unexpected_scenario_titles(batch_dir, prj_base, allowed_titles)
        if unexpected:
            print(f"\n{batch_name} contains {len(unexpected)} geometry file(s) that don't match "
                  f"this HECSPECS file -- most likely left over from an earlier run with "
                  f"different inputs:")
            for title in unexpected:
                print(f"    - {title}")
            raise ValueError(
                f"{batch_dir} already contains scenarios from a different run. Choose a new, "
                f"empty output folder (or move the old Batch folders somewhere else) and run again."
            )

        existing_geoms = get_existing_geometry_titles(batch_dir, prj_base)
        existing_plans = {title: ext for ext, title in get_scenario_plans(batch_dir, prj_base)}

        for reach in batch:
            if _stop_requested(stop_file):
                raise StopRequested()

            print(f"\n  Reach: {reach['mg_reach_name']}  "
                  f"(DS station {reach['ds_station']} to US station {reach['us_station']})")
            reach_created = 0
            reach_skipped = 0

            for sed_depth, n_value in itertools.product(reach['sed_depths'], reach['n_values']):
                title = scenario_title(reach['creek_name'], reach['mg_reach_name'], sed_depth, n_value)

                if title in existing_plans:
                    print(f"    Already built, reusing: {title}")
                    reach_skipped += 1
                    continue

                print(f"    Creating: {title}")
                if title in existing_geoms:
                    # Geometry was written by an interrupted earlier run but
                    # its plan never was -- finish the job instead of skipping.
                    geom_ext = existing_geoms[title]
                    print(f"    Geometry already exists ({geom_ext}); creating its missing plan.")
                else:
                    geom_ext = register_geometry_in_prj(dest_prj)
                    modified = modify_geometry_scenario(
                        base_geom_path=dest_geom,
                        out_path=os.path.join(batch_dir, f"{prj_base}.{geom_ext}"),
                        ds_station=reach['ds_station'],
                        us_station=reach['us_station'],
                        sed_depth=sed_depth,
                        n_value=n_value,
                        title=title,
                    )
                    if modified == 0:
                        print(f"    WARNING: no cross sections fall between station "
                              f"{reach['ds_station']} and {reach['us_station']}. This scenario "
                              f"will be identical to the base model -- check DS_STATION/US_STATION.")
                    existing_geoms[title] = geom_ext

                plan_ext = register_plan_in_prj(dest_prj)
                create_plan_file(
                    base_plan_path=dest_plan,
                    out_plan_path=os.path.join(batch_dir, f"{prj_base}.{plan_ext}"),
                    plan_title=title,
                    geom_ext=geom_ext,
                )
                existing_plans[title] = plan_ext
                reach_created += 1

            print(f"    Reach complete: {reach_created} created, {reach_skipped} reused.")
            total_created += reach_created
            total_skipped += reach_skipped

    print(f"\nScenario files ready: {total_created} created, {total_skipped} reused.")
    return scenario_metadata, titles_by_batch_dir


def run(run_name, project_folder, hecspecs_path, output_dir=None, stop_file=None):
    started = time.time()
    output_dir = output_dir or project_folder

    print("=" * 60)
    print(f"  HEC-AUTOMATE run: {run_name}")
    print("=" * 60)

    project = detect_project_files(project_folder)
    print(f"\nProject : {project.prj}")
    print(f"Plan    : {os.path.basename(project.plan)}")
    print(f"Geometry: {os.path.basename(project.geom)}")
    print(f"Flow    : {os.path.basename(project.flow)}")
    if len(project.river_reaches) > 1:
        print(f"\nWARNING: the geometry contains {len(project.river_reaches)} river/reaches "
              f"({'; '.join(project.river_reaches)}). Results are extracted ONLY for the first "
              f"one: {project.river_reaches[0]}.")

    reach_specs = load_reach_specs(hecspecs_path)
    print(f"\nHECSPECS: {hecspecs_path}")
    print(f"  {len(reach_specs)} reach(es) found")

    available_slots, highest_base = calc_available_slots(project.geom, project.plan)
    batches = make_batches(reach_specs, available_slots)
    print(f"\nScenarios per batch can use file numbers {highest_base + 1}-{settings.MAX_FILE_NUMBER} "
          f"({available_slots} slots).")
    print(f"Total batches: {len(batches)}")
    for i, batch in enumerate(batches, start=1):
        names = ", ".join(r['mg_reach_name'] for r in batch)
        count = sum(len(r['sed_depths']) * len(r['n_values']) for r in batch)
        print(f"  Batch {i}: {names} ({count} scenarios)")

    profiles = parse_flow_profiles(project.flow)
    print(f"\nFlow profiles in {os.path.basename(project.flow)}:")
    for profile_index, profile_name in profiles:
        print(f"  {profile_index}: {profile_name}")

    os.makedirs(output_dir, exist_ok=True)
    print(f"\nOutput folder: {output_dir}")

    # ---------------- PHASE 1: build files ----------------
    scenario_metadata, titles_by_batch_dir = build_scenarios(
        batches, project, output_dir, stop_file
    )

    # Work list for phase 2: only this run's scenario plans, once each.
    work = []
    for batch_dir, expected_titles in titles_by_batch_dir.items():
        dest_prj = os.path.join(batch_dir, os.path.basename(project.prj))
        prj_base = os.path.splitext(os.path.basename(dest_prj))[0]
        seen = set()
        for plan_ext, plan_title in get_scenario_plans(batch_dir, prj_base):
            if plan_title not in expected_titles:
                continue  # base plan, or a plan not in this HECSPECS
            if plan_title in seen:
                print(f"  NOTE: duplicate plan {plan_ext} for '{plan_title}' ignored.")
                continue
            seen.add(plan_title)
            work.append((batch_dir, dest_prj, plan_ext, plan_title))

    # ---------------- PHASE 2: compute + extract ----------------
    # Which plan HEC-RAS computes is controlled by writing "Current Plan="
    # into the .prj and re-opening the project for every plan, which
    # forces HEC-RAS to re-read it from disk.
    print(f"\n{'=' * 60}")
    print(f"Starting HEC-RAS to compute {len(work)} plan(s). This is the slow part.")

    try:
        import win32com.client  # imported here so file-building works without HEC-RAS
        RC = win32com.client.Dispatch(settings.RAS_COM_PROGID)
    except Exception as e:
        raise RuntimeError(
            f"Could not start HEC-RAS ({settings.RAS_COM_PROGID}). Make sure HEC-RAS 6.x is "
            f"installed on this computer and has been opened at least once. Details: {e}"
        )

    results_by_profile = {name: [] for _, name in profiles}
    failures = []
    computed = 0
    stopped = False
    fatal_error = None
    plan_times = []

    try:
        for i, (batch_dir, dest_prj, plan_ext, plan_title) in enumerate(work, start=1):
            if _stop_requested(stop_file):
                stopped = True
                print("\nStop requested -- not starting any more plans.")
                break

            eta = ""
            if plan_times:
                remaining = (sum(plan_times) / len(plan_times)) * (len(work) - i + 1)
                eta = f"  (about {remaining / 60:.0f} min remaining)"
            print(f"\n[{i}/{len(work)}] Computing {plan_title} ({plan_ext}){eta}")
            t0 = time.time()

            set_current_plan_in_prj(dest_prj, plan_ext)
            RC.Project_Open(dest_prj)
            RC.Compute_HideComputationWindow()
            success, messages = _interpret_compute_result(RC.Compute_CurrentPlan(0, None, True))

            if not success:
                print("    HEC-RAS reported that this compute FAILED. Messages from HEC-RAS:")
                for m in messages or ["(HEC-RAS returned no messages)"]:
                    print(f"      {m}")
                failures.append(f"{plan_title} -- compute failed")
                plan_times.append(time.time() - t0)
                continue
            computed += 1

            meta = scenario_metadata[plan_title]
            for profile_index, profile_name in profiles:
                try:
                    rows = extract_and_write_scenario_table(
                        RC, settings.RIVER_ID, settings.REACH_ID, plan_title, batch_dir,
                        profile_index, profile_name
                    )
                except Exception as e:
                    print(f"    EXTRACTION FAILED for profile '{profile_name}': {e}")
                    failures.append(f"{plan_title} [{profile_name}] -- extraction failed")
                    continue
                if not rows:
                    failures.append(f"{plan_title} [{profile_name}] -- no results")
                for row in rows:
                    row['REACH'] = meta['reach']
                    row['SED_DEPTH'] = meta['sed_depth']
                    row['N_VALUE'] = meta['n_value']
                    row['TOP_OF_BANK'] = meta['top_of_bank']
                    row['REP_XS_STATION'] = meta['rep_xs_station']
                    row['_reach_order'] = meta['reach_order']
                    results_by_profile[profile_name].append(row)

            plan_times.append(time.time() - t0)
            print(f"    Done in {plan_times[-1]:.0f} s")

    except Exception as e:
        fatal_error = e
        print(f"\nERROR while running HEC-RAS: {e}")
        print("Results computed so far will still be saved.")
    finally:
        try:
            RC.QuitRAS()
            print("\nHEC-RAS closed.")
        except Exception:
            print("\nNOTE: HEC-RAS could not be closed automatically. If 'Ras.exe' is still "
                  "running in Task Manager, end it before the next run.")

    # ---------------- Write combined results ----------------
    print(f"\n{'=' * 60}")
    id_cols = ['REACH', 'SED_DEPTH', 'N_VALUE', 'TOP_OF_BANK', 'REP_XS_STATION']
    fieldnames = id_cols + [c for c in FIELDNAMES if c not in id_cols]
    written = []
    safe_run_name = sanitize_for_filename(run_name)
    for _profile_index, profile_name in profiles:
        rows = results_by_profile[profile_name]
        if not rows:
            continue
        rows.sort(key=lambda r: (r['_reach_order'], r['SED_DEPTH'], r['N_VALUE']))
        path = os.path.join(
            output_dir, f"{sanitize_for_filename(profile_name)}_{safe_run_name}_ALL_RESULTS.csv"
        )
        written.append(_write_results_csv(path, fieldnames, rows))

    print(f"Plans computed: {computed} of {len(work)}")
    print(f"Elapsed time: {(time.time() - started) / 60:.1f} min")
    if written:
        print("\nResults files:")
        for path in written:
            print(f"    {path}")
    else:
        print("\nNo results were produced.")
    if failures:
        print(f"\nWARNING: {len(failures)} item(s) are missing from the results:")
        for item in failures:
            print(f"    - {item}")

    if fatal_error is not None:
        return EXIT_ERROR
    if stopped:
        return EXIT_STOPPED
    return EXIT_ERROR if failures or not written else EXIT_OK


def _ensure_stdout():
    """
    Make print() reach the GUI immediately. A packaged (windowed) exe
    may start with no sys.stdout at all, and when stdout is a pipe Python
    buffers it -- which showed up as long pauses in the GUI log.
    """
    if sys.stdout is None:
        try:
            import ctypes
            import msvcrt
            get_std_handle = ctypes.windll.kernel32.GetStdHandle
            get_std_handle.restype = ctypes.c_void_p
            handle = get_std_handle(-11)  # STD_OUTPUT_HANDLE
            if handle and handle != ctypes.c_void_p(-1).value:
                fd = msvcrt.open_osfhandle(handle, os.O_WRONLY)
                sys.stdout = open(fd, "w", encoding="utf-8", errors="replace", buffering=1)
        except Exception:
            pass
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w")
    else:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except Exception:
            pass
    sys.stderr = sys.stdout


def cli_main(argv):
    _ensure_stdout()
    parser = argparse.ArgumentParser(description="HEC-AUTOMATE pipeline")
    parser.add_argument("--run-name", required=True)
    parser.add_argument("--project-folder", required=True)
    parser.add_argument("--hecspecs", required=True)
    parser.add_argument("--output", default="")
    parser.add_argument("--stop-file", default="")
    args = parser.parse_args(argv)

    try:
        return run(
            run_name=args.run_name,
            project_folder=args.project_folder,
            hecspecs_path=args.hecspecs,
            output_dir=args.output or None,
            stop_file=args.stop_file or None,
        )
    except StopRequested:
        print("\nRun stopped by user before HEC-RAS computing began.")
        return EXIT_STOPPED
    except (ValueError, RuntimeError, OSError) as e:
        print(f"\nERROR: {e}")
        return EXIT_ERROR
    except Exception:
        print("\nUNEXPECTED ERROR -- please send this log to the tool's maintainer:")
        traceback.print_exc(file=sys.stdout)
        return EXIT_ERROR
    finally:
        sys.stdout.flush()


if __name__ == "__main__":
    sys.exit(cli_main(sys.argv[1:]))
