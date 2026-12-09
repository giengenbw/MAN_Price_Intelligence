<p align="center">
  <img src="assets/logo.png" alt="MAN Chassis Price Intelligence" width="128" />
</p>

<h1 align="center">MAN Chassis Price Intelligence</h1>

<p align="center">Local phase 1 (version 0.1.0) that stores facts parsed from native-text MAN chassis PDFs. It does not train or publish a price model.</p>

<p align="center">
  <a href="#readme-en"><img alt="English" src="https://img.shields.io/badge/English-EN-0F766E?style=for-the-badge" /></a>
  <a href="#readme-de"><img alt="Deutsch" src="https://img.shields.io/badge/Deutsch-DE-0F766E?style=for-the-badge" /></a>
  <a href="#readme-zh"><img alt="中文" src="https://img.shields.io/badge/%E4%B8%AD%E6%96%87-ZH-0F766E?style=for-the-badge" /></a>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white" />
  <img alt="version" src="https://img.shields.io/badge/version-0.1.0-0F172A?style=flat-square" />
  <img alt="status" src="https://img.shields.io/badge/status-internal-B45309?style=flat-square" />
</p>

<a id="readme-en"></a>

## English

### Overview

`man_price` is a single-user Python package. It reads local PDFs with PyMuPDF, keeps an append-only SQLite history, and can export or back up that history. `config.example.yaml` states phase 1, `local_only: true`, and `auto_train_enabled: false`. The file is a capability note. The application does not load it as a runtime configuration, so editing the training keys does not turn training on.

`training_status()` returns `status: not_enabled`, `qualified_training_samples: 0`, and `champion: None`. Reserved tables for later phases are not a shipped model. There is no external API, cloud OCR, background service, mail sender, or purchasing commitment in this code.

Amounts in the database are integer euro cents. Do not add every historical price row: `Database.effective()` is the business read path. Manual corrections are extra rows (old value, new value, reason, actor, UTC time). They do not overwrite the original parse.

This checkout does not contain procurement PDFs, the SQLite database, or `outputs/`. `.gitignore` excludes `data/`, `outputs/`, `models/`, `logs/`, `*.pdf`, spreadsheets, database files, and `tests/real_expectations.json`.

### What it does

- `parse_pdf` (parser version `man-native-2026/0.1.0`) accepts a `.pdf` of at most 50 MB and 300 pages that starts with `%PDF-`. Encrypted files are rejected. The parser records page text, field evidence (page, raw text, bounding box, method), and configuration lines. It does not call the network and does not invent a missing amount. Scanned or mixed pages are marked for OCR; OCR itself is not implemented. Multiple vehicles or multiple explicit unit prices can block automatic vehicle-to-price mapping (`MULTI_VEHICLE_UNSUPPORTED`).
- `System` creates `data/incoming`, `data/archive`, `data/quarantine`, `data/database`, `data/backups`, `outputs`, `models`, and `logs`. The database file is `data/database/man_price.sqlite3`, schema version 1. A second overlapping operation raises if `data/database/operation.lock` exists.
- `update` scans `data/incoming`, or another directory passed as `--folder`. Only PDF files directly in that folder are read (`Path.iterdir`), not subfolders. The SHA-256 of the file is the identity. The same bytes are not inserted again. Originals stay in `incoming`. A copy is stored under `data/archive` named by the hash. A failed file is copied to `data/quarantine` with a JSON reason; the incoming file is left in place.
- Review APIs on `System` / `Database`: `override`, `effective` (optional `as_of`), `reparse`, `link_project`, `evidence`, `render_evidence`. Reparse that disagrees with a retained override adds `OVERRIDE_CONFLICT` and keeps the manual value. `link_project` requires a reason and an actor and appends `case_link_events`. Same MAN family can be proposed as a revision candidate; a different family is not merged only because the vehicle type matches. The highest revision is not automatically the effective contract.
- Comparison and export: `compare_documents` and `compare_versions`. `export_excel` writes the sheets Documents, Vehicles, Prices, Configurations, Configuration_Diff, Version_History, Equipment_Dictionary, Field_Evidence, Data_Quality, Manual_Review, Update_Log, and Model_Evaluation. Configuration_Diff in that export is limited to the earliest 20 documents. Excel amounts are shown in EUR; SQLite and JSON keep cents. `export_json_csv` and `report_html` write the other business exports. `german_draft` builds a German inquiry draft. JSON/CSV are not a full database backup. `parsed_document_*.json` can contain source text and is not an external report.
- `backup` / `restore` use the SQLite backup API. The ZIP contains the database, `manifest.json`, and, if those files exist, `config.example.yaml`, `config.yaml`, and `requirements.txt`. With `include_pdfs=True` (the default) it also stores the archived PDFs. Restore checks ZIP member names, integrity, `PRAGMA user_version` 1, and source hashes, and rejects unexpected members.
- The notebook `MAN_Price_Intelligence.ipynb` has 31 cells: 18 markdown and 13 code. Headings run from environment check through backup. Later headings (comparables, training, evaluation, scenarios) describe work that phase 1 does not enable. `src/man_price/ui.py` builds an ipywidgets workbench when that stack is installed: folder path, upload into `incoming`, update, override, reparse, compare, evidence image, German draft, export, backup, and restore.

