"""Build docs/guides/00_NYC_Taxi_Environment_Setup_Guide.pdf (Stage 00, Steps 1-17).

All code and log text is read from the project files, so the guide always
matches what is on disk. Run from the project root (ds_env activated):
    python scripts/build_stage_00_guide.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nyc_taxi_fare.utils.pdf_guide import (  # noqa: E402
    DONE, OK, TREE_L as L, TREE_T as T, TREE_V as V, P, PageBreak, build_pdf,
    bullets, code, cover_page, mono, note, read_text, run_pytest, step, table,
)

OUT = ROOT / "docs" / "guides" / "00_NYC_Taxi_Environment_Setup_Guide.pdf"
LOG_FILE = ROOT / "logs" / "stage_00_environment_check.log"
STAGE_TESTS = ["tests/unit/test_config.py", "tests/unit/test_logger.py"]
GUIDE_DATE = "2026-12-06"

# The Step 6 quick check was a temporary script outside the project; kept here for the record.
CHECK_PACKAGES_SRC = '''import importlib

pk = [("pandas", "pandas"), ("numpy", "numpy"), ("pyarrow", "pyarrow"),
      ("duckdb", "duckdb"), ("matplotlib", "matplotlib"), ("seaborn", "seaborn"),
      ("plotly", "plotly"), ("sklearn", "scikit-learn"), ("lightgbm", "lightgbm"),
      ("shap", "shap"), ("yaml", "pyyaml"), ("pytest", "pytest"),
      ("streamlit", "streamlit"), ("fastapi", "fastapi"), ("uvicorn", "uvicorn"),
      ("reportlab", "reportlab")]
bad = 0
for imp, name in pk:
    try:
        m = importlib.import_module(imp)
        print(f"{name:<14}{getattr(m, '__version__', '?'):<12}OK")
    except Exception as e:
        bad += 1
        print(f"{name:<14}{'-':<12}FAILED: {e}")
print(f"\\n{len(pk) - bad}/{len(pk)} OK")
'''

STEPS = [
    "Create project root folder", "Create README.md", "Create .gitignore",
    "Create environment.yml", "Build the conda environment (ds_env)",
    "Quick package check (16 packages)", "Create the project folder structure",
    r"Move raw CSV files into data\raw", r"Create configs\config.yaml",
    r"Create src\nyc_taxi_fare\__init__.py", r"Create src\nyc_taxi_fare\config.py",
    r"Create src\nyc_taxi_fare\utils\logger.py",
    r"Create scripts\run_stage_00_environment_check.py", "Create unit tests (13 tests)",
    "Run tests and verification script, fix two log issues",
    "Update README.md", "Build this PDF guide",
]


def read(rel: str) -> str:
    return read_text(ROOT, rel)


def build() -> None:
    pytest_output = run_pytest(ROOT, STAGE_TESTS)
    log_text = LOG_FILE.read_text(encoding="utf-8")

    story = cover_page("Stage 00 - Environment Setup Guide", [
        ("Project", "nyc-taxi-fare-prediction"),
        ("Location", str(ROOT)),
        ("Date", GUIDE_DATE),
        ("Covers", "Stage 00, Steps 1 - 17 (all completed)"),
        ("Result", "13/13 tests passed, verification SUCCESS"),
        ("Next", "Stage 01 - Business Understanding"),
    ])

    # ---- overview
    story.append(P("Overview", "h1"))
    story.append(P(
        "This project predicts the fare of a New York City taxi trip <b>before the ride "
        "starts</b>, using only information known at booking time (pickup and dropoff "
        "location, time, passenger count). It follows the same stages a data scientist "
        "works through in a real company, from business problem to deployed model."))
    story.append(P(
        "<b>Stage 00 (Environment Setup)</b> prepares everything the later stages need: the "
        "project folder, the Python environment, the folder structure, the raw data location, "
        "the configuration, the logger, a verification script and automated tests."))
    story.append(P("Prerequisites", "h2"))
    story += bullets([
        "Windows 11 with PowerShell",
        "Miniconda installed at " + mono(r"C:\Users\it\miniconda3"),
        "VS Code (or any editor) to create and edit files",
        "The 4 NYC TLC Yellow Taxi CSV files (Jan 2015, Jan-Mar 2016, about 6.9 GB)",
    ])
    story.append(P("Project stages", "h2"))
    story += table(["Stage", "Name", "Status"], [
        ["00", "Environment Setup", DONE],
        ["01", "Business Understanding", "Next"],
        ["02", "Data Ingestion", "Pending"],
        ["03", "Data Understanding", "Pending"],
        ["04", "Data Cleaning &amp; Validation", "Pending"],
        ["05", "Exploratory Data Analysis", "Pending"],
        ["06", "Feature Engineering", "Pending"],
        ["07", "Modeling", "Pending"],
        ["08", "Evaluation &amp; Explainability", "Pending"],
        ["09", "Deployment", "Pending"],
        ["10", "Monitoring &amp; Final Report", "Pending"],
    ], [18, 90, 40])
    story.append(P("Stage 00 steps", "h2"))
    story += table(["Step", "Action", "Status"],
                   [[str(i), escape(s), DONE] for i, s in enumerate(STEPS, start=1)],
                   [14, 120, 30])
    story.append(PageBreak())

    # ---- step 1
    story += step(
        1, "Create the project root folder",
        "Create one empty folder: " + mono(str(ROOT)),
        ["<b>No spaces</b> in the path. Conda and other tools warn or break on paths with "
         "spaces (the old folder name 'NYC Taxi Trip' caused this warning).",
         "<b>Lowercase with hyphens</b> is the standard naming for project and repository "
         "folders in companies and on GitHub.",
         "<b>The name describes the project</b>: NYC taxi + fare + prediction."],
        commands=[("PowerShell",
                   f'New-Item -ItemType Directory -Path "{ROOT}"\ncd "{ROOT}"')],
        result=code("coding_smith\\\n"
                    + T + "NYC Taxi Trip\\               (raw data at this point)\n"
                    + L + "nyc-taxi-fare-prediction\\    NEW (empty)"),
    )

    # ---- step 2
    story += step(
        2, "Create README.md",
        "Create " + mono("README.md") + " in the project root. It describes the project and "
        "grows with it. (The content below is the current version; later stages extend it.)",
        ["Every professional project starts with a README. It is the first file a recruiter, "
         "manager or teammate opens, and GitHub shows it on the project's front page.",
         "It answers: what is this project, what problem does it solve, what data does it "
         "use and how do I run it."],
        files=[("README.md", read("README.md"))],
        commands=[("PowerShell (then paste the content in VS Code and save)",
                   "New-Item -ItemType File README.md\ncode README.md")],
        result=[P("README.md created in the project root.")],
    )

    # ---- step 3
    story += step(
        3, "Create .gitignore",
        "Create " + mono(".gitignore") + " in the project root. It tells Git which files "
        "and folders must never be committed.",
        ["<b>ds_env</b>: thousands of files, about 2.3 GB, and rebuildable from environment.yml.",
         "<b>Data files</b> (.csv, .parquet): several GB; GitHub blocks files over 100 MB.",
         "<b>Models and logs</b>: large or produced on every run, so they can be regenerated.",
         "<b>__pycache__ and editor folders</b>: automatic or personal files.",
         "The " + mono("!...gitkeep") + " lines: Git does not store empty folders, so each "
         "empty folder gets a tiny .gitkeep file. The structure stays in Git, the data does not."],
        files=[(".gitignore", read(".gitignore"))],
        commands=[("PowerShell", "New-Item -ItemType File .gitignore\ncode .gitignore")],
        result=[P(".gitignore created in the project root.")],
    )

    # ---- step 4
    story += step(
        4, "Create environment.yml",
        "Create " + mono("environment.yml") + ", the recipe for the Python environment: the "
        "Python version and every library the project needs.",
        ["Anyone (including you on a new laptop) can rebuild exactly the same environment "
         "with one command, so the code runs the same on every machine.",
         "<b>Only the 'defaults' channel</b>: on this PC, Windows Smart App Control blocks "
         "unsigned DLLs from conda-forge, so Python would fail to start.",
         "Every package was first checked to exist on the defaults channel (DuckDB is called "
         + mono("python-duckdb") + " there).",
         "No " + mono("name:") + " line: with --prefix no name is needed, and "
         + mono("name: null") + " is rejected by conda."],
        files=[("environment.yml", read("environment.yml"))],
        commands=[("Optional: check that a package exists on the defaults channel",
                   "conda search -c defaults --override-channels python-duckdb")],
        extra=[P("What each package is for", "h2"),
               table(["Package", "Used for", "Stage"], [
                   ["python 3.11", "Stable, fast, widely supported", "All"],
                   ["pandas, numpy", "Tables and math", "All"],
                   ["pyarrow", "Reading and writing Parquet (fast, compressed format)", "02+"],
                   ["python-duckdb", "SQL on 7 GB of data without running out of RAM", "02-04"],
                   ["matplotlib, seaborn, plotly", "Static and interactive charts", "05, 08"],
                   ["scikit-learn", "Baseline models, train/test split, metrics", "07-08"],
                   ["lightgbm", "Fast gradient-boosting model for big data", "07"],
                   ["shap", "Explains why the model predicted a fare", "08"],
                   ["pyyaml", "Reading config.yaml", "All"],
                   ["pytest", "Automated tests", "All"],
                   ["streamlit", "Fare-estimator web app", "09"],
                   ["fastapi, uvicorn", "Prediction API", "09"],
                   ["reportlab", "Building the PDF guides", "All"],
               ], [42, 100, 22])],
        result=[P("environment.yml created in the project root.")],
    )

    # ---- step 5
    story += step(
        5, "Build the conda environment (ds_env)",
        "Conda reads environment.yml, downloads every package and installs them into "
        + mono("ds_env\\") + " inside the project.",
        ["<b>--prefix .\\ds_env</b> creates the environment inside the project instead of a "
         "global named environment. It belongs to this project only, other projects cannot "
         "break it, and you can see it in Explorer.",
         "Deleting the project deletes its environment too, with nothing left behind."],
        commands=[("PowerShell (Anaconda Prompt or a terminal where conda works)",
                   f"cd {ROOT}\n"
                   r"conda env create --prefix .\ds_env -f environment.yml" "\n\n"
                   "# if 'conda' is not recognised in your terminal, use the full path:\n"
                   r"C:\Users\it\miniconda3\Scripts\conda.exe env create --prefix .\ds_env -f environment.yml"),
                  ("Activate the environment (every time you open a new terminal)",
                   "conda activate .\\ds_env\npython --version")],
        result=table(["Check", "Result"], [
            ["Build", "Finished with no errors (exit code 0)"],
            ["Python", "3.11.18, runs without being blocked by Smart App Control"],
            ["Size", "2.32 GB (48,964 files)"],
            ["Location", escape("nyc-taxi-fare-prediction\\ds_env\\")],
        ], [35, 130]),
    )

    # ---- step 6
    story += step(
        6, "Quick package check",
        "Import each of the 16 libraries and print its version. No project files were "
        "created; the check script was a temporary file outside the project.",
        ["A successful install does not guarantee a library actually <b>loads</b>. On this PC "
         "Smart App Control can silently block a DLL. Catching that early saves hours later.",
         "The full verification script with an enterprise log is Step 13."],
        files=[("check_packages.py (temporary, outside the project)", CHECK_PACKAGES_SRC)],
        commands=[("PowerShell (from the project root)",
                   r".\ds_env\python.exe C:\path\to\check_packages.py")],
        extra=[note("<b>Lesson learned:</b> the first attempt passed the code inline with "
                    + mono('python -c "..."') + ". PowerShell removed the inner double quotes, "
                    "so Python reported a SyntaxError. That was a command problem, not a package "
                    "problem. For code longer than one line, save it as a .py file and run it.")],
        result=table(["Package", "Version", "Status"], [
            [n, v, OK] for n, v in [
                ("pandas", "3.1.0"), ("numpy", "2.4.6"), ("pyarrow", "26.0.0"),
                ("duckdb", "1.5.5"), ("matplotlib", "3.11.2"), ("seaborn", "0.13.2"),
                ("plotly", "7.1.0"), ("scikit-learn", "1.9.1"), ("lightgbm", "4.7.0"),
                ("shap", "0.51.0"), ("pyyaml", "6.0.3"), ("pytest", "9.1.1"),
                ("streamlit", "1.67.0"), ("fastapi", "0.138.0"), ("uvicorn", "0.52.4"),
                ("reportlab", "5.1.0")]
        ] + [["<b>Total</b>", "", "<b>16/16 OK</b>"]], [50, 40, 40]),
    )

    # ---- step 7
    story += step(
        7, "Create the project folder structure",
        "Create all project folders (no code). Each empty folder gets an empty "
        + mono(".gitkeep") + " file so Git keeps it (see Step 3).",
        ["Follows the <b>Cookiecutter Data Science</b> standard, the most widely used layout "
         "in industry.",
         "<b>Data is separated by stage</b> (raw, interim, processed, features), so you can "
         "always trace raw data to model-ready data.",
         "<b>data\\raw is read-only</b>: the original data is never edited, so every result "
         "can be reproduced from it.",
         "<b>src\\ holds reusable code; scripts\\ only runs it</b>, the way production code "
         "is organised.",
         "<b>Tests are split</b> into unit (single functions) and integration (whole pipelines).",
         "Subfolders inside src\\nyc_taxi_fare\\ are created in their own stages, so nothing "
         "exists before it is needed.",
         "Whenever a folder gets its first real file, its .gitkeep is deleted."],
        commands=[("PowerShell (from the project root)",
                   '$dirs = "configs","data\\raw","data\\interim","data\\processed",\n'
                   '        "data\\features","data\\quarantine","src\\nyc_taxi_fare","scripts",\n'
                   '        "notebooks","models","reports\\figures","reports\\tables","logs",\n'
                   '        "app","docs\\business","docs\\guides","tests\\unit","tests\\integration"\n'
                   'foreach ($d in $dirs) {\n'
                   '    New-Item -ItemType Directory -Force $d | Out-Null\n'
                   '    New-Item -ItemType File (Join-Path $d ".gitkeep") | Out-Null\n'
                   '}')],
        extra=[P("Purpose of each folder", "h2"),
               table(["Folder", "Purpose", "Used in"], [
                   ["configs", "Settings files (config.yaml)", "All"],
                   ["data\\raw", "Original CSV files, never edited", "02"],
                   ["data\\interim", "Converted Parquet files", "02"],
                   ["data\\processed", "Cleaned data", "04"],
                   ["data\\features", "Model-ready data", "06"],
                   ["data\\quarantine", "Rejected bad rows", "04"],
                   ["src\\nyc_taxi_fare", "The Python package (all reusable code)", "All"],
                   ["scripts", "One runner script per stage", "All"],
                   ["notebooks", "Exploration notebooks", "03, 05"],
                   ["models", "Saved trained models", "07"],
                   ["reports\\figures, reports\\tables", "Charts and summary tables", "05, 08"],
                   ["logs", "One log file per stage", "All"],
                   ["app", "Streamlit app and API", "09"],
                   ["docs\\business", "Problem statement, KPIs", "01"],
                   ["docs\\guides", "Numbered PDF guides", "All"],
                   ["tests\\unit, tests\\integration", "Automated tests", "All"],
               ], [52, 88, 24])],
        result=[P("23 folders and 18 .gitkeep files created.")],
    )

    # ---- step 8
    story += step(
        8, "Move the raw data into data\\raw",
        "Move the 4 CSV files from " + mono("coding_smith\\NYC Taxi Trip\\") + " into "
        + mono("data\\raw\\") + ".",
        ["Standard layout: the project is self-contained, with everything in one place.",
         "On the same drive, moving is instant: nothing is copied and no extra space is used.",
         "The data stays out of Git because .gitignore blocks CSV files.",
         mono("archive (1).zip") + " (1.78 GB) was <b>not touched</b>. It contains the same "
         "4 CSVs, so it is a duplicate; deleting it is your decision."],
        commands=[("PowerShell",
                   '$src = "C:\\Users\\it\\Desktop\\coding_smith\\NYC Taxi Trip"\n'
                   f'$dst = "{ROOT}\\data\\raw"\n'
                   'Get-ChildItem $src -Filter "yellow_tripdata_*.csv" | ForEach-Object {\n'
                   '    Move-Item $_.FullName $dst\n'
                   '}')],
        result=code("data\\raw\\\n"
                    + T + ".gitkeep\n"
                    + T + "yellow_tripdata_2015-01.csv   1.85 GB\n"
                    + T + "yellow_tripdata_2016-01.csv   1.59 GB\n"
                    + T + "yellow_tripdata_2016-02.csv   1.66 GB\n"
                    + L + "yellow_tripdata_2016-03.csv   1.78 GB\n\n"
                    "NYC Taxi Trip\\\n"
                    + L + "archive (1).zip               1.78 GB   (untouched)"),
    )

    # ---- step 9
    story += step(
        9, "Create configs\\config.yaml",
        "One settings file that holds every path and setting the project uses. Each later "
        "stage adds its own section. (The content below is the current version: Stage 01 "
        "added the business_docs path and the business section.)",
        ["Professional code never hard-codes values such as " + mono('"data/raw"') + " inside "
         "Python files. To change a setting, you edit one file instead of searching code.",
         "<b>project</b>: names used in log banners and the app.",
         "<b>paths</b>: every folder, relative to the project root, so the project still works "
         "if the root folder is moved.",
         "<b>raw_data</b>: the files we expect; the verification script warns if one is missing.",
         "<b>logging</b>: format settings for the enterprise-style logs."],
        files=[("configs\\config.yaml", read("configs/config.yaml"))],
        commands=[("Verify that Python reads it (ds_env activated, from the project root)",
                   "python -c \"import yaml; c = yaml.safe_load(open('configs/config.yaml')); "
                   "print('Sections:', list(c))\"")],
        result=code("Sections: ['project', 'paths', 'raw_data', 'logging']\n"
                    "Paths: 10\nExpected files: 4\n\n"
                    "(at the end of Stage 00; Stage 01 later added 'business' and an 11th path)"),
    )

    # ---- step 10
    story += step(
        10, "Create src\\nyc_taxi_fare\\__init__.py",
        "A small file inside " + mono("src\\nyc_taxi_fare\\") + " that turns the folder "
        "into a Python package.",
        ["Python treats a folder as an importable package only when it contains "
         + mono("__init__.py") + ". Then any script can write "
         + mono("from nyc_taxi_fare.config import load_config") + ".",
         "<b>The src layout</b> (package inside src\\ instead of the root) is the modern Python "
         "standard: code is imported the proper way, not by accident from the current folder.",
         "The docstring lists the subpackages that will be added stage by stage."],
        files=[("src\\nyc_taxi_fare\\__init__.py", read("src/nyc_taxi_fare/__init__.py"))],
        commands=[("Test the import (ds_env activated, from the project root)",
                   '$env:PYTHONPATH = "src"\n'
                   "python -c \"import nyc_taxi_fare; print('Package version:', "
                   "nyc_taxi_fare.__version__)\"")],
        extra=[note("<b>Why PYTHONPATH:</b> it tells Python to look for packages inside "
                    + mono("src\\") + ". Scripts and tests add src\\ to the path themselves, "
                    "so this is only needed for quick one-line tests.")],
        result=code("Package version: 0.1.0"),
    )

    # ---- step 11
    story += step(
        11, "Create src\\nyc_taxi_fare\\config.py",
        "A small module that reads configs\\config.yaml and gives every script the settings "
        "and <b>full folder paths</b>.",
        ["Each script calls " + mono("load_config()") + " instead of opening the YAML file "
         "itself, so the loading code exists only once.",
         "It turns relative paths (data/raw) into full paths, so scripts work no matter which "
         "folder you run them from.",
         "If the file or a required section is missing, it fails early with a clear error.",
         mono("yaml.safe_load") + " is the secure way to read YAML: it cannot run code hidden "
         "in the file.",
         mono('encoding="utf-8"') + " avoids Windows encoding errors; type hints make the "
         "code self-documenting."],
        files=[("src\\nyc_taxi_fare\\config.py", read("src/nyc_taxi_fare/config.py"))],
        commands=[("How every later stage uses it",
                   "from nyc_taxi_fare.config import load_config, get_path\n\n"
                   "cfg = load_config()\n"
                   'raw_dir = get_path(cfg, "raw_data")   # ...\\nyc-taxi-fare-prediction\\data\\raw')],
        result=code(f"Project root : {ROOT}\n"
                    "Project name : NYC Taxi Fare Prediction\n"
                    f"Raw data path: {ROOT}\\data\\raw\n"
                    "Exists       : True"),
    )

    # ---- step 12
    story += step(
        12, "Create the logger (src\\nyc_taxi_fare\\utils\\)",
        "Two files: " + mono("utils\\__init__.py") + " (makes utils a subpackage) and "
        + mono("utils\\logger.py") + " (writes the enterprise-style log used by every stage).",
        ["Pipelines in companies run unattended. When something breaks, the <b>log file</b> "
         "is the only record of what happened, so logs are used instead of print().",
         "<b>Millisecond timestamps</b> show when each step happened and how long it took.",
         "<b>Levels</b> (INFO, WARNING, ERROR) make problems easy to find.",
         "<b>Stage sections and banners</b> keep long logs readable.",
         "Output goes to the <b>screen and a file</b> at the same time.",
         mono("close_logger()") + " releases the log file. On Windows an open file stays "
         "locked; " + mono("get_logger()") + " also calls it first, so calling it twice "
         "neither duplicates lines nor leaves a locked file (fix made in Step 14)."],
        files=[("src\\nyc_taxi_fare\\utils\\__init__.py", read("src/nyc_taxi_fare/utils/__init__.py")),
               ("src\\nyc_taxi_fare\\utils\\logger.py", read("src/nyc_taxi_fare/utils/logger.py"))],
        extra=[P("Helper functions", "h2"),
               table(["Function", "Produces"], [
                   ["get_logger()", "The logger itself (screen and file)"],
                   ["close_logger()", "Flushes and closes the log file"],
                   ["banner()", "Top title block (platform name and pipeline title)"],
                   ["section()", "[EXECUTION METADATA] style header"],
                   ["stage()", "STAGE 01/04 | TITLE header"],
                   ["log_kv()", "Timestamped 'Key : value' line, key padded to 20"],
                   ["plain_kv()", "'KEY : value' line without timestamp"],
                   ["end_banner()", "COMPLETED / status block / END OF EXECUTION"],
               ], [40, 125])],
        result=[P("The logger was tried with a temporary script; the output matched the "
                  "format above (see the full real log in Step 15).")],
    )

    # ---- step 13
    story += step(
        13, "Create scripts\\run_stage_00_environment_check.py",
        "The official Stage 00 verification script. It checks everything that was set up "
        "and writes " + mono("logs\\stage_00_environment_check.log") + ".",
        ["In a company you prove a setup works with a repeatable script and a log file, not "
         "with 'it worked on my machine'. Rerun it after reinstalling, on a new PC or before "
         "a demo.",
         "<b>Each check is its own function</b>: easy to read, easy to test, easy to extend.",
         "<b>Coded warnings</b> (ENV-001, PKG-001, DIR-001, DATA-001) are easy to search for.",
         "<b>Exit code</b> 0 = success, 1 = failure, so automated systems (CI/CD) know whether "
         "it passed.",
         "All values come from config.yaml; nothing is hard-coded."],
        files=[("scripts\\run_stage_00_environment_check.py",
                read("scripts/run_stage_00_environment_check.py"))],
        extra=[P("What it checks", "h2"),
               table(["Log stage", "Checks", "Fails if"], [
                   ["1. System check", "OS, Python version, running from ds_env", "Not running from ds_env"],
                   ["2. Package verification", "All 16 packages import, with versions", "Any import fails"],
                   ["3. Project structure", "Every folder in config.yaml paths exists", "A folder is missing"],
                   ["4. Raw data", "Every expected CSV exists, with its size", "A file is missing or empty"],
               ], [40, 75, 50])],
        result=[P("Script created and syntax-checked (no errors). It was run in Step 15.")],
    )

    # ---- step 14
    story += step(
        14, "Create the unit tests",
        "Three files: " + mono("tests\\conftest.py") + ", " + mono("tests\\unit\\test_config.py")
        + " (6 tests) and " + mono("tests\\unit\\test_logger.py") + " (7 tests).",
        ["A test is code that checks your code automatically. No code is merged in a company "
         "without tests: they catch bugs immediately, prove the code works and document how "
         "it should behave.",
         "A good unit test checks one thing, is named after what it checks, runs in "
         "milliseconds and never touches real data (pytest's " + mono("tmp_path") + " gives a "
         "temporary folder that is deleted afterwards).",
         mono("conftest.py") + " is loaded by pytest automatically; it makes src\\ importable "
         "for every test.",
         "<b>Fix made here:</b> " + mono("get_logger()") + " used to clear old handlers without "
         "closing them, which can leave a log file locked on Windows. It now calls "
         + mono("close_logger()") + " first."],
        files=[("tests\\conftest.py", read("tests/conftest.py")),
               ("tests\\unit\\test_config.py", read("tests/unit/test_config.py")),
               ("tests\\unit\\test_logger.py", read("tests/unit/test_logger.py"))],
        extra=[P("The 13 tests at a glance", "h2"),
               table(["Tests", "Check"], [
                   ["Config 1-4", "Real config loads, all sections exist, paths are correct"],
                   ["Config 5-6", "Clear errors when the file or a section is missing"],
                   ["Logger 1-5", "Banner, stage header, milliseconds, padding, levels, end block"],
                   ["Logger 6-7", "Log folder created automatically; calling twice does not duplicate lines"],
               ], [30, 135])],
        result=[P("tests\\unit\\.gitkeep removed; tests\\integration\\.gitkeep kept "
                  "(that folder was still empty).")],
    )

    # ---- step 15
    story += step(
        15, "Run the tests and the verification script",
        "Run the unit tests, then the Stage 00 verification script, from the project root "
        "with ds_env.",
        ["Tests first: if the config or logger code is broken, there is no point running the "
         "script that depends on it.",
         mono("python -m pytest") + " (instead of just pytest) guarantees the tests run with "
         "the ds_env Python.",
         mono("-v") + " (verbose) lists every test by name."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python -m pytest tests -v\n"
                   "python scripts\\run_stage_00_environment_check.py")],
        extra=[P("Two problems found in the first log, and their fixes", "h2"),
               table(["Problem", "Cause", "Fix"], [
                   ["Log said 'Windows 10' on a Windows 11 PC",
                    "Known Python quirk: platform.release() returns '10' on Windows 11",
                    "New windows_name(): build 22000 or higher is Windows 11 "
                    "-> 'Windows 11 (build 26300)'"],
                   ["CSV filename lines not aligned",
                    "Filenames (27 chars) are longer than the 20-char key width",
                    "Short keys 'Raw File 1/4', filename and size as the value"],
               ], [45, 60, 60]),
               note("After both fixes, the tests and the script were run again. Below: the "
                    "Stage 00 tests run while building this guide, and the latest Stage 00 log.")],
        result=code(pytest_output, "pytest output (Stage 00 tests)")
        + code(log_text, "logs\\stage_00_environment_check.log (complete, latest run)"),
    )

    # ---- step 16
    story += step(
        16, "Update README.md",
        "Replace the setup placeholder with real instructions, add a project structure "
        "section and a documentation section, and mark Stage 00 as Done.",
        ["A README must let a stranger run the project without asking anything. Recruiters "
         "do try this.",
         "The current README is shown in Step 2."],
        extra=[P("Changes", "h2"),
               table(["Section", "Change"], [
                   ["Project Status", "Stage 00: In progress -> Done"],
                   ["Project Structure (new)", "Folder tree with one line per folder"],
                   ["Setup", "Placeholder replaced by 6 commands: cd, create env, activate, "
                             "data, tests, verification"],
                   ["Documentation (new)", "Points to the PDF guides in docs/guides/"],
               ], [45, 120])],
        result=[P("README.md updated.")],
    )

    # ---- step 17
    story += step(
        17, "Build this PDF guide",
        "Create " + mono("scripts\\build_stage_00_guide.py") + ", which builds this guide, "
        "and run it.",
        ["Each stage gets a numbered PDF guide, so the whole project can be recreated later "
         "step by step.",
         "Code and log text are read <b>directly from the project files</b>, and the tests are "
         "run while building, so the guide always matches what is on disk.",
         "Since Stage 01 the shared layout lives in " + mono("src\\nyc_taxi_fare\\utils\\pdf_guide.py")
         + "; each builder only contains its own stage's content."],
        commands=[("PowerShell (ds_env activated, from the project root)",
                   "python scripts\\build_stage_00_guide.py")],
        result=[P("This document: " + mono("docs\\guides\\" + OUT.name))],
    )

    # ---- final structure (end of Stage 00)
    tree = "\n".join([
        "nyc-taxi-fare-prediction\\",
        T + "app\\",
        T + "configs\\",
        V + L + "config.yaml",
        T + "data\\",
        V + T + "features\\",
        V + T + "interim\\",
        V + T + "processed\\",
        V + T + "quarantine\\",
        V + L + "raw\\                          4 CSV files, 6.89 GB",
        T + "docs\\",
        V + T + "business\\",
        V + L + "guides\\",
        V + "    " + L + OUT.name,
        T + "ds_env\\                           conda environment, 2.32 GB",
        T + "logs\\",
        V + L + "stage_00_environment_check.log",
        T + "models\\",
        T + "notebooks\\",
        T + "reports\\",
        V + T + "figures\\",
        V + L + "tables\\",
        T + "scripts\\",
        V + T + "build_stage_00_guide.py",
        V + L + "run_stage_00_environment_check.py",
        T + "src\\",
        V + L + "nyc_taxi_fare\\",
        V + "    " + T + "__init__.py",
        V + "    " + T + "config.py",
        V + "    " + L + "utils\\",
        V + "        " + T + "__init__.py",
        V + "        " + L + "logger.py",
        T + "tests\\",
        V + T + "conftest.py",
        V + T + "integration\\",
        V + L + "unit\\",
        V + "    " + T + "test_config.py",
        V + "    " + L + "test_logger.py",
        T + ".gitignore",
        T + "environment.yml",
        L + "README.md",
    ])
    story.append(P("Project structure at the end of Stage 00", "h1"))
    story.append(P("Empty folders still contain a .gitkeep file (not shown). __pycache__ "
                   "folders created by Python are ignored by Git."))
    story += code(tree)
    story.append(PageBreak())

    # ---- recreate summary
    story.append(P("Recreate Stage 00 from scratch (summary)", "h1"))
    story.append(P("Every command in order. Create the files with the content shown in each step."))
    story += code(
        "# Step 1  - project folder\n"
        f'New-Item -ItemType Directory -Path "{ROOT}"\n'
        f'cd "{ROOT}"\n\n'
        "# Steps 2-4 - README.md, .gitignore, environment.yml (content: Steps 2, 3, 4)\n\n"
        "# Step 5  - build and activate the environment\n"
        "conda env create --prefix .\\ds_env -f environment.yml\n"
        "conda activate .\\ds_env\n\n"
        "# Step 6  - quick package check (script in Step 6)\n"
        "python C:\\path\\to\\check_packages.py\n\n"
        "# Step 7  - folders (loop in Step 7)\n\n"
        "# Step 8  - move the 4 CSV files into data\\raw (commands in Step 8)\n\n"
        "# Steps 9-14 - create config.yaml, the package, logger, script and tests\n\n"
        "# Step 15 - run tests and verification\n"
        "python -m pytest tests -v\n"
        "python scripts\\run_stage_00_environment_check.py\n\n"
        "# Step 16 - update README.md\n\n"
        "# Step 17 - build this guide\n"
        "python scripts\\build_stage_00_guide.py")

    story.append(P("Troubleshooting and lessons learned", "h1"))
    story += table(["Problem", "Cause", "Fix"], [
        ["Conda warns 'Environment paths should not contain spaces'",
         "Project was inside 'NYC Taxi Trip'", "Use a path without spaces (Step 1)"],
        ["Conda: 'Invalid type for name, expected a str'",
         "environment.yml had " + mono("name: null"), "Remove the name line when using --prefix"],
        ["Python exits silently with code -1058471934",
         "Smart App Control blocks conda-forge DLLs", "Use only the defaults channel (Step 4)"],
        ["'conda' is not recognized in PowerShell", "conda is not on PATH in that terminal",
         "Use Anaconda Prompt, run " + mono("conda init powershell") + " once, or the full path "
         + mono(r"C:\Users\it\miniconda3\Scripts\conda.exe")],
        ["SyntaxError with " + mono('python -c "..."'), "PowerShell strips inner double quotes",
         "Use single quotes inside, or save the code as a .py file"],
        [mono("ModuleNotFoundError: nyc_taxi_fare"), "Python does not look inside src\\",
         mono('$env:PYTHONPATH = "src"') + " for one-line tests"],
        ["Log says 'Windows 10' on Windows 11", "platform.release() quirk",
         "Check the build number (22000+ = Windows 11)"],
        ["Log file locked / duplicated lines", "Handlers not closed",
         mono("close_logger()") + " (Step 12)"],
    ], [55, 50, 60])

    story.append(P("Next: Stage 01 - Business Understanding", "h1"))
    story += bullets([
        "Write the problem statement: upfront fare prediction for NYC taxi trips.",
        "Define KPIs: business target (fare within +/- $2.50 for 80% of trips) and model metrics (MAE, RMSE).",
        "Identify stakeholders and how the prediction will be used.",
        "Document data requirements, assumptions, risks and the project plan in docs\\business\\.",
        "Guide: 01_NYC_Taxi_Business_Understanding_Guide.pdf",
    ])

    out = build_pdf(OUT, story, "Stage 00 - Environment Setup Guide")
    print(f"Saved: {out.relative_to(ROOT)}  ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    build()
