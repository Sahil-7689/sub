# B2B Cold-Outreach Pipeline CLI

An enterprise-grade, fully automated B2B cold-outreach CLI application written in Python 3.12+. Given a seed domain (e.g., `stripe.com`), it discovers lookalike companies, identifies decision-makers, resolves verified work emails, and sends personalized outbound campaigns—completely automated, robust against failures, and designed with credit-efficient checkpoint recovery.

---

## Key Features

1. **Autonomous B2B Pipeline**:
   * **Stage 1**: Lookalike company discovery via **Ocean.io API**.
   * **Stage 2**: Decision-maker identification (C-Level, founders, directors) via **Prospeo API**.
   * **Stage 3**: LinkedIn-to-work-email resolution via **Eazyreach API**.
   * **Stage 4**: Personalized outreach dispatch via **Brevo API**.
2. **State & Checkpoint Recovery (Resilience)**:
   * Uses a local SQLite database (`pipeline_state.db`) to record execution progress.
   * If interrupted, rerunning with the same seed domain will resume exactly where the pipeline stopped, preventing redundant API calls and saving credits.
3. **Safety Checkpoint**:
   * Generates a detailed terminal report summarizing companies, contacts, and verified emails found before prompting: `Proceed with sending emails? (yes/no)`.
4. **Reliability & Rate Limit Management**:
   * Out-of-the-box exponential backoff retries via `tenacity`.
   * Dynamic rate-limit (429), timeout, and network failure trapping.
   * Clean fallback JSON parsing to handle changing API response formats.

---

## Directory Structure

```text
/
├── .env.example            # Environment variables template
├── requirements.txt        # Third-party dependencies
├── email_template.html     # Customizable HTML email template
├── README.md               # Setup & Documentation
├── src/
│   ├── main.py             # CLI entrypoint (Typer)
│   ├── config.py           # Configuration loader (Pydantic)
│   ├── db.py               # SQLite State Manager
│   ├── clients/            # API Clients
│   │   ├── ocean_client.py
│   │   ├── prospeo_client.py
│   │   ├── eazyreach_client.py
│   │   └── brevo_client.py
│   ├── pipeline/           # Orchestration stages
│   │   ├── company_discovery.py
│   │   ├── contact_discovery.py
│   │   ├── email_resolution.py
│   │   └── outreach.py
│   ├── models/             # Pydantic data models
│   └── utils/              # Utilities (Logging, Tenacity retries)
└── tests/                  # Unit and integration tests
```

---

## Installation & Setup

### 1. Prerequisites
Ensure you have Python 3.12+ installed on your system.

### 2. Clone and Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
copy .env.example .env
```
Open `.env` and fill in your API credentials:
```ini
# Required API Keys
OCEAN_API_KEY=your_ocean_api_key_here
PROSPEO_API_KEY=your_prospeo_api_key_here
EAZYREACH_API_KEY=your_eazyreach_api_key_here
BREVO_API_KEY=your_brevo_api_key_here

# Sender Information
BREVO_SENDER_EMAIL=sender@example.com
BREVO_SENDER_NAME="Your Name"
```

---

## CLI Usage

Run the pipeline using the following command:

```bash
python src/main.py --domain stripe.com
```

### CLI Options

* `--domain` / `-d` **[Required]**: Seed domain to trigger the lookalike outreach pipeline.
* `--limit` / `-l` **[Optional]**: Maximum number of lookalike companies to discover. Default: `50`.
* `--delay` **[Optional]**: Throttling delay (in seconds) between outbound emails. Default: `2.0`.

---

## Safety Checkpoint & Campaign Personalization

Before any emails are sent via Brevo, the pipeline pauses and prints a beautiful statistics summary and a contact preview table in the terminal:

```text
┌──────────────────────────────────────────────┐
│  Safety Checkpoint: Pipeline Summary         │
├──────────────────────────────────────────────┤
│ Seed Company Domain          │ stripe.com    │
│ Total Lookalike Companies    │ 35            │
│ Total Contacts Found         │ 48            │
│ Total Verified Emails        │ 12            │
│ Estimated Emails to Send     │ 12            │
└──────────────────────────────────────────────┘
```

You will be prompted:
`Proceed with sending emails? [y/N]:`

Entering `y` triggers the email outreach. Entering `N` pauses execution, allowing you to review the database or make modifications before resuming.

### Email Personalization
Customize the outreach template by editing [email_template.html](file:///d:/sub/email_template.html). The pipeline supports the following placeholder tokens:
* `{name}`: Full name of the recipient (e.g., `John Doe`).
* `{first_name}`: Extracted first name (e.g., `John`).
* `{title}`: Job title (e.g., `VP Engineering`).
* `{company}`: Discovered company name (e.g., `Adyen`).
* `{sender_name}`: Enters `BREVO_SENDER_NAME` from the configuration.

---

## Testing

Run unit and integration tests using Python's built-in `unittest` runner:

```bash
python -m unittest discover -s tests -p "test_*.py"
```