The CLI is `python -m man_price`. Commands are `init`, `update`, `status`, `export`, and `backup`. Optional flags are `--root` (default: current directory) and, for `update`, `--folder`.

### Repository layout

| Path | Role |
| --- | --- |
| `src/man_price/` | Package: parser, SQLite, service, compare, export, backup, widget UI, CLI. |
| `MAN_Price_Intelligence.ipynb` | Main notebook. `notebooks/README.md` points here so a second copy is not maintained. |
| `tests/test_phase1.py` | Pytest module. It reads `tests/real_expectations.json`, which is not in this checkout. |
| `pyproject.toml` | Package `man-price-intelligence` 0.1.0, Python `>=3.11,<3.14`, dependencies PyMuPDF 1.26.7 and openpyxl 3.1.5. |
| `requirements.txt` | Those two packages plus pytest 9.1.1. |
| `requirements-notebook.txt` | `requirements.txt` plus pinned JupyterLab, notebook, ipywidgets, nbformat, nbclient, and ipykernel. |
| `config.example.yaml` | Phase 1 declaration, not a loader. |
| `CHANGELOG.md` | 0.1.0 notes, dated 2026-10-19 in that file. |
| `MODEL_CARD_zh.md` | States that no price model is trained. |
| `TEST_REPORT_zh.md` | Records a Linux pytest run; see Notes. |
| `ml/cc/exercises/linear_regression_taxi.ipynb` | A Google Colab linear-regression exercise. It is not wired to `man_price`. The notebook contains its own Apache-2.0 header. |

### Requirements

- Python 3.11, 3.12, or 3.13 (`requires-python` in `pyproject.toml`). `TEST_REPORT_zh.md` names Python 3.12.15 on Linux for the recorded run.
- Network access only if pip must download wheels. The parser does not upload PDFs.
- For the notebook UI: the pins in `requirements-notebook.txt`, and a kernel from that environment. The recorded notebook run in `TEST_REPORT_zh.md` did not have ipywidgets, so it followed the path without widgets.

Windows install commands in the previous README were explicitly not re-tested on that machine. The commands below are the same steps with a POSIX layout.

