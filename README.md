# BuyWise

A multi-agent shopping advisor for laptops sold in Egypt. It recommends a laptop from a library of documents we collected, and every spec and price it states points back to a source.

- [Technical design](TECHNICAL_DESIGN.md)
- [Assignment brief](project%20requirements.jpg)
- [Original specification](BUYWISE_PROJECT_SPEC_CHATGPT.md): replaced by the technical design where they differ
- [Test results](buywise/docs/test-results.md): nine test questions with their recorded answers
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

## Demo script

Start the app a few minutes early and go through the steps once. The first answer can take a minute if a Gemini model is busy. Repeating the same questions in the same order reuses the saved replies, so it is quick and uses no quota.

1. **Good case.** Select the first example, a laptop for programming and light video editing for about 40,000 EGP. Point out:
   - the verdict, the compromise, and the source link beside each fact
   - the laptop that is over budget and labelled as such
   - **How this was decided**, which lists what each agent and each code check did
2. **Follow-up.** Ask "Why not the HP 15-fd0082ne? It's cheaper." The answer compares both laptops with numbers.
3. **Handled failure.** Ask "How many hours does the battery of the HP 15-fd1052ne last?" Our sources don't say, so BuyWise says it can't verify it instead of guessing.
4. **Choose options.** Select **Edit needs**. The form already holds the needs from the chat. Change one and select **See results**.
5. **Backup.** Show a document that tries to give the agents orders. It is excluded and logged. This replays the recorded run of test 6, so it works without internet or quota. From the `buywise` folder:

```powershell
$env:PYTHONPATH = "backend"
.venv\Scripts\python -m tests.scenarios.run 6
```

The free Gemini limit is 15 requests a minute, and one recommendation uses 4 to 8. If the limit is reached, BuyWise says so. Wait a minute and ask again.

## Check the data and run the tests

You need Python 3.11. In PowerShell:

```powershell
cd buywise
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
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
