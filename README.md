# Automated Bibliometric Profile Builder

A Python web application that builds comprehensive bibliometric profiles for researchers by aggregating data from multiple academic sources. You enter a Google Scholar profile URL in the browser; the backend fetches publications and enriches them with CrossRef, Scopus, and Semantic Scholar. You can export to Excel with chosen columns and year filters without re-scraping (until the server restarts or the job expires from memory).

## Features

- **Multi-source Data Aggregation**: Fetches data from Google Scholar, CrossRef, Scopus, and Semantic Scholar
- **Comprehensive Metadata**: Extracts title, authors, year, journal/conference, volume, issue, pages, DOI, ISSN, and more
- **Author Role Detection**: Identifies if the researcher is first author, corresponding author, or co-author
- **Scopus Indexing Status**: Checks whether each publication is indexed in Scopus
- **Web UI + REST API**: Browser workflow and `/docs` OpenAPI
- **Excel Export**: Configurable columns, optional year range, multiple sheets (Profile, Publications, Statistics)
- **Rate Limiting**: Built-in rate limiting to avoid API blocks
- **Retry Logic**: Automatic retries for failed requests

## Output Excel Structure

The generated Excel file contains three sheets:

### 1. Researcher Profile
- Name, Affiliation, Google Scholar ID
- H-Index, i10-Index, Total Citations
- Research Interests

### 2. Publications
| Column | Description |
|--------|-------------|
| S.No. | Serial number |
| Title | Publication title |
| Authors | All authors (comma-separated) |
| Year | Publication year |
| Publication Date | Full date if available |
| Author Role | First Author / Corresponding Author / Co-Author / Last Author |
| Author Position | Numeric position in author list |
| Publication Type | Journal Article / Conference Paper / Book Chapter / etc. |
| Journal Name | Journal name (for journal articles) |
| Conference Name | Conference name (for conference papers) |
| Publisher | Publisher name |
| Volume | Volume number |
| Issue | Issue number |
| Pages | Page range (e.g., 123-145) |
| DOI | Digital Object Identifier |
| ISSN | International Standard Serial Number |
| eISSN | Electronic ISSN |
| Scopus Indexed | Yes / No / Unknown |
| Scopus ID | Scopus document ID |
| Citations (Scholar) | Citation count from Google Scholar |
| Citations (Scopus) | Citation count from Scopus |
| Keywords | Paper keywords |
| Abstract | Abstract (truncated to 500 chars) |
| URL | Publication URL |

### 3. Summary Statistics
- Publications by year
- Publications by type
- Author role distribution
- Scopus indexing breakdown

## Installation

1. Clone or download this project

2. Create a virtual environment (recommended):
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. (Optional) Create a `.env` file in the project root and set API keys (see **API Keys** below).

## Usage

### Web application

From the project root, with your virtual environment activated:

```bash
python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** for the UI. Interactive API documentation is at **http://127.0.0.1:8000/docs**.

The UI runs a **build job** (scrape + enrichment) once; after it completes you can download Excel multiple times with different column and year settings without triggering another scrape.

### Python API (library)

```python
from profile_builder import BibliometricProfileBuilder

# Initialize builder
builder = BibliometricProfileBuilder(
    scopus_api_key="your_key_here"  # Optional
)

# Build and export in one step
output_file = builder.build_and_export(
    scholar_url="https://scholar.google.com/citations?user=AUTHOR_ID",
    output_path="output.xlsx",
    publication_limit=None,  # Fetch all
    verbose=True
)

# Or build profile and export separately
profile = builder.build_profile(
    scholar_url="https://scholar.google.com/citations?user=AUTHOR_ID"
)

# Access profile data
print(f"Name: {profile.name}")
print(f"H-Index: {profile.h_index}")
print(f"Publications: {len(profile.publications)}")

for pub in profile.publications:
    print(f"- {pub.title} ({pub.year})")
    print(f"  Journal: {pub.journal_name}")
    print(f"  Role: {pub.researcher_role.value}")
    print(f"  Scopus: {pub.is_scopus_indexed}")
```

## API Keys

### Scopus API (Recommended)

Scopus API is required to check Scopus indexing status. Without it, the tool will still work but won't be able to verify Scopus indexing.

1. Go to [https://dev.elsevier.com/](https://dev.elsevier.com/)
2. Create an account (free for academic use)
3. Create an API key
4. Set the key in your `.env` file (`SCOPUS_API_KEY`)

### CrossRef (No Key Required)

CrossRef is free and doesn't require an API key. However, providing an email address (`CROSSREF_MAILTO` in `.env`) gives you access to the "polite pool" with better rate limits.

### Semantic Scholar (Optional)

Semantic Scholar works without an API key but with limited rate. For higher limits:
1. Go to [https://www.semanticscholar.org/product/api](https://www.semanticscholar.org/product/api)
2. Request API access
3. Add the key to `.env`

## Data Sources

| Source | API Key | Free | Data Provided |
|--------|---------|------|---------------|
| Google Scholar | No | Yes | Basic publication info, citations |
| CrossRef | No | Yes | DOI, ISSN, volume, pages, publisher |
| Semantic Scholar | Optional | Yes | Abstract, venue type, external IDs |
| Scopus | Required | Academic | Scopus indexing, Scopus citations |

## Limitations

1. **Google Scholar Rate Limiting**: Google Scholar may temporarily block requests if too many are made. In the web UI, enable **Use proxy** when starting a build if needed.

2. **Scopus Access**: Scopus API requires institutional access or a paid subscription for full features.

3. **Author Role Detection**: The tool uses name matching to determine author position. This may not be 100% accurate due to name variations.

4. **Corresponding Author**: Google Scholar doesn't explicitly mark corresponding authors. The tool only detects this from sources that provide this information.

## Troubleshooting

### "Could not extract Scholar ID"
Make sure the URL is a valid Google Scholar profile URL:
- ✅ `https://scholar.google.com/citations?user=XXXXXXXX`
- ❌ `https://scholar.google.com/scholar?q=author`

### "Rate limit exceeded"
Wait a few minutes and try again, or start a new build with **Use proxy** enabled in the UI.

### "Scopus API: Invalid API key"
Check that your Scopus API key is correct and has the necessary permissions.

## Project Structure

```
Minor Project/
├── api/
│   └── main.py          # FastAPI app, job API, static file mount
├── static/              # Web UI (HTML, CSS, JS)
├── profile_builder.py   # Main orchestrator
├── models.py            # Data models
├── config.py            # Configuration
├── exporter.py          # Excel export
├── scrapers/
│   ├── __init__.py
│   ├── google_scholar.py      # Google Scholar scraper
│   ├── crossref_client.py     # CrossRef API client
│   ├── scopus_client.py       # Scopus API client
│   └── semantic_scholar_client.py  # Semantic Scholar client
├── requirements.txt     # Dependencies
├── .env                 # API keys (create locally; do not commit)
└── README.md            # This file
```

## License

This project is for educational and research purposes.

## Disclaimer

This tool is intended for academic research purposes. Please respect the terms of service of each data source. Excessive scraping of Google Scholar may result in temporary IP blocks.