### Quick start

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-notebook.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m man_price --root . init
.venv/bin/python -m man_price --root . update
.venv/bin/python -m man_price --root . status
```

Place PDFs in `data/incoming` before `update`. `--folder` selects another directory.

```bash
.venv/bin/python -m man_price --root . export
.venv/bin/python -m man_price --root . backup
```

On Windows the same modules are invoked with `py -3.12` and `.\.venv\Scripts\python.exe`. Open `MAN_Price_Intelligence.ipynb` in the environment above and run the cells in order if you want the notebook instead of the CLI.

`pytest` is listed as:

```bash
.venv/bin/python -m pytest -q
```

That command imports `tests/real_expectations.json` and the PDF paths inside it. Those files are absent from this git checkout, so pytest cannot collect the real-document tests until they are supplied locally and kept out of a public remote.

### Notes

- `TEST_REPORT_zh.md` records 40 passed tests on Linux, and a sequential run of the 13 code cells with zero cell errors. It also lists what was not run: Windows installation, browser widgets, OCR, multi-vehicle split, and anything in the unimplemented ML and savings phases. This README does not re-run that report.
- Do not store live procurement files in a public remote. Exports can still contain commercial text. External drafts are separate from internal fields; the code does not send them.
- Schema version is stored in `schema_migrations`. The current program initializes version 1 and does not ship a v1-to-v2 migration.
- If a process is killed, `data/database/operation.lock` can remain. Remove it only after every related Python process has stopped.
- There is no `LICENSE` file for this package. The taxi exercise notebook is a separate file with its own license header.

<a id="readme-de"></a>

## Deutsch

### Überblick

`man_price` ist ein Python-Paket für einen lokalen Benutzer. Es liest PDFs mit PyMuPDF, hält eine nur anhängende SQLite-Historie und kann diese Historie exportieren oder sichern. `config.example.yaml` nennt Phase 1, `local_only: true` und `auto_train_enabled: false`. Die Datei ist eine Fähigkeitsnotiz. Die Anwendung lädt sie nicht als Laufzeitkonfiguration; Trainingswerte dort schalten kein Training ein.

`training_status()` liefert `status: not_enabled`, `qualified_training_samples: 0` und `champion: None`. Reservierte Tabellen späterer Phasen sind kein ausgeliefertes Modell. In diesem Code gibt es keine externe API, kein Cloud-OCR, keinen Hintergrunddienst, keinen Mailversand und keine Bestellzusage.

Beträge in der Datenbank sind ganzzahlige Eurocent. Historische Preiszeilen nicht aufsummieren: `Database.effective()` ist der fachliche Lesezugriff. Manuelle Korrekturen sind zusätzliche Zeilen (alter Wert, neuer Wert, Grund, Person, UTC-Zeit). Sie überschreiben den ursprünglichen Parse nicht.

Dieser Stand enthält keine Beschaffungs-PDFs, keine SQLite-Datenbank und kein `outputs/`. `.gitignore` schließt `data/`, `outputs/`, `models/`, `logs/`, `*.pdf`, Tabellen, Datenbankdateien und `tests/real_expectations.json` aus.

### Funktionsumfang

- `parse_pdf` (Parserversion `man-native-2026/0.1.0`) nimmt eine `.pdf` von höchstens 50 MB und 300 Seiten an, die mit `%PDF-` beginnt. Verschlüsselte Dateien werden abgelehnt. Der Parser speichert Seitentext, Feldbelege (Seite, Rohtext, Bounding Box, Methode) und Konfigurationszeilen. Er geht nicht ins Netz und erfindet keinen fehlenden Betrag. Gescannte oder gemischte Seiten werden für OCR markiert; OCR ist nicht implementiert. Mehrere Fahrzeuge oder mehrere ausgewiesene Einzelpreise können die automatische Zuordnung sperren (`MULTI_VEHICLE_UNSUPPORTED`).
- `System` legt `data/incoming`, `data/archive`, `data/quarantine`, `data/database`, `data/backups`, `outputs`, `models` und `logs` an. Die Datenbankdatei ist `data/database/man_price.sqlite3`, Schemaversion 1. Eine zweite überlappende Operation bricht ab, wenn `data/database/operation.lock` existiert.
- `update` liest `data/incoming` oder ein anderes Verzeichnis über `--folder`. Gelesen werden nur PDF-Dateien direkt in diesem Ordner (`Path.iterdir`), keine Unterordner. Die SHA-256-Summe ist die Identität. Dieselben Bytes werden nicht erneut eingefügt. Originale bleiben in `incoming`. Eine Kopie liegt unter `data/archive` mit dem Hash als Namen. Eine fehlgeschlagene Datei wird nach `data/quarantine` kopiert, mit JSON-Grund; die Datei in `incoming` bleibt liegen.
- Prüfschnittstellen an `System` / `Database`: `override`, `effective` (optional `as_of`), `reparse`, `link_project`, `evidence`, `render_evidence`. Weicht ein erneuter Parse von einer behaltenen Korrektur ab, entsteht `OVERRIDE_CONFLICT`, der manuelle Wert bleibt. `link_project` verlangt Grund und Person und hängt `case_link_events` an. Dieselbe MAN-Familie kann als Revisionskandidat vorgeschlagen werden; eine andere Familie wird nicht allein wegen desselben Fahrzeugtyps zusammengeführt. Die höchste Revision ist nicht automatisch der gültige Vertrag.
- Vergleich und Export: `compare_documents` und `compare_versions`. `export_excel` schreibt die Blätter Documents, Vehicles, Prices, Configurations, Configuration_Diff, Version_History, Equipment_Dictionary, Field_Evidence, Data_Quality, Manual_Review, Update_Log und Model_Evaluation. Configuration_Diff in diesem Export ist auf die frühesten 20 Dokumente begrenzt. Excel zeigt EUR; SQLite und JSON behalten Cent. `export_json_csv` und `report_html` schreiben die übrigen fachlichen Exporte. `german_draft` baut einen deutschen Anfragetext. JSON/CSV sind keine vollständige Datenbanksicherung. `parsed_document_*.json` kann Quelltext enthalten und ist kein externer Bericht.
- `backup` / `restore` nutzen die SQLite-Backup-API. Das ZIP enthält die Datenbank, `manifest.json` und, falls vorhanden, `config.example.yaml`, `config.yaml` und `requirements.txt`. Mit `include_pdfs=True` (Vorgabe) auch die archivierten PDFs. Restore prüft Mitgliedsnamen, Integrität, `PRAGMA user_version` 1 und Quell-Hashes und lehnt unerwartete Einträge ab.
- Das Notebook `MAN_Price_Intelligence.ipynb` hat 31 Zellen: 18 Markdown und 13 Code. Die Überschriften laufen von der Umgebungsprüfung bis zur Sicherung. Spätere Überschriften (Vergleichsfälle, Training, Bewertung, Szenarien) beschreiben Arbeit, die Phase 1 nicht einschaltet. `src/man_price/ui.py` baut eine ipywidgets-Oberfläche, wenn dieser Stack installiert ist: Ordner, Upload nach `incoming`, Update, Korrektur, Reparse, Vergleich, Belegbild, deutscher Entwurf, Export, Backup und Restore.

Die Kommandozeile ist `python -m man_price`. Befehle: `init`, `update`, `status`, `export`, `backup`. Optional `--root` (Vorgabe: aktuelles Verzeichnis) und bei `update` `--folder`.

### Repository-Aufbau

| Pfad | Aufgabe |
| --- | --- |
| `src/man_price/` | Paket: Parser, SQLite, Dienst, Vergleich, Export, Backup, Widget-Oberfläche, CLI. |
| `MAN_Price_Intelligence.ipynb` | Hauptnotebook. `notebooks/README.md` verweist hierher, damit keine zweite Kopie gepflegt wird. |
| `tests/test_phase1.py` | Pytest-Modul. Es liest `tests/real_expectations.json`, die in diesem Stand fehlt. |
| `pyproject.toml` | Paket `man-price-intelligence` 0.1.0, Python `>=3.11,<3.14`, Abhängigkeiten PyMuPDF 1.26.7 und openpyxl 3.1.5. |
| `requirements.txt` | Diese beiden Pakete plus pytest 9.1.1. |
| `requirements-notebook.txt` | `requirements.txt` plus festgeschriebene JupyterLab-, Notebook-, ipywidgets-, nbformat-, nbclient- und ipykernel-Versionen. |
| `config.example.yaml` | Erklärung zu Phase 1, kein Lader. |
| `CHANGELOG.md` | Notizen zu 0.1.0, in der Datei mit Datum 2026-10-19. |
| `MODEL_CARD_zh.md` | Stellt fest, dass kein Preismodell trainiert ist. |
| `TEST_REPORT_zh.md` | Protokolliert einen Pytest-Lauf unter Linux; siehe Hinweise. |
| `ml/cc/exercises/linear_regression_taxi.ipynb` | Eine Google-Colab-Übung zur linearen Regression. Sie ist nicht mit `man_price` verbunden. Das Notebook trägt einen eigenen Apache-2.0-Kopf. |

### Voraussetzungen

- Python 3.11, 3.12 oder 3.13 (`requires-python` in `pyproject.toml`). `TEST_REPORT_zh.md` nennt für den protokollierten Lauf Python 3.12.15 unter Linux.
- Netz nur, wenn pip Wheels laden muss. Der Parser lädt keine PDFs hoch.
- Für die Notebook-Oberfläche: die Pins in `requirements-notebook.txt` und ein Kernel aus dieser Umgebung. Der in `TEST_REPORT_zh.md` beschriebene Notebook-Lauf hatte kein ipywidgets und ging deshalb den Weg ohne Widgets.

Die Windows-Befehle der früheren README waren dort ausdrücklich nicht erneut auf dem Rechner geprüft. Unten stehen dieselben Schritte in POSIX-Form.

### Schnellstart

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-notebook.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m man_price --root . init
.venv/bin/python -m man_price --root . update
.venv/bin/python -m man_price --root . status
```

