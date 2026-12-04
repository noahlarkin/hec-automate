"""
Everything about the HECSPECS input CSV in one place: the column list,
reading the file (tolerant of Excel quirks), validating it, and turning
it into the reach specs the pipeline runs. Both the GUI and the pipeline
use this module, so they can never disagree about what a valid file is.
"""
import csv
import math
import re

ROUGHNESS_COLUMNS = [f"N_{i}" for i in range(6)]
SEDIMENT_COLUMNS = [f"SED_{i}" for i in range(6)]

REQUIRED_COLUMNS = [
    "CREEK_NAME", "CREEK_REACH", "DS_STATION", "US_STATION",
    "REP_XS_STATION", "TOP_OF_BANK",
] + ROUGHNESS_COLUMNS + SEDIMENT_COLUMNS

TEXT_COLUMNS = ["CREEK_NAME", "CREEK_REACH", "REP_XS_STATION"]
NUMERIC_COLUMNS = ["DS_STATION", "US_STATION", "TOP_OF_BANK"] + ROUGHNESS_COLUMNS + SEDIMENT_COLUMNS
OPTIONAL_COLUMNS = set(ROUGHNESS_COLUMNS) | set(SEDIMENT_COLUMNS)
ALWAYS_REQUIRED_COLUMNS = [c for c in REQUIRED_COLUMNS if c not in OPTIONAL_COLUMNS]

# Short descriptions shown under each column header in the in-app editor.
COLUMN_HINTS = {
    "CREEK_NAME": "creek name",
    "CREEK_REACH": "reach name (unique)",
    "DS_STATION": "downstream river sta",
    "US_STATION": "upstream river sta",
    "REP_XS_STATION": "representative XS",
    "TOP_OF_BANK": "elevation (ft)",
    **{c: "Manning's n" for c in ROUGHNESS_COLUMNS},
    **{c: "sediment depth (ft)" for c in SEDIMENT_COLUMNS},
}

_WHITESPACE_RE = re.compile(r"\s+")


def read_hecspecs_csv(path):
    """
    Returns (headers, rows) where rows is a list of (label, row_dict).

    Tolerates the usual Excel quirks:
      - UTF-8 byte-order mark ("CSV UTF-8" save format) or ANSI encoding
      - stray spaces / lower case in header names (e.g. "sed_3 ")
      - completely blank trailing rows
    label is the spreadsheet row number ("Row 3"), so error messages
    point at the line the user actually sees in Excel.
    """
    all_rows = None
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            with open(path, newline="", encoding=encoding) as f:
                all_rows = list(csv.reader(f))
            break
        except UnicodeDecodeError:
            continue
    if all_rows is None:
        all_rows = []

    if not all_rows:
        return [], []

    headers = [h.strip().upper() for h in all_rows[0]]
    rows = []
    for line_no, raw in enumerate(all_rows[1:], start=2):
        if not any(cell.strip() for cell in raw):
            continue
        row = {}
        for i, header in enumerate(headers):
            if header:
                row[header] = raw[i].strip() if i < len(raw) else ""
        rows.append((f"Row {line_no}", row))
    return headers, rows


def check_headers(headers):
    """Returns (missing_columns, extra_columns)."""
    header_set = set(headers)
    missing = [c for c in REQUIRED_COLUMNS if c not in header_set]
    extra = [h for h in headers if h and h not in REQUIRED_COLUMNS]
    return missing, extra


def _parse_number(raw):
    """
    Whitespace anywhere in a number is removed ("0.0 35" -> 0.035), since
    a space inside a number is only ever a typo. Anything else that does
    not parse is NOT guessed at -- it's reported so the user fixes it.
    Returns (cleaned_text, float_value) or (None, None) if invalid.
    """
    cleaned = _WHITESPACE_RE.sub("", raw)
    try:
        value = float(cleaned)
    except ValueError:
        return None, None
    if not math.isfinite(value):
        return None, None
    return cleaned, value


