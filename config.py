"""
Configuration settings for the Bibliometric Profile Builder.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Application configuration."""
    
    # API Keys (set these in .env file or environment variables)
    SCOPUS_API_KEY = os.getenv("SCOPUS_API_KEY", "")
    SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "")
    
    # Rate limiting settings (requests per second)
    GOOGLE_SCHOLAR_RATE_LIMIT = 0.5  # 1 request per 2 seconds (be gentle)
    CROSSREF_RATE_LIMIT = 5  # CrossRef allows 50/sec but we'll be conservative
    SCOPUS_RATE_LIMIT = 2
    SEMANTIC_SCHOLAR_RATE_LIMIT = 3
    
    # Retry settings
    MAX_RETRIES = 3
    RETRY_WAIT_SECONDS = 5
    
    # Request timeouts (in seconds)
    REQUEST_TIMEOUT = 30
    
    # Output settings
    DEFAULT_OUTPUT_FILENAME = "bibliometric_profile.xlsx"
    
    # CrossRef API settings
    CROSSREF_MAILTO = os.getenv("CROSSREF_MAILTO", "your-email@example.com")
    
    # User agent for requests
    USER_AGENT = "BibliometricProfileBuilder/1.0 (Academic Research Tool)"


# Create a global config instance
config = Config()
