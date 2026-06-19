import os
import sys

from main_pipeline import run as run_tracks
from regions_pipeline import run as run_regions

if __name__ == "__main__":
    dataset_dir = run_tracks()
    run_regions(dataset_dir)
