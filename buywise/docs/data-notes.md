# Data notes

Collected on 25 December 2026. `python -m app.data.catalog` checks every value: each spec must match a quote found in its source document, and each price must match the price recorded in its store listing.

## Sources

| Source | Used for | Access |
|---|---|---|
| Lenovo PSREF, ASUS tech specs | Weight, battery, screen | Public spec sheets |
| 2B, EgyptLaptop | Price, stock, warranty length, configuration | Public product pages allowed by robots.txt, read once each at low volume |
| Blender Open Data | Processor speed, from the [full data file](https://opendata.blender.org/snapshots/opendata-latest.zip) (about 100 MB) | Creative Commons 0 |

- 2B's terms do not allow commercial use. This is coursework.
- We found no terms of use on EgyptLaptop's site.
- **B.TECH is not used.** Its terms do not allow automated data gathering.

## Prices expire on 24 January 2027

A price older than 30 days cannot support a "Buy" verdict. Before a demo after that date, open each URL in `data/offers/offers.csv` and update the price, the `checked` date, and the matching line at the end of the listing in `data/documents/`.

## Left empty because no source confirms it

| Laptop | Missing | Reason |
|---|---|---|
| IdeaPad Slim 3 14IWC11 | Weight, battery | Lenovo lists several battery and screen options. The store does not say which one it sells. |
| IdeaPad Slim 3 14IWC11 | Processor speed | Only 1 benchmark result. We require 5. |
| Zenbook 14 UX3405CA | Weight, brightness | ASUS lists several values without matching them to a screen. |
| IdeaPad Slim 3 15IRU8, Vivobook 15, Vivobook S14 | Screen panel type | Sold with more than one panel type |
| IdeaPad Slim 3 15IRU8, 14IWC11 | Brightness, refresh rate | Not stated for the version on sale |
| HP 15-fd0082ne | Refresh rate | Not stated |

## For the owner to check, if possible

1. **Warranty type.** Both stores give a length but not whether it is a local agent warranty, so every offer says "unknown".
2. **HP 15-fd1052ne at EgyptLaptop.** The page says Windows 11 Home in one place and DOS in another. The operating system is left empty.
3. **HP 15-fd0082ne at EgyptLaptop.** The page shows two part numbers, D81CLEA and D81CMEA. The part number is left empty.

## Combined listings

The IdeaPad Slim 3 15IRH10 with a Core i5 has a different part number in each store, for colour and Windows. The processor, memory, storage and screen are the same, so both offers belong to one laptop. Weight and battery come from the EgyptLaptop listing.
