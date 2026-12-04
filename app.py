"""
HEC-AUTOMATE desktop app.

One program, two roles:
  - Started normally, it shows the GUI.
  - Started with "--pipeline ...", it runs the HEC-RAS pipeline
    (run_pipeline.py). The GUI launches itself this way in a separate
    process, so a run can be stopped and the window never freezes.
This is what lets the whole tool ship as a single HEC-AUTOMATE.exe.
"""
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_HERE, "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from hec_1Dsteady_pipeline import hecspecs
from hec_1Dsteady_pipeline.batching import calc_available_slots, make_batches
from hec_1Dsteady_pipeline.flow_parser import parse_flow_profiles
from hec_1Dsteady_pipeline.project_files import detect_project_files

APP_NAME = "HEC-AUTOMATE"
APP_VERSION = "1.0"

EXIT_OK, EXIT_ERROR, EXIT_STOPPED = 0, 1, 2
_INVALID_NAME_CHARS = set('<>:"/\\|?*')

HOW_TO_USE_TEXT = """\
HEC-AUTOMATE -- How to Use

OVERVIEW
This tool takes one HEC-RAS steady flow model and a table of reaches,
builds every combination of sediment depth and Manning's n you ask for,
computes each one in HEC-RAS, and collects the results into one CSV per
flow profile.

BEFORE YOU START
  - HEC-RAS 6.x must be installed on this computer.
  - Close HEC-RAS before clicking Run, and don't use it while a run is
    going -- this tool controls HEC-RAS in the background.
  - The model should contain ONE river and ONE reach. Results are only
    extracted for the first river/reach. The "Detected files" box warns
    you if the geometry has more than one.
  - Runs are long. Avoid heavy programs (Civil 3D, ArcMap) while running;
    lunch, overnight or field days are ideal.
  - Copy the model to your local C: drive first. Over a network drive or
    VPN, a run can be many times slower. Move the results back to the
    network drive afterwards.

STEPS

1. Run name
   A short label, e.g. "LowerSilver_2026". Used in the results file names.

2. Project folder
   The folder with your HEC-RAS project (.prj). The lowest-numbered plan
   (.p##) is used as the base plan, along with the geometry (.g##) and
   steady flow (.f##) files that plan uses. Check the "Detected files"
   box to confirm. All flow profiles in the flow file are run.

3. Output folder
   Where the Batch folders and results go. Defaults to the project
   folder. TIP: use a new, empty folder for each new HECSPECS table.
   Re-running into the same folder with the same table reuses the files
   already built (handy after a stopped run). If the folder holds
   scenarios from a DIFFERENT table, the run stops and tells you.

4. HECSPECS CSV -- the table of reaches to run
   ONE ROW = ONE REACH. Columns:
     CREEK_NAME      Creek name (text)
     CREEK_REACH     Reach name (text, must be unique per row)
     DS_STATION      Downstream river station of the reach
     US_STATION      Upstream river station (larger than DS_STATION)
     REP_XS_STATION  Representative cross section (copied into results)
     TOP_OF_BANK     Top of bank elevation (copied into results)
     N_0 .. N_5      Manning's n values to try (fill 1 to 6)
     SED_0 .. SED_5  Sediment depths in feet to try (fill 1 to 6;
                     enter 0 for a "no sediment" scenario)
   Every cross section between DS_STATION and US_STATION gets each
   combination. Scenarios per reach = (number of N values filled) x
   (number of SED values filled) -- e.g. 4 n x 6 sediment = 24 runs.

   Three ways to provide it:
     - Browse...         pick an existing CSV (Excel "CSV" or "CSV UTF-8")
     - Fill In App...    type it into a grid here (also edits the CSV
                         currently selected)
     - Blank Template... save an empty CSV with the right headers to
                         fill in with Excel
   Green text means the file is ready. Red text says what to fix.

5. Run
   You'll see a summary first. Confirm, and progress appears in the log.
   Stop finishes the plan HEC-RAS is currently computing, then stops and
   saves what's done.

RESULTS
Saved in the output folder, one file per flow profile:
    <profile>_<run name>_ALL_RESULTS.csv
Each Batch folder also holds a per-scenario CSV and the HEC-RAS files
for every scenario, which can be opened in HEC-RAS to inspect.
Scenario names look like:  <creek>_<reach>_sed<depth>ft_n<value>

TROUBLESHOOTING
Read the log first -- it shows each step in order, including any
messages HEC-RAS reports when a compute fails. If HEC-RAS seems stuck
after closing this app, end "Ras.exe" in Task Manager.
"""


