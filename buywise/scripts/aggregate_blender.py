"""Summarise CPU results from a Blender Open Data snapshot (CC0).

Usage: python aggregate_blender.py opendata-latest.zip
Snapshot: https://opendata.blender.org/snapshots/opendata-latest.zip

For each processor: add up samples per minute over the three benchmark scenes,
for CPU-only runs on Blender 4.0 or later, then take the median. A processor with
fewer than MIN_RESULTS runs gets no value.
"""

import collections
import json
import re
import statistics
import sys
import zipfile

MIN_RESULTS = 5
PROCESSORS = {
    "Intel Core i3-1315U": r"i3-1315U",
    "Intel Core i5-1334U": r"i5-1334U",
    "Intel Core i5-13420H": r"i5-13420H",
    "Intel Core i7-13620H": r"i7-13620H",
    "Intel Core 5 120U": r"Core(?:\(TM\))? 5 (?:processor )?120U",
    "Intel Core 5 315": r"Core(?:\(TM\))? 5 (?:processor )?315\b",
    "Intel Core Ultra 5 225H": r"Ultra 5 225H\b",
    "Intel Core Ultra 7 155H": r"Ultra 7 155H\b",
    "Intel Core Ultra 7 255H": r"Ultra 7 255H\b",
    "Intel Core Ultra 7 256V": r"Ultra 7 256V\b",
    "Qualcomm Snapdragon X X1-26-100": r"X126100",
    "AMD Ryzen 7 7445HS": r"Ryzen 7 7445HS\b",
}


def main(path: str) -> None:
    any_cpu = re.compile("|".join(PROCESSORS.values()).encode())
    results = collections.defaultdict(list)
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".jsonl"))
        with archive.open(name) as lines:
            for line in lines:
                if b"samples_per_minute" not in line or not any_cpu.search(line):
                    continue
                runs = collections.defaultdict(dict)
                for item in json.loads(line)["data"]:
                    device = item.get("device_info", {})
                    version = item["blender_version"]["version"]
                    if device.get("device_type") != "CPU" or int(version.split(".")[0]) < 4:
                        continue
                    cpu = device["compute_devices"][0]["name"]
                    scene = item["scene"]["label"]
                    runs[cpu, version][scene] = item["stats"].get("samples_per_minute")
                for (cpu, _), scenes in runs.items():
                    if len(scenes) == 3 and all(scenes.values()):
                        for label, pattern in PROCESSORS.items():
                            if re.search(pattern, cpu):
                                results[label].append(sum(scenes.values()))
    print("processor,median_samples_per_minute,results")
    for label in PROCESSORS:
        values = results[label]
        median = f"{statistics.median(values):.1f}" if len(values) >= MIN_RESULTS else ""
        print(f"{label},{median},{len(values)}")


if __name__ == "__main__":
    main(sys.argv[1])
