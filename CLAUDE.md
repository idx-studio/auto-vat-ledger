# VAT Purchase Evidence Automation (Claude Code Spec)

## Project Goal
Automate monthly VAT purchase evidence collection from **two Gmail inboxes**, record each purchase in a **Markdown table**, and download/store receipt files (mostly PDFs) into a predefined local folder structure. Any failed downloads must be logged and require manual follow-up.

---

## Key Requirements

### Inputs
- Target year/month: `YYYY-MM`

### Data Sources
- Gmail account #1 (Inbox)
- Gmail account #2 (Inbox)

### Reference Data
Maintain reference dataset for improved email matching:
- `providers`: Known vendors/providers list
- `keywords`: Initial keywords include `세금계산서`, `invoice`, `subscription`, `billing`, `국세청`
- `cost_type_map`: Mapping for categorization
- Store in dedicated file (e.g., `reference_data.md`)

### Process
1. User inputs target `year` and `month`
2. Load reference dataset
3. Access both Gmail accounts and search for purchase evidence
4. For each matched item: create record, append to MD table, create folder structure
5. Download receipt files to per-item folders
6. Log failures for manual follow-up

### Output Artifacts
1. **Run Markdown File**: Timestamped table of all collected records
2. **Local Folder Structure**: `/<base>/<YYYY-MM>/<id>/` with receipt files

### Record Schema
- `id`: `YYYY-MM-0000`
- `date`: `YYYY-MM-DD`
- `provider`
- `cost_type`
- `description` (e.g., `Notion subscription - Nov 2025`)
- `total_amount`

---

## Clarifying Questions

### 1. Tech Stack
**Question**: What language/framework would you prefer?
- Options: Python, Node.js, Other?
- **Answer**: Python (best for Gmail API, file operations, and CLI automation)

### 2. Gmail Authentication
**Question**: Do you have OAuth credentials set up already, or should we plan for that setup?
- **Answer**: Plan for setup (Google Cloud Project → Enable Gmail API → OAuth credentials → token per account)

### 3. Base Folder Path
**Question**: Where should downloaded receipts be stored?
- Example: `~/Documents/vat-receipts/`
- **Answer**: `~/Desktop/vat-receipts/`

### 4. Reference Data Format
**Question**: What format for `reference_data`?
- Options: Markdown, JSON, YAML?
- **Answer**: YAML (human-readable, supports comments, easy to parse with PyYAML)

### 5. Project Structure
**Question**: Is this a CLI tool, standalone script, or integration into the `auto-vat-ledger` repo?
- **Answer**: CLI tool (run with `python main.py --month 2025-01`, can automate via cron)

---

## Implementation Progress
- [x] Tech stack decided
- [x] Gmail auth setup planned
- [x] Project structure initialized
- [x] Reference data schema defined
- [x] Core automation logic implemented
- [x] Gmail search/matching implemented
- [x] File download logic implemented
- [x] Markdown table generation implemented
- [x] Failure handling implemented

## Usage

```bash
# Authenticate Gmail accounts (first time setup)
python -m vat_automation auth

# Test connection
python -m vat_automation test-connection

# List configured providers
python -m vat_automation list-providers

# Run for a specific month
python -m vat_automation run --month 2025-01

# Dry run (preview without downloading)
python -m vat_automation run --month 2025-01 --dry-run
```