PDFs vor `update` nach `data/incoming` legen. `--folder` wählt ein anderes Verzeichnis.

```bash
.venv/bin/python -m man_price --root . export
.venv/bin/python -m man_price --root . backup
```

Unter Windows dieselben Module mit `py -3.12` und `.\.venv\Scripts\python.exe`. `MAN_Price_Intelligence.ipynb` in dieser Umgebung öffnen und die Zellen der Reihe nach ausführen, wenn das Notebook statt der Kommandozeile genutzt werden soll.

`pytest` ist vorgesehen als:

```bash
.venv/bin/python -m pytest -q
```

Der Lauf importiert `tests/real_expectations.json` und die darin genannten PDF-Pfade. Diese Dateien fehlen in diesem Git-Stand. Die Tests an echten Dokumenten lassen sich erst sammeln, wenn die Dateien lokal liegen und nicht in ein öffentliches Remote gelangen.

### Hinweise

- `TEST_REPORT_zh.md` verzeichnet 40 bestandene Tests unter Linux und einen sequenziellen Lauf der 13 Codezellen ohne Zellfehler. Nicht gelaufen sind laut Bericht Windows-Installation, Browser-Widgets, OCR, die Aufteilung mehrerer Fahrzeuge und alles aus den nicht gebauten ML- und Einsparungsphasen. Diese README wiederholt den Lauf nicht.
- Lebende Beschaffungsdateien nicht in ein öffentliches Remote legen. Exporte können weiter kommerziellen Text enthalten. Externe Entwürfe sind von internen Feldern getrennt; der Code versendet sie nicht.
- Die Schemaversion steht in `schema_migrations`. Das Programm initialisiert Version 1 und liefert keine Migration von v1 auf v2.
- Wird ein Prozess beendet, kann `data/database/operation.lock` liegen bleiben. Die Datei erst entfernen, wenn alle zugehörigen Python-Prozesse gestoppt sind.
- Für dieses Paket gibt es keine `LICENSE`-Datei. Das Taxi-Notebook ist eine eigene Datei mit eigenem Lizenzkopf.

