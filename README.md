# hec-automate

# HEC-RAS Batch Sediment and Roughness Scenario Automation

### Overview

This program automates the creation, execution, and output extraction of HEC-RAS 1D steady-state models across a matrix of sediment accumulation and Manning's roughness scenarios for creek maintenance analysis. It is designed to process multiple maintenance reaches within a single creek model. Each reach can have up to 6 sediment depths and up to 6 roughness values, and every combination is run as its own scenario (up to 36 scenarios per reach).

The tool is distributed as a single file, `HEC-AUTOMATE.exe`. It does not require Python on the computer that runs it. The exe has two modes:

- Started normally, it opens the GUI: pick the project folder, load or fill in HECSPECS, choose an output folder, and click Run.
- When Run is clicked, the GUI starts a second copy of the exe with the `--pipeline` argument. That process runs the pipeline (`run_pipeline.py`) and its log is shown in the GUI window. Running the pipeline in a separate process keeps the window responsive and allows the run to be stopped.

The pipeline is organized into two sequential phases that run end to end without human intervention after startup:

**PHASE ONE: Geometry and Plan File Creation** - Pure text file manipulation, no HEC-RAS connection required. Creates all scenario geometry files and associated plan files, organized into batch folders to avoid hitting the 99 geometry/plan file ceiling.

**PHASE TWO: Run and Extract** - Computes every scenario plan through the HEC-RAS COM API and extracts output at every cross section, for every flow profile in the flow file.

The original project files are never modified.

---------------

## Requirements

To run `HEC-AUTOMATE.exe`:

- Windows
- HEC-RAS 6.x installed and licensed, with the COM interface registered (opening HEC-RAS once after installing is normally enough)
- HEC-RAS project should contain exactly one river and one reach (see Open Items)

To run from source or build the exe:

- Python 3.11 or 3.12 (3.13 is not compatible with pywin32)
- Packages in `requirements.txt` (`pywin32`, and `pyinstaller` for building)

It is recommended not to use HEC-RAS or heavy programs like Civil 3D or ArcMap while a run is going. Close HEC-RAS before starting a run. Run from a project copy on the local C: drive when possible. The tool reads and rewrites many small files, which is much slower on a network drive, especially over VPN.

---------------

## Using the App

The How to Use window opens when the app starts and can be reopened with the How to Use button in the top-right corner.

