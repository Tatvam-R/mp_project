"""
Scrapers and API clients for bibliometric data sources.
"""

from .google_scholar import GoogleScholarScraper
from .crossref_client import CrossRefClient
from .scopus_client import ScopusClient
from .semantic_scholar_client import SemanticScholarClient

__all__ = [
    'GoogleScholarScraper',
    'CrossRefClient', 
    'ScopusClient',
    'SemanticScholarClient'
]
