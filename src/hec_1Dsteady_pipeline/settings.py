"""
Fixed program settings. Nothing in here depends on where the program is
installed -- all file locations come from the folders the user picks in
the GUI, so the packaged .exe can live anywhere.
"""

# HEC-RAS COM controller ProgID. "RAS60" covers the HEC-RAS 6.x series.
RAS_COM_PROGID = "RAS60.HECRASController"

# The tool extracts results from a single river/reach (the first one in
# the geometry). Projects with more than one river or reach are warned
# about in both the GUI and the run log.
RIVER_ID = 1
REACH_ID = 1

# HEC-RAS allows at most 99 geometry files and 99 plan files per project.
MAX_FILE_NUMBER = 99