<a id="readme-zh"></a>

## 中文

### 概述

`man_price` 是单用户的 Python 包。它用 PyMuPDF 读取本地 PDF，把只追加的历史放在 SQLite 里，并可以导出或备份。`config.example.yaml` 写明阶段 1、`local_only: true` 和 `auto_train_enabled: false`。该文件是能力说明，程序不会把它当作运行时配置加载，因此修改其中的训练项不会启用训练。

`training_status()` 返回 `status: not_enabled`、`qualified_training_samples: 0` 和 `champion: None`。为后续阶段预留的表不是已交付的模型。这段代码里没有外部 API、云 OCR、后台服务、邮件发送或采购承诺。

数据库中的金额是整数欧分。不要把所有历史价格行相加：业务读取入口是 `Database.effective()`。人工修正是追加记录（旧值、新值、原因、操作者、UTC 时间），不覆盖原始解析。

当前检出不含采购 PDF、SQLite 数据库或 `outputs/`。`.gitignore` 排除 `data/`、`outputs/`、`models/`、`logs/`、`*.pdf`、表格、数据库文件以及 `tests/real_expectations.json`。

### 功能说明

- `parse_pdf`（解析器版本 `man-native-2026/0.1.0`）接受以 `%PDF-` 开头、不超过 50 MB 且不超过 300 页的 `.pdf`。加密文件会被拒绝。解析器记录页面文本、字段证据（页码、原文、坐标框、方法）和配置行。它不访问网络，也不补造缺失金额。扫描页或混合页会被标成需要 OCR；OCR 本身没有实现。多辆车或多个明确单价可以阻止自动的车辆与价格对应（`MULTI_VEHICLE_UNSUPPORTED`）。
- `System` 会创建 `data/incoming`、`data/archive`、`data/quarantine`、`data/database`、`data/backups`、`outputs`、`models` 和 `logs`。数据库文件为 `data/database/man_price.sqlite3`，架构版本 1。若 `data/database/operation.lock` 已存在，重叠的第二次操作会失败。
- `update` 扫描 `data/incoming`，或用 `--folder` 指定的另一个目录。只读取该目录中直接存放的 PDF（`Path.iterdir`），不进入子目录。文件的 SHA-256 是身份。相同字节不会再次入库。原件留在 `incoming`。副本按哈希放在 `data/archive`。失败文件会复制到 `data/quarantine` 并附上 JSON 原因；`incoming` 中的原件保留。
- `System` / `Database` 上的复核接口：`override`、`effective`（可选 `as_of`）、`reparse`、`link_project`、`evidence`、`render_evidence`。重新解析若与保留的人工值不一致，会增加 `OVERRIDE_CONFLICT`，人工值仍然优先。`link_project` 要求原因和操作者，并追加 `case_link_events`。同一 MAN family 可以成为修订候选；不同 family 不会仅因车型相同而合并。最高 revision 不会自动成为有效合同。
- 比较与导出：`compare_documents` 和 `compare_versions`。`export_excel` 写出工作表 Documents、Vehicles、Prices、Configurations、Configuration_Diff、Version_History、Equipment_Dictionary、Field_Evidence、Data_Quality、Manual_Review、Update_Log 和 Model_Evaluation。该导出里的 Configuration_Diff 只覆盖最早的 20 份文档。Excel 以 EUR 显示金额；SQLite 和 JSON 保留欧分。`export_json_csv` 和 `report_html` 写出其余业务导出。`german_draft` 生成德语询问草稿。JSON/CSV 不是完整数据库备份。`parsed_document_*.json` 可能含原文，不是对外报告。
- `backup` / `restore` 使用 SQLite backup API。ZIP 包含数据库、`manifest.json`，以及若存在则一并放入的 `config.example.yaml`、`config.yaml` 和 `requirements.txt`。`include_pdfs=True`（默认）时还包含归档 PDF。恢复会检查 ZIP 成员名、完整性、`PRAGMA user_version` 是否为 1 以及原件哈希，并拒绝意料之外的成员。
- 笔记本 `MAN_Price_Intelligence.ipynb` 有 31 个单元：18 个 Markdown、13 个代码。标题从环境检查一直到备份。后面的标题（可比项目、训练、评估、情景）描述的是阶段 1 没有启用的工作。安装了相应组件时，`src/man_price/ui.py` 会做 ipywidgets 工作台：文件夹、上传到 `incoming`、更新、修正、重新解析、比较、证据图、德语草稿、导出、备份和恢复。