def _pipeline_command(args):
    """Command that re-launches this program in pipeline mode."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--pipeline"] + args
    return [sys.executable, "-u", os.path.abspath(__file__), "--pipeline"] + args


def _open_folder(path):
    try:
        os.startfile(path)
    except OSError as e:
        messagebox.showerror("Could not open folder", str(e))


# ==========================================================================
# GUI
# ==========================================================================

class HecAutomateGUI:
    def __init__(self, root):
        self.root = root
        root.title(f"{APP_NAME} {APP_VERSION}")
        root.minsize(760, 560)

        self.log_queue = queue.Queue()
        self.proc = None
        self.stop_file = None
        self.last_output_dir = None
        self._preview_job = None
        self._status_job = None
        self._auto_destination = None

        self.run_name_var = tk.StringVar()
        self.project_folder_var = tk.StringVar()
        self.hecspecs_path_var = tk.StringVar()
        self.destination_var = tk.StringVar()

        main = tk.Frame(root)
        main.pack(fill="both", expand=True, padx=10, pady=10)
        main.columnconfigure(1, weight=1)

        row = 0
        tk.Button(main, text="How to Use", command=self._show_instructions).grid(
            row=row, column=3, sticky="e")

        row += 1
        tk.Label(main, text="Run name", anchor="w").grid(row=row, column=0, sticky="w", pady=2)
        tk.Entry(main, textvariable=self.run_name_var).grid(row=row, column=1, sticky="ew", padx=5)

        row += 1
        tk.Label(main, text="Project folder", anchor="w").grid(row=row, column=0, sticky="w", pady=2)
        tk.Entry(main, textvariable=self.project_folder_var).grid(row=row, column=1, sticky="ew", padx=5)
        tk.Button(main, text="Browse...", command=self._browse_project_folder).grid(
            row=row, column=2, sticky="ew")

        row += 1
        tk.Label(main, text="Detected files", anchor="nw").grid(row=row, column=0, sticky="nw")
        self.preview_text = tk.Text(
            main, height=6, state="disabled", bg=root.cget("bg"), relief="flat", wrap="word"
        )
        self.preview_text.tag_configure("warn", foreground="#b00000")
        self.preview_text.grid(row=row, column=1, columnspan=3, sticky="ew", padx=5, pady=(0, 4))

        row += 1
        tk.Label(main, text="Output folder", anchor="w").grid(row=row, column=0, sticky="w", pady=2)
        tk.Entry(main, textvariable=self.destination_var).grid(row=row, column=1, sticky="ew", padx=5)
        tk.Button(main, text="Browse...", command=self._browse_destination).grid(
            row=row, column=2, sticky="ew")
        row += 1
        tk.Label(
            main, anchor="w", fg="gray30",
            text="(fills in with the project folder -- a new, empty folder per HECSPECS table is best)",
        ).grid(row=row, column=1, columnspan=3, sticky="w", padx=5, pady=(0, 4))

        row += 1
        tk.Label(main, text="HECSPECS CSV", anchor="w").grid(row=row, column=0, sticky="w", pady=2)
        tk.Entry(main, textvariable=self.hecspecs_path_var).grid(row=row, column=1, sticky="ew", padx=5)
        tk.Button(main, text="Browse...", command=self._browse_hecspecs).grid(
            row=row, column=2, sticky="ew")
        hec_buttons = tk.Frame(main)
        hec_buttons.grid(row=row, column=3, sticky="w", padx=(5, 0))
        tk.Button(hec_buttons, text="Fill In App...", command=self._open_hecspecs_editor).pack(side="left")
        tk.Button(hec_buttons, text="Blank Template...", command=self._save_hecspecs_template).pack(
            side="left", padx=(5, 0))

        row += 1
        self.hecspecs_status_label = tk.Label(main, text="", anchor="w", justify="left", wraplength=600)
        self.hecspecs_status_label.grid(row=row, column=1, columnspan=3, sticky="w", padx=5, pady=(0, 4))

        row += 1
        buttons = tk.Frame(main)
        buttons.grid(row=row, column=0, columnspan=4, pady=8)
        self.run_button = tk.Button(buttons, text="Run", width=10, command=self.on_run_clicked)
        self.run_button.pack(side="left", padx=5)
        self.stop_button = tk.Button(buttons, text="Stop", width=10, state="disabled",
                                     command=self.on_stop_clicked)
        self.stop_button.pack(side="left", padx=5)
        self.clear_button = tk.Button(buttons, text="Clear", width=10, command=self._clear_form)
        self.clear_button.pack(side="left", padx=5)
        self.open_output_button = tk.Button(
            buttons, text="Open Output Folder", state="disabled",
            command=lambda: _open_folder(self.last_output_dir),
        )
        self.open_output_button.pack(side="left", padx=5)

        row += 1
        main.rowconfigure(row, weight=1)
        self.log_text = ScrolledText(main, height=20, state="disabled", wrap="word")
        self.log_text.grid(row=row, column=0, columnspan=4, sticky="nsew")

        row += 1
        self.status_var = tk.StringVar(value="Ready.")
        tk.Label(main, textvariable=self.status_var, anchor="w", fg="gray20").grid(
            row=row, column=0, columnspan=4, sticky="ew", pady=(4, 0))

        # Typing or pasting a path works the same as using Browse.
        self.project_folder_var.trace_add("write", lambda *_: self._schedule_preview())
        self.hecspecs_path_var.trace_add("write", lambda *_: self._schedule_hecspecs_status())

        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(100, self._poll_log_queue)
        root.after(200, self._show_instructions)

    # ------------------------------------------------------------------
    # Help
    # ------------------------------------------------------------------
    def _show_instructions(self):
        win = tk.Toplevel(self.root)
        win.title(f"How to Use {APP_NAME}")
        win.geometry("680x600")
        text = ScrolledText(win, wrap="word")
        text.pack(fill="both", expand=True, padx=10, pady=10)
        text.insert("1.0", HOW_TO_USE_TEXT)
        text.config(state="disabled")
        tk.Button(win, text="Close", command=win.destroy).pack(pady=(0, 10))
        win.transient(self.root)

    # ------------------------------------------------------------------
    # Project folder
    # ------------------------------------------------------------------
    def _browse_project_folder(self):
        path = filedialog.askdirectory(title="Select HEC-RAS project folder")
        if path:
            self.project_folder_var.set(os.path.normpath(path))

    def _schedule_preview(self):
        if self._preview_job:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(400, self._update_file_preview)

    def _update_file_preview(self):
        self._preview_job = None
        folder = self.project_folder_var.get().strip().strip('"')
        self.preview_text.config(state="normal")
        self.preview_text.delete("1.0", "end")
        if folder:
            try:
                project = detect_project_files(folder)
                self.preview_text.insert("end", (
                    f"Project:  {os.path.basename(project.prj)}\n"
                    f"Plan:     {os.path.basename(project.plan)}  (base plan)\n"
                    f"Geometry: {os.path.basename(project.geom)}\n"
                    f"Flow:     {os.path.basename(project.flow)}"
                ))
                try:
                    profiles = parse_flow_profiles(project.flow)
                    self.preview_text.insert("end", f"  ({len(profiles)} profile(s): "
                                             f"{', '.join(n for _, n in profiles)})")
                except (ValueError, OSError) as e:
                    self.preview_text.insert("end", f"\n(!) {e}", "warn")
                if len(project.river_reaches) > 1:
                    self.preview_text.insert(
                        "end",
                        f"\n(!) Geometry has {len(project.river_reaches)} river/reaches -- only "
                        f"'{project.river_reaches[0]}' will be extracted.",
                        "warn",
                    )
                # Follow the project folder unless the user picked their own output folder.
                current_dest = self.destination_var.get().strip()
                if not current_dest or current_dest == self._auto_destination:
                    self.destination_var.set(folder)
                    self._auto_destination = folder
            except (ValueError, OSError) as e:
                self.preview_text.insert("end", f"(!) {e}", "warn")
        self.preview_text.config(state="disabled")

    def _browse_destination(self):
        path = filedialog.askdirectory(title="Select output folder")
        if path:
            self.destination_var.set(os.path.normpath(path))

    # ------------------------------------------------------------------
    # HECSPECS file
    # ------------------------------------------------------------------
    def _browse_hecspecs(self):
        path = filedialog.askopenfilename(
            title="Select HECSPECS CSV", filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
        )
        if path:
            self.hecspecs_path_var.set(os.path.normpath(path))

    def _schedule_hecspecs_status(self):
        if self._status_job:
            self.root.after_cancel(self._status_job)
        self._status_job = self.root.after(400, self._update_hecspecs_status)

    def _check_hecspecs(self, path):
        """Returns (problems, extra_columns, rows)."""
        headers, rows = hecspecs.read_hecspecs_csv(path)
        if not headers:
            return ["The file is empty."], [], []
        missing, extra = hecspecs.check_headers(headers)
        if missing:
            return [f"Missing column(s): {', '.join(missing)}"], extra, rows
        _cleaned, problems = hecspecs.validate_rows(rows)
        return problems, extra, rows

    def _update_hecspecs_status(self):
        self._status_job = None
        path = self.hecspecs_path_var.get().strip().strip('"')
        if not path:
            self.hecspecs_status_label.config(text="", fg="black")
            return
        if not os.path.isfile(path):
            self.hecspecs_status_label.config(text="(!) File not found.", fg="red")
            return
        try:
            problems, extra, rows = self._check_hecspecs(path)
        except OSError as e:
            self.hecspecs_status_label.config(text=f"(!) Could not read file: {e}", fg="red")
            return

        if problems:
            more = f"  (+{len(problems) - 2} more -- click Run for the full list)" if len(problems) > 2 else ""
            self.hecspecs_status_label.config(
                text="(!) " + "\n(!) ".join(problems[:2]) + more, fg="red")
        else:
            msg = f"Ready: {len(rows)} reach(es)"
            if extra:
                msg += f"  (extra columns ignored: {', '.join(extra)})"
            self.hecspecs_status_label.config(text=msg, fg="green")

    def _save_hecspecs_template(self):
        dest = filedialog.asksaveasfilename(
            title="Save blank HECSPECS template as...",
            defaultextension=".csv",
            initialfile="HECSPECS_TEMPLATE.csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not dest:
            return
        try:
            hecspecs.write_hecspecs_csv(dest, [])
        except OSError as e:
            messagebox.showerror("Could not save template", str(e))
            return
        messagebox.showinfo(
            "Template saved",
            f"Saved to:\n{dest}\n\nFill in one row per reach in Excel, save as CSV, "
            "then select it with Browse...",
        )

    def _open_hecspecs_editor(self):
        editor = tk.Toplevel(self.root)
        editor.title("HECSPECS Editor -- one row per reach")
        editor.geometry("1100x420")
        columns = hecspecs.REQUIRED_COLUMNS

        canvas = tk.Canvas(editor, height=350)
        scroll_y = tk.Scrollbar(editor, orient="vertical", command=canvas.yview)
        scroll_x = tk.Scrollbar(editor, orient="horizontal", command=canvas.xview)
        grid_frame = tk.Frame(canvas)
        grid_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=grid_frame, anchor="nw")
        canvas.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        editor.grid_rowconfigure(0, weight=1)
        editor.grid_columnconfigure(0, weight=1)

        for col_idx, col_name in enumerate(columns):
            tk.Label(grid_frame, text=col_name, width=16, relief="ridge", bg="#e0e0e0").grid(
                row=0, column=col_idx, sticky="nsew")
            tk.Label(grid_frame, text=hecspecs.COLUMN_HINTS[col_name], width=16, fg="gray30",
                     font=("TkDefaultFont", 8)).grid(row=1, column=col_idx, sticky="nsew")

        row_widgets = []

        def add_row(values=None):
            row_idx = len(row_widgets) + 2
            entries = {}
            for col_idx, col_name in enumerate(columns):
                entry = tk.Entry(grid_frame, width=16)
                entry.grid(row=row_idx, column=col_idx, sticky="nsew")
                if values:
                    entry.insert(0, values.get(col_name, ""))
                entries[col_name] = entry
            row_widgets.append(entries)

        def remove_last_row():
            if row_widgets:
                for entry in row_widgets.pop().values():
                    entry.destroy()

        def save_and_close():
            rows = [
                (f"Row {i}", {c: e.get().strip() for c, e in entries.items()})
                for i, entries in enumerate(row_widgets, start=1)
            ]
            rows = [(label, r) for label, r in rows if any(r.values())]
            cleaned, problems = hecspecs.validate_rows(rows)
            if problems:
                shown = "\n".join(problems[:15])
                if len(problems) > 15:
                    shown += f"\n... and {len(problems) - 15} more"
                messagebox.showerror("Please fix these first", shown, parent=editor)
                return

            current = self.hecspecs_path_var.get().strip().strip('"')
            dest = filedialog.asksaveasfilename(
                title="Save HECSPECS as...",
                defaultextension=".csv",
                initialdir=os.path.dirname(current) if current else None,
                initialfile=os.path.basename(current) if current else "HECSPECS.csv",
                filetypes=[("CSV files", "*.csv")],
                parent=editor,
            )
            if not dest:
                return
            try:
                hecspecs.write_hecspecs_csv(dest, cleaned)
            except OSError as e:
                messagebox.showerror("Could not save file", f"{e}\n\nIs the file open in Excel?",
                                     parent=editor)
                return

            self.hecspecs_path_var.set(os.path.normpath(dest))
            self._update_hecspecs_status()
            editor.destroy()

        button_bar = tk.Frame(editor)
        button_bar.grid(row=2, column=0, columnspan=2, pady=8)
        tk.Button(button_bar, text="Add Row", command=add_row).pack(side="left", padx=5)
        tk.Button(button_bar, text="Remove Last Row", command=remove_last_row).pack(side="left", padx=5)
        tk.Button(button_bar, text="Save...", command=save_and_close).pack(side="left", padx=15)

        # Start from the currently selected CSV, if there is one.
        loaded = False
        current = self.hecspecs_path_var.get().strip().strip('"')
        if current and os.path.isfile(current):
            try:
                _headers, rows = hecspecs.read_hecspecs_csv(current)
                for _label, row in rows:
                    add_row(row)
                loaded = bool(rows)
            except OSError:
                pass
        if not loaded:
            add_row()

    # ------------------------------------------------------------------
    # Running
    # ------------------------------------------------------------------
    def _gather_run_inputs(self):
        """
        Checks every input. Shows an error and returns None if anything is
        wrong, otherwise returns a dict describing the run.
        """
        run_name = self.run_name_var.get().strip()
        if not run_name:
            messagebox.showerror("Missing run name", "Please enter a run name.")
            return None
        bad = sorted(set(run_name) & _INVALID_NAME_CHARS)
        if bad:
            messagebox.showerror("Invalid run name",
                                 f"The run name can't contain these characters: {' '.join(bad)}")
            return None

        project_folder = self.project_folder_var.get().strip().strip('"')
        try:
            project = detect_project_files(project_folder)
            profiles = parse_flow_profiles(project.flow)
        except (ValueError, OSError) as e:
            messagebox.showerror("Project folder problem", str(e))
            return None

        hecspecs_path = self.hecspecs_path_var.get().strip().strip('"')
        if not hecspecs_path or not os.path.isfile(hecspecs_path):
            messagebox.showerror("Missing HECSPECS file", "Please select a HECSPECS CSV.")
            return None
        try:
            reach_specs = hecspecs.load_reach_specs(hecspecs_path)
        except ValueError as e:
            text = str(e)
            lines = text.splitlines()
            if len(lines) > 20:
                text = "\n".join(lines[:20]) + f"\n... and {len(lines) - 20} more"
            messagebox.showerror("HECSPECS needs fixing before running", text)
            return None
        except OSError as e:
            messagebox.showerror("HECSPECS file problem", f"Could not read the file:\n{e}")
            return None

        try:
            available, _highest = calc_available_slots(project.geom, project.plan)
            batches = make_batches(reach_specs, available)
        except ValueError as e:
            messagebox.showerror("Too many scenarios", str(e))
            return None

        destination = self.destination_var.get().strip().strip('"') or project_folder
        if not os.path.isdir(destination):
            parent = os.path.dirname(destination.rstrip("\\/"))
            if not parent or not os.path.isdir(parent):
                messagebox.showerror("Invalid output folder",
                                     "The output folder (or its parent folder) doesn't exist.")
                return None

        return {
            "run_name": run_name,
            "project_folder": project_folder,
            "project": project,
            "profiles": profiles,
            "hecspecs_path": hecspecs_path,
            "reach_specs": reach_specs,
            "batches": batches,
            "destination": destination,
        }

    def on_run_clicked(self):
        job = self._gather_run_inputs()
        if job is None:
            return

        scenarios = sum(len(r["sed_depths"]) * len(r["n_values"]) for r in job["reach_specs"])
        existing_batches = os.path.isdir(job["destination"]) and any(
            name.startswith("Batch") and os.path.isdir(os.path.join(job["destination"], name))
            for name in os.listdir(job["destination"])
        )
        summary = (
            f"Run name:  {job['run_name']}\n"
            f"Project:   {os.path.basename(job['project'].prj)}\n"
            f"Reaches:   {len(job['reach_specs'])}\n"
            f"Scenarios: {scenarios} (in {len(job['batches'])} batch folder(s))\n"
            f"Profiles:  {len(job['profiles'])}\n"
            f"Output:    {job['destination']}\n"
        )
        if existing_batches:
            summary += ("\nNOTE: the output folder already has Batch folders. Scenarios from "
                        "this same table will be reused; a different table will stop the run.\n")
        if len(job["project"].river_reaches) > 1:
            summary += (f"\nWARNING: the model has {len(job['project'].river_reaches)} "
                        f"river/reaches; only the first is extracted.\n")
        summary += "\nClose HEC-RAS before continuing. Start the run?"
        if not messagebox.askokcancel("Ready to run", summary):
            return

        self.stop_file = os.path.join(
            tempfile.gettempdir(), f"hec_automate_stop_{os.getpid()}_{int(time.time())}.flag"
        )
        command = _pipeline_command([
            "--run-name", job["run_name"],
            "--project-folder", job["project_folder"],
            "--hecspecs", job["hecspecs_path"],
            "--output", job["destination"],
            "--stop-file", self.stop_file,
        ])

        self.last_output_dir = job["destination"]
        self._clear_log()
        self._set_running(True)
        self.status_var.set("Running... (see log below)")
        threading.Thread(target=self._run_pipeline_subprocess, args=(command,), daemon=True).start()

    def _run_pipeline_subprocess(self, command):
        exit_code = EXIT_ERROR
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        try:
            self.proc = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            for line in self.proc.stdout:
                self.log_queue.put(line)
            exit_code = self.proc.wait()
        except Exception as e:
            self.log_queue.put(f"\nERROR: could not start the pipeline: {e}\n")
        finally:
            self.proc = None
            self._remove_stop_file()
            self.log_queue.put(("__DONE__", exit_code))

    def on_stop_clicked(self):
        if not self.stop_file:
            return
        try:
            open(self.stop_file, "w").close()
        except OSError as e:
            messagebox.showerror("Could not stop", str(e))
            return
        self.stop_button.config(state="disabled")
        self.status_var.set("Stopping after the current plan finishes...")
        self._append_log("\n*** Stop requested -- finishing the current plan, then saving results. ***\n")

    def _remove_stop_file(self):
        if self.stop_file:
            try:
                if os.path.exists(self.stop_file):
                    os.remove(self.stop_file)
            except OSError:
                pass

    def _set_running(self, running):
        self.run_button.config(state="disabled" if running else "normal")
        self.clear_button.config(state="disabled" if running else "normal")
        self.stop_button.config(state="normal" if running else "disabled")
        self.open_output_button.config(
            state="normal" if (self.last_output_dir and os.path.isdir(self.last_output_dir)) else "disabled"
        )

    def _on_run_finished(self, exit_code):
        self.stop_file = None
        self._set_running(False)
        if exit_code == EXIT_OK:
            self.status_var.set("Finished successfully.")
            messagebox.showinfo("Run complete",
                                f"Run complete. Results are in:\n{self.last_output_dir}")
        elif exit_code == EXIT_STOPPED:
            self.status_var.set("Stopped. Results computed before stopping were saved.")
        else:
            self.status_var.set("Finished with problems -- see the log.")
            messagebox.showwarning(
                "Run finished with problems",
                "The run did not finish cleanly. Scroll through the log for ERROR or "
                "WARNING lines to see what went wrong.",
            )

    # ------------------------------------------------------------------
    # Log + misc
    # ------------------------------------------------------------------
    def _append_log(self, text):
        self.log_text.config(state="normal")
        self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _clear_log(self):
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

    def _poll_log_queue(self):
        chunks = []
        try:
            while True:
                item = self.log_queue.get_nowait()
                if isinstance(item, tuple) and item[0] == "__DONE__":
                    if chunks:
                        self._append_log("".join(chunks))
                        chunks = []
                    self._on_run_finished(item[1])
                else:
                    chunks.append(item)
        except queue.Empty:
            pass
        if chunks:
            self._append_log("".join(chunks))
        self.root.after(100, self._poll_log_queue)

    def _clear_form(self):
        self.run_name_var.set("")
        self.project_folder_var.set("")
        self.hecspecs_path_var.set("")
        self.destination_var.set("")
        self.last_output_dir = None
        self.open_output_button.config(state="disabled")
        self.status_var.set("Ready.")
        self._clear_log()

    def _on_close(self):
        proc = self.proc
        if proc is not None and proc.poll() is None:
            if not messagebox.askyesno(
                "Run in progress",
                "A run is still in progress. Closing now cancels it immediately and the "
                "current results will NOT be combined.\n\n"
                "(To stop cleanly and keep results, choose No and press Stop instead.)\n\n"
                "Close anyway?",
            ):
                return
            try:
                proc.terminate()
            except OSError:
                pass
            messagebox.showinfo(
                "Run cancelled",
                "The run was cancelled. If HEC-RAS is still running in the background, "
                "end 'Ras.exe' in Task Manager before starting another run.",
            )
        self._remove_stop_file()
        self.root.destroy()


def main_gui():
    root = tk.Tk()
    HecAutomateGUI(root)
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--pipeline":
        import run_pipeline
        sys.exit(run_pipeline.cli_main(sys.argv[2:]))
    main_gui()
