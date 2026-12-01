# -*- coding: utf-8 -*-
"""M-VAST 3 - application constants, paths, and run configuration objects."""

import sys
import os

# --- PyInstaller Helper for Data Files ---
def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for a portable app folder. """
    try:
        base_path = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)
    
# --- Application Constants ---
APP_VERSION = "v2.1_2026_12_01"

DEFAULT_LOG_DIR_BASE_NAME = "experiment_data" 
DEFAULT_LOG_DIR_PARTICIPANT_NAME = "participant_runs" 

if getattr(sys, 'frozen', False): 
    APP_BASE_PATH = os.path.dirname(sys.executable)
else:
    # Anchor to the folder holding the .py files, not the launch directory,
    # so the default data folder is the same however the app is started.
    APP_BASE_PATH = os.path.dirname(os.path.abspath(__file__))

DEFAULT_LOG_DIR_BASE = os.path.join(APP_BASE_PATH, DEFAULT_LOG_DIR_BASE_NAME)
DEFAULT_LOG_DIR_PARTICIPANT = os.path.join(DEFAULT_LOG_DIR_BASE, DEFAULT_LOG_DIR_PARTICIPANT_NAME)

SCHEDULES_SUBDIR = "randomization_schedules"
SETUPS_SUBDIR = "experiment_setups"
HELP_FILE_NAME = "mvast3_manual.html"
SETTINGS_FILE = os.path.join(APP_BASE_PATH, "mvast3_settings.json")  # remembered GUI settings

DEFAULT_STIMULUS_DURATION = 10.0
DEFAULT_FIXATION_DURATION = 8.0
DEFAULT_CHECKERBOARD_HZ = 7.5
DEFAULT_RANDOMIZED_BLOCKS_COUNT = 3

# --- Tonic fMRI run defaults ---
# A single continuous, constant-brightness flickering run designed to be
# acquired concurrently with fMRI (see collaborator protocol: structural ->
# rsfMRI -> H-MRS -> tonic M-VAST + fMRI -> rsfMRI).
DEFAULT_TONIC_DURATION = 360.0        # seconds (~6 minutes)
DEFAULT_TONIC_BRIGHTNESS = 1.0        # constant brightness (1.0 = full)
DEFAULT_TONIC_HZ = DEFAULT_CHECKERBOARD_HZ
DEFAULT_TRIGGER_KEY = "5"             # scanner TTL pulse is delivered as this keystroke
DEFAULT_TONIC_SHOW_FIXATION = False   # the acheck_by images already contain a cross; only needed for sets that don't

# --- Block-design fMRI run defaults ---
# Alternating fixation / flickering-checkerboard blocks started by the scanner
# trigger, after an instruction screen shown during the dummy scans. Paradigm
# and default values from Eric Ichesco's mvast-fmri-task (eAi Solutions,
# https://github.com/eAi-solutions/mvast-fmri-task), itself adapted from M-VAST 3.
DEFAULT_BLOCK_CYCLES = 5
DEFAULT_BLOCK_FIXATION_DURATION = 20.0     # seconds of fixation per cycle
DEFAULT_BLOCK_STIMULUS_DURATION = 20.0     # seconds of flicker per cycle
DEFAULT_BLOCK_HZ = 8.0
DEFAULT_BLOCK_BRIGHTNESS = 1.0
DEFAULT_BLOCK_INSTRUCTION_DURATION = 10.0  # seconds, covers dummy scans; 0 = no instruction screen
DEFAULT_BLOCK_INSTRUCTION_TEXT = (
    "Just relax and focus on the center of the screen.\n\n"
    "First there will be a period of acquisitions with no response.\n\n"
    "Then you will see a flashing checker pattern every now and then.\n\n"
    "Please don't look away.\n\n"
    "Thanks.")
# Instruction screen colors: name -> (background, text)
INSTRUCTION_COLOR_SCHEMES = {
    "Blue / Yellow": ((0, 0, 255), (255, 255, 0)),
    "Black / White": ((0, 0, 0), (255, 255, 255)),
}
DEFAULT_BLOCK_INSTRUCTION_COLORS = "Blue / Yellow"
DEFAULT_BLOCK_ALLOW_MANUAL_START = False   # SPACE on the waiting screen starts the run (bench testing)
SERIAL_TRIGGER_BAUD = 9600                 # optional serial-port trigger input

# --- Protocol display / stimulus defaults ---
EXPECTED_DISPLAY_SIZE = (1600, 1200)  # EIZO protocol resolution; checked before every run
CANONICAL_IMAGE1 = os.path.join("images", "acheck_by.png")   # blue/yellow pair (Steve: the standard)
CANONICAL_IMAGE2 = os.path.join("images", "acheck_by_.png")

# --- Trial order ---
# One fixed pseudo-random order for every participant (protocol decision).
# The standard order is regenerated deterministically from this seed, with
# bright trials (>= BRIGHT_THRESHOLD) never placed back-to-back.
CANONICAL_ORDER_SEED = 16
BRIGHT_THRESHOLD = 0.8

# --- Master CSV range limits (checked on load) ---
CSV_LIMITS = {
    'brightness_factor': (0.0, 1.0),     # exclusive low, inclusive high
    'stimulus_duration': (0.0, 300.0),
    'fixation_duration': (0.0, 300.0),
    'checkerboard_hz': (0.0, 60.0),      # 0 = static image
}

# --- Flicker timing QC ---
INTERVAL_OVER_FACTOR = 1.5   # interval > 1.5x nominal half-period = visible stall
INTERVAL_UNDER_FACTOR = 0.5  # interval < 0.5x nominal = catch-up flip too brief to see

BRIGHTNESS_LEVELS_BASE = [0.1, 0.2, 0.4, 0.6, 0.8, 1.0]
RAMP_UP_TRIALS_COUNT = len(BRIGHTNESS_LEVELS_BASE)
TRIALS_PER_BLOCK = len(BRIGHTNESS_LEVELS_BASE) 

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GREEN = (0, 200, 0)
DARK_GREEN = (0, 150, 0)
GRAY_COLOR = (150, 150, 150) 

PYGAME_REFERENCE_SCREEN_HEIGHT = 1080.0

# --- Configuration Classes ---
class RunConfig:
    def __init__(self):
        self.master_csv_path = ""
        self.image1_path = ""
        self.image2_path = ""
        self.participant_id = ""
        self.log_dir_participant = DEFAULT_LOG_DIR_PARTICIPANT
        self.trials_data = []
        self.display_index = 0
        self.display_mismatch_accepted = False  # operator chose "Continue Anyway"

class TonicRunConfig:
    def __init__(self):
        self.participant_id = ""
        self.scanner = ""
        self.image1_path = ""
        self.image2_path = ""
        self.brightness = DEFAULT_TONIC_BRIGHTNESS
        self.hz = DEFAULT_TONIC_HZ
        self.duration = DEFAULT_TONIC_DURATION
        self.trigger_key = DEFAULT_TRIGGER_KEY
        self.show_fixation = DEFAULT_TONIC_SHOW_FIXATION
        self.log_dir_participant = DEFAULT_LOG_DIR_PARTICIPANT
        self.display_index = 0
        self.display_mismatch_accepted = False


class BlockRunConfig:
    def __init__(self):
        self.participant_id = ""
        self.scanner = ""
        self.image1_path = ""
        self.image2_path = ""
        self.brightness = DEFAULT_BLOCK_BRIGHTNESS
        self.hz = DEFAULT_BLOCK_HZ
        self.n_cycles = DEFAULT_BLOCK_CYCLES
        self.fixation_duration = DEFAULT_BLOCK_FIXATION_DURATION
        self.stimulus_duration = DEFAULT_BLOCK_STIMULUS_DURATION
        self.instruction_duration = DEFAULT_BLOCK_INSTRUCTION_DURATION
        self.instruction_text = DEFAULT_BLOCK_INSTRUCTION_TEXT
        self.instruction_colors = DEFAULT_BLOCK_INSTRUCTION_COLORS
        self.trigger_key = DEFAULT_TRIGGER_KEY
        self.serial_port = ""              # "" = trigger arrives as a keystroke
        self.allow_manual_start = DEFAULT_BLOCK_ALLOW_MANUAL_START
        self.log_dir_participant = DEFAULT_LOG_DIR_PARTICIPANT
        self.display_index = 0
        self.display_mismatch_accepted = False

    @property
    def total_duration(self):
        return self.instruction_duration + self.n_cycles * (self.fixation_duration + self.stimulus_duration)
