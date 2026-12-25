# BuyWise

A multi-agent shopping advisor for laptops sold in Egypt. It recommends a laptop from a library of documents we collected, and every spec and price it states points back to a source.

- [Technical design](TECHNICAL_DESIGN.md)
- [Assignment brief](project%20requirements.jpg)
- [Original specification](BUYWISE_PROJECT_SPEC_CHATGPT.md): replaced by the technical design where they differ
- [Data notes](buywise/docs/data-notes.md): sources, missing values and when prices expire

## Status

Built in the order given in section 13 of the design. The data foundation is ready. There is no app to run yet.

## Check the data and run the tests

You need Python 3.11. In PowerShell:

```powershell
cd buywise
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
$env:PYTHONPATH = "backend"
.venv\Scripts\python -m app.data.catalog
.venv\Scripts\python -m pytest
```
