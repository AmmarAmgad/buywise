# Processor speed measurements from Blender Open Data

## How the numbers were made

Source: the Blender Open Data snapshot of 25 December 2026, published under the Creative Commons 0 licence. The benchmark renders three scenes and counts samples per minute. A higher number means a faster processor.

For each processor we added the three scenes together and took the median of all processor-only runs on Blender 4.0 or later. A processor with fewer than 5 results has no value. The runs come from many different computers, so a specific laptop can be faster or slower than its processor's median. The script is scripts/aggregate_blender.py.

## Median samples per minute

- Intel Core i3-1315U: 58.1 samples per minute, from 24 results
- Intel Core i5-1334U: 62.5 samples per minute, from 9 results
- Intel Core i5-13420H: 120.5 samples per minute, from 275 results
- Intel Core i7-13620H: 169.4 samples per minute, from 373 results
- Intel Core 5 120U: 87.3 samples per minute, from 27 results
- Intel Core 5 315: no value, only 1 result
- Intel Core Ultra 5 225H: 200.4 samples per minute, from 129 results
- Intel Core Ultra 7 155H: 161.8 samples per minute, from 367 results
- Intel Core Ultra 7 255H: 212.5 samples per minute, from 69 results
- Intel Core Ultra 7 256V: 112.2 samples per minute, from 51 results
- Qualcomm Snapdragon X X1-26-100: 168.6 samples per minute, from 15 results
- AMD Ryzen 7 7445HS: 134.4 samples per minute, from 39 results
