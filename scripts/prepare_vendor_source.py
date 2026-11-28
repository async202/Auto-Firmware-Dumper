#!/usr/bin/env python3
"""Normalize a private copy before preflight, leaving the published dump intact."""
import argparse
from pathlib import Path
import subprocess

from extract_utils.extract import move_alternate_partition_paths, move_sar_system_paths


def prepare(source, destination):
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if not source.is_dir():
        raise ValueError('Source must be an extracted dump directory')
    if destination.exists() or source in destination.parents or destination in source.parents:
        raise ValueError('Destination must be new and outside the source dump')
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Reflink where available; otherwise copy data. Never hardlink files, since
    # later extraction hooks may modify the private source in place.
    subprocess.run(['cp', '-a', '--reflink=auto', '--', str(source), str(destination)], check=True)
    move_sar_system_paths(str(destination))
    move_alternate_partition_paths(str(destination))
    print(f'Vendor source normalized before preflight: {destination}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    prepare(args.source, args.destination)
