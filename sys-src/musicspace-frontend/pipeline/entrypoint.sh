#!/bin/sh
set -e
uv run python main.py --out /app/out
exec rclone sync /app/out "r2:${R2_BUCKET}/out" --checksum