1. **Run name** -- a short label used to name the results files. Cannot contain `< > : " / \ | ? *`.
2. **Project folder** -- folder containing the HEC-RAS project. Must contain exactly one HEC-RAS .prj file (GIS projection .prj files are ignored). The lowest-numbered plan (.p##) is the base plan. The base geometry (.g##) and steady flow (.f##) files are the ones referenced by the base plan's `Geom File=` and `Flow File=` lines. Only one flow file is used, but every profile in it is computed and extracted. Unsteady flow plans are not supported. A path can be typed or pasted instead of using Browse.
3. **Detected files** -- shows the .prj, base plan, geometry, and flow files, and the flow profile names. Shows a red warning if the geometry contains more than one river/reach. Check this before running.
4. **Output folder** -- where batch folders and results are written. Fills in with the project folder and follows it if the project folder changes, unless a different output folder has been chosen. Using a new, empty output folder for each HECSPECS table is recommended (see Skip Logic and Pre-Run Checks).
5. **HECSPECS CSV** -- the reaches and scenarios to run. Three ways to provide it:
   - **Browse...** to an existing CSV.
   - **Fill In App...** to build or edit it in a table in the app (Add Row, Remove Last Row, Save...). If a CSV is already selected, the table opens with its rows loaded. The file is checked before it is saved.
   - **Blank Template...** to save an empty CSV with the correct headers, to fill in with Excel.

   A green "Ready: N reach(es)" message means the file is ready. A red message lists the first problems found.
6. **Run** -- shows a summary (reaches, scenarios, batch folders, profiles, output folder) for confirmation, then starts the run. Progress streams into the log window. Each plan shows a counter (e.g. `[5/48]`) and an estimate of the time remaining.

Other buttons:

- **Stop** -- the plan currently computing finishes, no further plans are started, and results computed so far are written to the combined results files.
- **Clear** -- resets the form. Disabled during a run.
- **Open Output Folder** -- opens the output folder of the last run.

The status line at the bottom of the window shows whether the last run finished successfully, was stopped, or finished with problems.

Closing the window during a run asks for confirmation. Closing ends the run immediately and the combined results files are not written. HEC-RAS (`Ras.exe`) may stay open in the background and should be ended in Task Manager before the next run. Use Stop instead to end a run and keep results.

The window can be resized. The log area grows with it.

### What the App Does When Run Is Clicked

1. Checks the run name
2. Detects the project files and reads the flow profiles
3. Reads and validates HECSPECS (see HECSPECS Validation). If there are problems, they are listed and the run does not start.
4. Checks that every reach fits within one batch (see Batch Folders)
5. Checks that the output folder, or its parent folder, exists
6. Shows the run summary. Notes if the output folder already contains Batch folders, and warns if the model has more than one river/reach.
7. Starts the pipeline process with the run name, project folder, HECSPECS path, output folder, and a stop-file path in the Windows temp folder. Pressing Stop creates the stop file. The pipeline checks for it between plans.

No input files are copied or written. The pipeline reads the selected HECSPECS file directly and validates it again.

### Base Plan File

The base plan must be a plan saved by HEC-RAS 6.x. Each scenario plan is a copy of it with these lines changed:

- `Plan Title=` -- scenario title
- `Short Identifier=` -- last 16 characters of the scenario title
- `Program Version=6.00`
- `Geom File=` -- the scenario's geometry file
- `Run HTab= 1` -- forces HEC-RAS to rebuild hydraulic property tables from the edited geometry. Without this, HEC-RAS can compute against cached tables from the base geometry and every scenario returns the same results.
- `HDF Fixed Rows= 0` -- sizes the results array to the actual geometry. With fixed rows, cross sections beyond the original array size were silently missing from output.

All other computation settings are preserved exactly as they appear in the base plan.

---------------

## Input Files

### HECSPECS.csv

One row per maintenance reach. All columns must be present in the header, even if some sediment/roughness values are left blank.

Columns:

- `CREEK_NAME` -- name of the creek. Used in scenario titles.
- `CREEK_REACH` -- name of the maintenance reach (e.g. REACH 1A). Used in scenario titles and results. Must be unique.
- `DS_STATION` -- downstream river station limit of the maintenance reach. Only cross sections at or between DS_STATION and US_STATION receive sediment and roughness edits. Must not be larger than US_STATION.
- `US_STATION` -- upstream river station limit of the maintenance reach.
- `REP_XS_STATION` -- representative cross section for the reach, entered by the user. Passed through to the results for use in the nomograph spreadsheet.
- `TOP_OF_BANK` -- top of bank elevation for the reach, entered by the user. Passed through to the results.
- `N_0` through `N_5` -- up to six Manning's n values. Blank cells are skipped. At least one is required per row. Applied to every Manning's n value at every in-reach cross section.
- `SED_0` through `SED_5` -- up to six sediment depths in feet. Blank cells are skipped. At least one is required per row. Applied as absolute elevation (thalweg + sed_depth) at every in-reach cross section. Enter 0 for a no-sediment scenario.

Scenarios per reach = (number of n values) x (number of sediment depths).

Example:

|CREEK_NAME|CREEK_REACH|DS_STATION|US_STATION|REP_XS_STATION|TOP_OF_BANK|N_0|N_1|N_2|N_3|N_4|N_5|SED_0|SED_1|SED_2|SED_3|SED_4|SED_5|
|----------|-----------|----------|----------|--------------|-----------|---|---|---|---|---|---|-----|-----|-----|-----|-----|-----|
|LowerSilver|REACH 1|0|6000|3200|138.5|0.035|0.05|0.07|0.1|||0|2|4|6|||
|LowerSilver|REACH 2|6000|12000|8100|141.2|0.035|0.05|0.07|0.1|||0|2|4|6|||

### Reading the File

- Files saved from Excel as either "CSV" or "CSV UTF-8" are accepted.
- Header names are matched without regard to case or surrounding spaces (e.g. `sed_3 ` is read as `SED_3`).
- Completely blank rows are ignored.
- Extra columns are ignored and listed in the status message.

### HECSPECS Validation

The same checks run in the app (status message, editor Save, and Run) and again in the pipeline:

- Every column except the N and SED columns must be filled in on every row
- Each row needs at least one N value and at least one SED value
- Numeric columns (stations, top of bank, N, SED) have any spaces inside the value removed automatically, e.g. `0.0 35` becomes `0.035`
- Anything that still isn't a valid number blocks the run. It is not guessed at or changed.
- N values must be greater than 0
- SED values cannot be negative
- DS_STATION cannot be larger than US_STATION
- CREEK_REACH must be unique (spaces and case are ignored when comparing)

Problems are reported by spreadsheet row, e.g. `Row 3: N_0 = 'abc' is not a valid number.`

Repeated values within a row (e.g. `0.035` and `.035`) are counted once, so the same scenario is not created twice.

---------------

## Output Structure

All output goes to the output folder (the project folder by default).

### Batch Folders

Reaches are packed into numbered batch folders (`Batch1`, `Batch2`, etc.). Each scenario needs one new geometry number and one new plan number, both capped at 99. Each batch can hold `99 - N` scenarios, where N is the higher of the base geometry number and the base plan number. Reaches are added to a batch until the next reach's scenarios won't fit, then a new batch starts. If a single reach needs more scenarios than fit in one batch, the run does not start and the error says to reduce that reach's sediment or roughness values.

Each batch folder contains:

- A copy of the base prj, geometry, flow, and plan files
- One geometry file and one plan file per scenario, registered in the batch prj
- One results CSV per scenario per flow profile

### Scenario File Naming

Scenario geometry and plan files are named by their extension number (e.g. `LowerSilver.g05`, `LowerSilver.p05`). The title inside each file identifies the scenario:

{CREEK_NAME}_{CREEK_REACH}_sed{sed_depth}ft_n{n_value}

Spaces are replaced with underscores. Example: `LowerSilver_REACH_1A_sed2.0ft_n0.04`

### Per-Scenario Results

One CSV per scenario per flow profile, written to the batch folder:

{profile}_{scenario_title}.csv

One row per cross section in the model. Structures (bridges, culverts, etc.) are skipped.

### Combined Results

One combined CSV per flow profile, written to the output folder:

{profile}_{run_name}_ALL_RESULTS.csv

Contains every scenario for every reach, sorted by reach (HECSPECS order), then sediment depth, then n value. In file names, spaces and characters not allowed by Windows (`< > : " / \ | ? *`) in profile and run names are replaced with underscores.

If a combined results file with the same name is open in another program (e.g. Excel), the results are written to a copy with a date and time added to the name, and a warning is logged.

Columns:

- `REACH`, `SED_DEPTH`, `N_VALUE` -- the scenario
- `TOP_OF_BANK`, `REP_XS_STATION` -- from HECSPECS for that reach
- `River_Sta` -- cross section station
- `Profile` -- flow profile name
- HEC-RAS output variables (nVar code): W.S. Elev (2), Max Chl Dpth (4), Min Ch El (5), Q Total (9), Flow Area (10), W.P. Total (14), Top Wdth Act (29), Area (32), Mann Comp (47), Top Width (62), Shear Total (150), Shear LOB (151), Shear Chan (152), Shear ROB (153), Invert Slope (196), L. Freeboard (199), R. Freeboard (200), Levee El Left (201), Levee El Right (202), L. Levee Frbrd (205), R. Levee Frbrd (206), Mann Wtd Total (207), Top W Act Chan (226)

---

## How It Works

### Phase 1 -- Geometry and Plan Creation

1. Detects the project files from the project folder
2. Reads and validates HECSPECS
3. Packs reaches into batches
4. Reads flow profiles from the flow file's `Number of Profiles=` and `Profile Names=` lines and checks the count matches the number of names
5. For each batch:
   - Creates the batch folder and copies in the base files (files already there are not overwritten)
   - Checks for leftover geometry files (see Skip Logic and Pre-Run Checks)
   - For each reach, loops through every sediment and roughness combination using `itertools.product(sed_depths, n_values)` with sediment as the outer loop
   - For each scenario: registers the next geometry number in the prj, writes the scenario geometry with its `Geom Title=`, registers the next plan number, and writes the scenario plan

If no cross sections fall between DS_STATION and US_STATION for a reach, a warning is logged. The scenario geometry is then the same as the base geometry.

### Geometry Editing

The geometry editor splits the file on the `Type RM Length L Ch R =` delimiter to process each node block independently. Only node type 1 (regular cross sections) within the reach station bounds are edited. All other node types (culverts, bridges, multiple openings, inline structures, lateral structures) and all out-of-range cross sections are copied through unchanged.

For each in-reach cross section the editor:
- Reads `#Sta/Elev=` data in 8-character fixed-width fields to collect all elevation values
- Calculates thalweg as the global minimum elevation (see Open Items)
- Inserts or replaces `Sediment Elevation=` after `Bank Sta=` with the value thalweg + sed_depth
- Reads `#Mann=` header to get the triplet count, reads exactly `n_count * 3 * 8` characters of Manning's data, replaces the n value in each triplet with the scenario n value, and writes back preserving original line structure

Apart from the edited lines and the inserted `Sediment Elevation=` lines, the output file is identical to the base geometry, with Windows (CRLF) line endings. HEC-RAS text files are read and written as Latin-1 so that every byte is preserved.

### Skip Logic and Pre-Run Checks

Before creating anything in a batch, the pipeline builds the full list of scenario titles the current HECSPECS should produce and compares it against the geometry titles already in the batch folder:

- **Leftover files** -- if the folder has geometry files that don't match any expected scenario (e.g. from an earlier run with a different HECSPECS), the run stops with an error listing them. Choose a new output folder, or clear or move that batch folder, before running again.
- **Existing scenarios** -- any scenario that already has a plan with its title is reused, so an interrupted run can be restarted without duplicating work.
- **Incomplete scenarios** -- if a scenario's geometry exists but its plan does not (a run stopped between the two), the missing plan is created using the existing geometry.

Reuse is based on the scenario title only. If DS_STATION or US_STATION is changed for a reach that is already built in an output folder, the existing geometry is reused. Use a new output folder after changing stations.

When registering files in the prj, references to geometry or plan files that no longer exist on disk are removed.

### Phase 2 -- Run and Extract

The list of plans to compute is built from the plan files in each batch folder whose titles match the current HECSPECS. The base plan and any other plans are not computed. If two plans have the same title, only the first is used.

HEC-RAS is opened once via `win32com.client.Dispatch`. For every scenario plan in every batch:

1. Checks for the stop file. If it exists, no further plans are started.
2. Writes `Current Plan=` for that plan directly into the batch prj (text edit, no COM call)
3. Opens the project fresh with `RC.Project_Open`
4. Calls `RC.Compute_HideComputationWindow()` and `RC.Compute_CurrentPlan(0, None, True)`
5. Checks the success value returned by `Compute_CurrentPlan`. If the compute failed, the messages returned by HEC-RAS are written to the log, the plan is recorded as failed, and extraction is skipped for that plan.
6. For each flow profile, gets all nodes with `Geometry_GetNodes` and pulls each output variable at each cross section with `Output_NodeOutput`

One compute runs all profiles, so extraction just reads each profile's output from the same compute.

If extraction fails for a plan or profile, it is logged and skipped and the run continues. If an unexpected error stops the loop, results computed up to that point are still written. Failed computes, failed extractions, and profiles with no results are listed at the end of the run. `RC.QuitRAS()` is called when the run finishes, even if there was an error.

**Sticky COM API** -- HEC-RAS's COM functions hold on to state within a session. Switching plans with `Plan_SetCurrent` and reading output with `Output_ReachOutput` returned results from a previous plan instead of the current one. The pipeline gets around this by writing `Current Plan=` to the prj and reopening the project before every plan, so HEC-RAS re-reads the prj from disk each time. `Plan_SetCurrent` is no longer used. Do not change this back to a single-session loop.

**Why Output_NodeOutput** -- the bulk outputs (`Output_ReachOutput` and the HDF Cross Section Attributes) capped at 127 entries including structures, so some cross sections were missing. Pulling node by node reaches every cross section.

### Exit Codes

The pipeline process returns:

- `0` -- all plans computed and extracted, results written
- `1` -- an error, or one or more failed computes or extractions, or no results written
- `2` -- stopped by the user

The GUI uses the exit code to set the status line and the message shown at the end of the run.

---

## Running From Source

Install the requirements:

    pip install -r requirements.txt

Start the GUI:

    python app.py

Run the pipeline without the GUI:

    python run_pipeline.py --run-name NAME --project-folder "C:\path\to\project" --hecspecs "C:\path\to\HECSPECS.csv" [--output "C:\path\to\output"] [--stop-file "C:\path\to\stop.flag"]

`--output` defaults to the project folder. `--stop-file` is optional. Creating that file during a run stops the run after the current plan.

The packaged exe accepts the same arguments after `--pipeline`:

    HEC-AUTOMATE.exe --pipeline --run-name NAME --project-folder ... --hecspecs ...

---

## Building the Exe

From PowerShell in the project folder:

    powershell -ExecutionPolicy Bypass -File .\build.ps1

The script creates a `.venv` build environment if there is none, installs `requirements.txt`, and runs PyInstaller. The result is `dist\HEC-AUTOMATE.exe`, a single file that can be copied to and run from any folder. `build\`, `dist\`, `.venv\`, and `*.spec` are excluded from git.

Some antivirus software flags single-file PyInstaller executables. If that happens, change `--onefile` to `--onedir` in `build.ps1` and distribute the `dist\HEC-AUTOMATE` folder instead.

---

## Configuration

Fixed settings are in `src/hec_1Dsteady_pipeline/settings.py`:

- `RAS_COM_PROGID` -- HEC-RAS COM class (`RAS60.HECRASController`, HEC-RAS 6.x)
- `RIVER_ID`, `REACH_ID` -- river and reach extracted (1 and 1 for a single river/reach model)
- `MAX_FILE_NUMBER` -- highest geometry/plan file number HEC-RAS allows (99)

File locations are not configured. They come from the folders and files selected in the GUI or passed as arguments.

---

## Project Structure

- `app.py` -- GUI, and the exe entry point (`--pipeline` starts the pipeline)
- `run_pipeline.py` -- pipeline: Phase 1, Phase 2, combined results
- `build.ps1` -- builds `dist\HEC-AUTOMATE.exe`
- `requirements.txt` -- Python packages
- `src/hec_1Dsteady_pipeline/`
  - `settings.py` -- fixed settings
  - `project_files.py` -- detects the .prj and base plan/geometry/flow files, reads river/reach names, numbered file lookup
  - `hecspecs.py` -- HECSPECS columns, reading, validation, loading reach specs, scenario titles
  - `batching.py` -- available file slots and packing reaches into batches
  - `folder_setup.py` -- creates batch folders and copies base files
  - `geometry_editor.py` -- sediment elevation, Manning's n, and geometry title edits
  - `plan_editor.py` -- creates scenario plans, lists existing plans and geometry titles, finds leftover scenarios
  - `prj_editor.py` -- registers geometry/plan files and sets Current Plan in the prj
  - `flow_parser.py` -- reads flow profiles from the flow file, file name cleanup
  - `com_extract.py` -- output variable list and per-cross-section extraction
- `tests/` -- standalone diagnostic scripts used during development (HDF inspection, COM output checks). Not part of the app.

---

## Open Items and Known Limitations

The following items are pending engineer input or future development:

- Only one river and one reach per HEC-RAS project is supported. Extraction uses `RIVER_ID` and `REACH_ID` from `settings.py`, so in a model with more than one, everything except the first river/reach is missing from results. The GUI and the run log show a warning when the geometry contains more than one river/reach.
- Culvert sediment fill via `Culvert Depth Blocked=` is not yet implemented. Currently only cross sections receive sediment elevation edits. Whether this is sufficient for freeboard analysis at culverts is an open engineer question.
- Structures beyond culverts (bridges, multiple openings, inline structures, lateral structures) have not been confirmed regarding whether sediment fill or roughness changes are needed beyond what bounding cross section edits already provide.
- Thalweg is currently calculated as the global minimum elevation across all station-elevation points in a cross section. This assumes overbank elevations are always higher than channel elevations, which is pending engineer confirmation for SCVWD models.
- The up/down index argument in `Output_NodeOutput` is hardcoded to 0. Structures are skipped, so this only matters if structure output is added later.
- `REP_XS_STATION` and `TOP_OF_BANK` come from HECSPECS as entered and are not checked against the model.
- `Short Identifier=` is the last 16 characters of the scenario title, so scenarios in different reaches with the same sediment depth and n value get the same short identifier. This has not caused problems in runs so far.
- The compute success check depends on the value returned by `Compute_CurrentPlan`. It has not yet been confirmed against a failed compute in HEC-RAS.
- Only steady flow plans are supported.

---

## Key Source References

- Breaking the HEC-RAS Code by Goodell
- HEC-RAS 6.0 Users Manual
