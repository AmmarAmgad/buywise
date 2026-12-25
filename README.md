# BuyWise

A multi-agent shopping advisor for laptops sold in Egypt. It recommends a laptop from a library of documents we collected, and every spec and price it states points back to a source.

- [Technical design](TECHNICAL_DESIGN.md)
- [Assignment brief](project%20requirements.jpg)
- [Original specification](BUYWISE_PROJECT_SPEC_CHATGPT.md): replaced by the technical design where they differ
- [Data notes](buywise/docs/data-notes.md): sources, missing values and when prices expire

## Run it on Windows

You need Python 3.11, Node 20 or newer, and a free Gemini API key.

1. Copy `.env.example` to `.env` and add your key as `GEMINI_API_KEY`.
2. Double-click `buywise\start.bat`, or run it in PowerShell:

```powershell
cd buywise
.\start.bat
```

The app opens at http://127.0.0.1:8000. The first start installs the packages and downloads an 80 MB language model for searching the documents, so it needs internet and takes a few minutes. Press Ctrl+C to stop.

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

## Ask a question from the command line

After the setup above, run this from the `buywise` folder:

```powershell
$env:PYTHONPATH = "backend"
.venv\Scripts\python -m app.cli "I need a laptop for programming. My budget is 45,000 EGP."
```
