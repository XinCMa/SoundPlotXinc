"""Export SoundPlot analysis points into Max/MSP-friendly CSV/JSON files.

Usage examples:

1) Export from a saved API status payload:
   python export_max_data.py --input status.json --output-dir exports/

2) Poll a running SoundPlot server by task id and export when complete:
   python export_max_data.py --task-id <uuid> --api-base http://localhost:5000 --output-dir exports/
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path
from typing import Any
from urllib.error import URLError, HTTPError
from urllib.request import urlopen


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _fetch_status(api_base: str, task_id: str, timeout_s: int, interval_s: float) -> dict[str, Any]:
    endpoint = f"{api_base.rstrip('/')}/api/status/{task_id}"
    start = time.time()

    while True:
        try:
            with urlopen(endpoint) as resp:  # nosec B310 - controlled local endpoint
                payload = json.loads(resp.read().decode("utf-8"))
        except (URLError, HTTPError) as exc:
            raise RuntimeError(f"Failed to fetch task status: {exc}") from exc

        if payload.get("error"):
            raise RuntimeError(f"Task ended with error: {payload.get('status', 'unknown error')}")

        if payload.get("result") and payload.get("progress") == 100:
            return payload

        if (time.time() - start) >= timeout_s:
            raise TimeoutError(f"Timed out after {timeout_s}s waiting for task {task_id}.")

        time.sleep(interval_s)


def _extract_result(payload: dict[str, Any]) -> dict[str, Any]:
    if "result" in payload and isinstance(payload["result"], dict):
        return payload["result"]
    return payload


def _write_csv(path: Path, points: list[dict[str, Any]], source: str) -> None:
    fieldnames = ["time", "x", "y", "z", "raw_centroid", "raw_pitch", "source"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in points:
            writer.writerow(
                {
                    "time": p.get("time", 0.0),
                    "x": p.get("x", 0.0),
                    "y": p.get("y", 0.0),
                    "z": p.get("z", 0.0),
                    "raw_centroid": p.get("raw_centroid", 0.0),
                    "raw_pitch": p.get("raw_pitch", 0.0),
                    "source": source,
                }
            )


def _write_combined_csv(path: Path, original: list[dict[str, Any]], synth: list[dict[str, Any]]) -> None:
    fieldnames = ["time", "x", "y", "z", "raw_centroid", "raw_pitch", "source"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for source, points in (("original", original), ("synth", synth)):
            for p in points:
                writer.writerow(
                    {
                        "time": p.get("time", 0.0),
                        "x": p.get("x", 0.0),
                        "y": p.get("y", 0.0),
                        "z": p.get("z", 0.0),
                        "raw_centroid": p.get("raw_centroid", 0.0),
                        "raw_pitch": p.get("raw_pitch", 0.0),
                        "source": source,
                    }
                )


def export_for_max(payload: dict[str, Any], output_dir: Path, prefix: str) -> list[Path]:
    result = _extract_result(payload)
    original_points = result.get("original_points", [])
    synth_points = result.get("synth_points", [])

    if not isinstance(original_points, list) or not isinstance(synth_points, list):
        raise ValueError("Invalid payload: expected original_points/synth_points arrays.")

    output_dir.mkdir(parents=True, exist_ok=True)

    out_original_json = output_dir / f"{prefix}_original_points.json"
    out_synth_json = output_dir / f"{prefix}_synth_points.json"
    out_original_csv = output_dir / f"{prefix}_original_points.csv"
    out_synth_csv = output_dir / f"{prefix}_synth_points.csv"
    out_combined_csv = output_dir / f"{prefix}_combined_points.csv"

    out_original_json.write_text(json.dumps(original_points, ensure_ascii=False, indent=2), encoding="utf-8")
    out_synth_json.write_text(json.dumps(synth_points, ensure_ascii=False, indent=2), encoding="utf-8")

    _write_csv(out_original_csv, original_points, "original")
    _write_csv(out_synth_csv, synth_points, "synth")
    _write_combined_csv(out_combined_csv, original_points, synth_points)

    return [out_original_json, out_synth_json, out_original_csv, out_synth_csv, out_combined_csv]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export SoundPlot analysis data for Max/MSP")

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="Path to a saved /api/status payload JSON")
    source.add_argument("--task-id", help="Task ID to poll from the SoundPlot API")

    parser.add_argument("--api-base", default="http://localhost:5000", help="Base URL for SoundPlot API")
    parser.add_argument("--timeout", type=int, default=300, help="Polling timeout in seconds")
    parser.add_argument("--interval", type=float, default=1.0, help="Polling interval in seconds")
    parser.add_argument("--output-dir", type=Path, default=Path("exports"), help="Output directory")
    parser.add_argument("--prefix", default="soundplot", help="Output filename prefix")

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.input:
        payload = _load_json(args.input)
    else:
        payload = _fetch_status(args.api_base, args.task_id, args.timeout, args.interval)

    outputs = export_for_max(payload, args.output_dir, args.prefix)

    print("Export complete. Files:")
    for p in outputs:
        print(f"- {p}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
