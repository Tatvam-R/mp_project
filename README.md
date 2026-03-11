# Automated Bibliometric Profile Builder

A Python tool that builds comprehensive bibliometric profiles for researchers by aggregating data from multiple academic sources. Given a Google Scholar profile URL, it fetches all publications and enriches them with detailed metadata from CrossRef, Scopus, and Semantic Scholar.

## Features

- **Multi-source Data Aggregation**: Fetches data from Google Scholar, CrossRef, Scopus, and Semantic Scholar
- **Comprehensive Metadata**: Extracts title, authors, year, journal/conference, volume, issue, pages, DOI, ISSN, and more
- **Author Role Detection**: Identifies if the researcher is first author, corresponding author, or co-author
- **Scopus Indexing Status**: Checks whether each publication is indexed in Scopus
- **Excel Export**: Generates a well-formatted Excel file with multiple sheets (Profile, Publications, Statistics)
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

4. (Optional) Set up API keys:
```bash
# Copy the example environment file
copy .env.example .env  # Windows
cp .env.example .env    # Linux/Mac

# Edit .env and add your API keys
```

## Usage

### Simple Interactive Mode

Run the interactive script and follow the prompts:

```bash
python run.py
```

### Command Line Interface

```bash
# Basic usage
python main.py "https://scholar.google.com/citations?user=AUTHOR_ID"

# With options
python main.py "https://scholar.google.com/citations?user=AUTHOR_ID" \
    --output "researcher_profile.xlsx" \
    --limit 50

# Skip certain data sources
python main.py "https://scholar.google.com/citations?user=AUTHOR_ID" \
    --no-scopus \
    --no-semantic-scholar

# With Scopus API key
python main.py "https://scholar.google.com/citations?user=AUTHOR_ID" \
    --scopus-key "YOUR_API_KEY"
```

### CLI Options

| Option | Description |
|--------|-------------|
| `--output, -o` | Output Excel file path |
| `--limit, -l` | Maximum publications to fetch |
| `--no-crossref` | Skip CrossRef enrichment |
| `--no-scopus` | Skip Scopus enrichment |
| `--no-semantic-scholar` | Skip Semantic Scholar enrichment |
| `--use-proxy` | Use proxy for Google Scholar (slower) |
| `--scopus-key` | Scopus API key |
| `--quiet, -q` | Minimal output |

### Python API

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
4. Set the key in `.env` file or pass via `--scopus-key`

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

1. **Google Scholar Rate Limiting**: Google Scholar may temporarily block requests if too many are made. Use `--use-proxy` flag for heavy usage.

2. **Scopus Access**: Scopus API requires institutional access or a paid subscription for full features.

3. **Author Role Detection**: The tool uses name matching to determine author position. This may not be 100% accurate due to name variations.

4. **Corresponding Author**: Google Scholar doesn't explicitly mark corresponding authors. The tool only detects this from sources that provide this information.

## Troubleshooting

### "Could not extract Scholar ID"
Make sure the URL is a valid Google Scholar profile URL:
- ✅ `https://scholar.google.com/citations?user=XXXXXXXX`
- ❌ `https://scholar.google.com/scholar?q=author`

### "Rate limit exceeded"
Wait a few minutes and try again, or use the `--use-proxy` flag.

### "Scopus API: Invalid API key"
Check that your Scopus API key is correct and has the necessary permissions.

## Project Structure

```
Minor Project/
├── main.py              # CLI application
├── run.py               # Interactive script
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
├── .env.example         # Environment variables template
└── README.md            # This file
```

## License

This project is for educational and research purposes.

## Disclaimer

This tool is intended for academic research purposes. Please respect the terms of service of each data source. Excessive scraping of Google Scholar may result in temporary IP blocks.