命令行是 `python -m man_price`。子命令为 `init`、`update`、`status`、`export`、`backup`。可选 `--root`（默认当前目录）；`update` 还可以用 `--folder`。

### 仓库结构

| 路径 | 作用 |
| --- | --- |
| `src/man_price/` | 包：解析器、SQLite、服务、比较、导出、备份、控件界面、命令行。 |
| `MAN_Price_Intelligence.ipynb` | 主笔记本。`notebooks/README.md` 指向这里，避免维护第二份副本。 |
| `tests/test_phase1.py` | Pytest 模块。它读取本检出中不存在的 `tests/real_expectations.json`。 |
| `pyproject.toml` | 包名 `man-price-intelligence` 0.1.0，Python `>=3.11,<3.14`，依赖 PyMuPDF 1.26.7 和 openpyxl 3.1.5。 |
| `requirements.txt` | 上述两个包加上 pytest 9.1.1。 |
| `requirements-notebook.txt` | `requirements.txt` 再加上固定版本的 JupyterLab、notebook、ipywidgets、nbformat、nbclient 和 ipykernel。 |
| `config.example.yaml` | 阶段 1 声明，不是加载器。 |
| `CHANGELOG.md` | 0.1.0 说明，文件中的日期为 2026-10-19。 |
| `MODEL_CARD_zh.md` | 说明没有训练价格模型。 |
| `TEST_REPORT_zh.md` | 记录了一次 Linux 上的 pytest；见说明。 |
| `ml/cc/exercises/linear_regression_taxi.ipynb` | Google Colab 的线性回归练习，未接入 `man_price`。笔记本自带 Apache-2.0 许可头。 |