def validate_rows(rows):
    """
    rows: list of (label, row_dict). Returns (cleaned_rows, problems)
    where problems is a list of plain-English messages. The file is OK
    to run only if problems is empty.
    """
    problems = []
    cleaned_rows = []
    seen_reaches = {}

    if not rows:
        problems.append("The file has no reach rows -- add at least one row below the headers.")

    for label, row in rows:
        cleaned = {c: row.get(c, "").strip() for c in REQUIRED_COLUMNS}
        values = {}

        for col in ALWAYS_REQUIRED_COLUMNS:
            if not cleaned[col]:
                problems.append(f"{label}: {col} is blank.")

        for col in NUMERIC_COLUMNS:
            if not cleaned[col]:
                continue
            text, value = _parse_number(cleaned[col])
            if text is None:
                problems.append(f"{label}: {col} = {cleaned[col]!r} is not a valid number.")
            else:
                cleaned[col] = text
                values[col] = value

        if not any(cleaned[c] for c in SEDIMENT_COLUMNS):
            problems.append(f"{label}: fill in at least one sediment depth (SED_0 to SED_5).")
        if not any(cleaned[c] for c in ROUGHNESS_COLUMNS):
            problems.append(f"{label}: fill in at least one roughness value (N_0 to N_5).")

        for col in ROUGHNESS_COLUMNS:
            if col in values and values[col] <= 0:
                problems.append(f"{label}: {col} must be greater than 0 (got {cleaned[col]}).")
        for col in SEDIMENT_COLUMNS:
            if col in values and values[col] < 0:
                problems.append(f"{label}: {col} cannot be negative (got {cleaned[col]}).")

        if "DS_STATION" in values and "US_STATION" in values:
            if values["DS_STATION"] > values["US_STATION"]:
                problems.append(
                    f"{label}: DS_STATION ({cleaned['DS_STATION']}) is larger than "
                    f"US_STATION ({cleaned['US_STATION']}). River stations increase going "
                    f"upstream, so DS_STATION should be the smaller number."
                )

        reach_key = cleaned["CREEK_REACH"].replace(" ", "_").upper()
        if reach_key:
            if reach_key in seen_reaches:
                problems.append(
                    f"{label}: CREEK_REACH '{cleaned['CREEK_REACH']}' is used more than once "
                    f"(also on {seen_reaches[reach_key]}). Each reach needs a unique name."
                )
            else:
                seen_reaches[reach_key] = label

        cleaned_rows.append(cleaned)

    return cleaned_rows, problems


def _unique_in_order(values):
    seen = set()
    out = []
    for v in values:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def scenario_title(creek_name, reach_name, sed_depth, n_value):
    """
    The geometry/plan title for one scenario. Existing batch folders are
    matched by this exact title, so do not change the format.
    """
    return f"{creek_name}_{reach_name}_sed{sed_depth}ft_n{n_value}".replace(" ", "_")


def load_reach_specs(path):
    """
    Reads and validates a HECSPECS CSV, returning one dict per reach.
    Raises ValueError with every problem listed if the file isn't valid.
    """
    headers, rows = read_hecspecs_csv(path)
    missing, _extra = check_headers(headers)
    if missing:
        raise ValueError(f"HECSPECS file is missing column(s): {', '.join(missing)}")

    cleaned_rows, problems = validate_rows(rows)
    if problems:
        raise ValueError("HECSPECS file needs fixing:\n  " + "\n  ".join(problems))

    reach_specs = []
    for row in cleaned_rows:
        reach_specs.append({
            'creek_name': row['CREEK_NAME'],
            'mg_reach_name': row['CREEK_REACH'],
            'ds_station': float(row['DS_STATION']),
            'us_station': float(row['US_STATION']),
            'rep_xs_station': row['REP_XS_STATION'],
            'top_of_bank': float(row['TOP_OF_BANK']),
            # Duplicates (e.g. "0.035" and ".035") would otherwise create
            # the same scenario twice.
            'n_values': _unique_in_order(float(row[c]) for c in ROUGHNESS_COLUMNS if row[c]),
            'sed_depths': _unique_in_order(float(row[c]) for c in SEDIMENT_COLUMNS if row[c]),
        })
    return reach_specs


def write_hecspecs_csv(path, rows):
    """Writes rows (list of dicts keyed by REQUIRED_COLUMNS) with correct headers."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