### 环境要求

- Python 3.11、3.12 或 3.13（`pyproject.toml` 的 `requires-python`）。`TEST_REPORT_zh.md` 记录的运行环境是 Linux 上的 Python 3.12.15。
- 只有在 pip 需要下载 wheel 时才用到网络。解析器不会上传 PDF。
- 笔记本界面需要 `requirements-notebook.txt` 中的版本，以及该环境中的内核。`TEST_REPORT_zh.md` 记录的笔记本运行没有 ipywidgets，因此走的是无控件路径。

旧 README 中的 Windows 命令当时写明尚未在该机器上复测。下面给出等价的 POSIX 步骤。

### 快速开始

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-notebook.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m man_price --root . init
.venv/bin/python -m man_price --root . update
.venv/bin/python -m man_price --root . status
```

在 `update` 之前把 PDF 放进 `data/incoming`。`--folder` 用于选择其他目录。

```bash
.venv/bin/python -m man_price --root . export
.venv/bin/python -m man_price --root . backup
```

在 Windows 上用 `py -3.12` 和 `.\.venv\Scripts\python.exe` 调用同一模块。若使用笔记本而不是命令行，在上述环境中打开 `MAN_Price_Intelligence.ipynb` 并按顺序运行单元。

测试命令为：

```bash
.venv/bin/python -m pytest -q
```

该命令会导入 `tests/real_expectations.json` 以及其中的 PDF 路径。这些文件不在本次 Git 检出中。只有在本地提供、并且不放进公开远程仓库时，真实文档测试才能被收集。

### 说明

- `TEST_REPORT_zh.md` 记录 Linux 上 40 项测试通过，以及 13 个代码单元顺序执行且没有单元错误。报告同时写明未执行的部分：Windows 安装、浏览器控件、OCR、多车辆拆分，以及尚未实现的机器学习与节省阶段。本 README 没有重跑该报告。
- 不要把正在使用的采购文件放进公开远程仓库。导出仍可能含有商业文本。对外草稿与内部字段分开；代码不会发送它们。
- 架构版本记在 `schema_migrations`。当前程序初始化版本 1，没有提供从 v1 到 v2 的迁移。
- 进程被强制结束后，可能留下 `data/database/operation.lock`。只有在相关 Python 进程都已停止后才能删除它。
- 本包没有 `LICENSE` 文件。出租车练习笔记本是另一份文件，自带许可头。
