"""
Scopus API client for checking indexing status and enriching publication metadata.
Requires a Scopus API key from Elsevier Developer Portal.
"""

import time
import re
import requests
from typing import Optional, List, Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential

from models import Publication, Author
from config import config


class ScopusClient:
    """Client for the Scopus API to check indexing and enrich metadata."""
    
    BASE_URL = "https://api.elsevier.com/content"
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the Scopus client.
        
        Args:
            api_key: Scopus API key (get from https://dev.elsevier.com/)
        """
        self.api_key = api_key or config.SCOPUS_API_KEY
        self.last_request_time = 0
        
        if not self.api_key:
            print("Warning: No Scopus API key provided. Scopus enrichment will be skipped.")
    
    @property
    def is_configured(self) -> bool:
        """Check if the client is properly configured."""
        return bool(self.api_key)
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers."""
        return {
            'X-ELS-APIKey': self.api_key,
            'Accept': 'application/json',
            'User-Agent': config.USER_AGENT
        }
    
    def _rate_limit(self):
        """Implement rate limiting."""
        elapsed = time.time() - self.last_request_time
        wait_time = 1.0 / config.SCOPUS_RATE_LIMIT
        if elapsed < wait_time:
            time.sleep(wait_time - elapsed)
        self.last_request_time = time.time()
    
    def _clean_title(self, title: str) -> str:
        """Clean title for matching."""
        title = re.sub(r'[^\w\s]', ' ', title.lower())
        return ' '.join(title.split())
    
    @retry(stop=stop_after_attempt(config.MAX_RETRIES),
           wait=wait_exponential(multiplier=1, min=2, max=10))
    def search_by_doi(self, doi: str) -> Optional[Dict[str, Any]]:
        """
        Search for a publication by DOI.
        
        Args:
            doi: The DOI of the publication
            
        Returns:
            Scopus search result or None
        """
        if not self.is_configured:
            return None
            
        self._rate_limit()
        
        try:
            # Clean DOI
            doi = doi.strip()
            if doi.startswith('https://doi.org/'):
                doi = doi[16:]
            elif doi.startswith('http://doi.org/'):
                doi = doi[15:]
            elif doi.startswith('doi:'):
                doi = doi[4:]
            
            url = f"{self.BASE_URL}/search/scopus"
            params = {
                'query': f'DOI({doi})',
                'field': 'dc:title,dc:creator,prism:coverDate,prism:publicationName,'
                        'prism:volume,prism:issueIdentifier,prism:pageRange,'
                        'prism:doi,citedby-count,eid,prism:issn,source-id,'
                        'affiliation,author'
            }
            
            response = requests.get(
                url, 
                headers=self._get_headers(),
                params=params,
                timeout=config.REQUEST_TIMEOUT
            )
            
            if response.status_code == 200:
                data = response.json()
                results = data.get('search-results', {}).get('entry', [])
                if results and results[0].get('eid'):
                    return results[0]
            elif response.status_code == 401:
                print("Scopus API: Invalid API key")
            elif response.status_code == 429:
                print("Scopus API: Rate limit exceeded")
                
            return None
            
        except Exception as e:
            print(f"Scopus DOI search error: {e}")
            return None
    
    @retry(stop=stop_after_attempt(config.MAX_RETRIES),
           wait=wait_exponential(multiplier=1, min=2, max=10))
    def search_by_title(
        self, 
        title: str, 
        author: Optional[str] = None,
        year: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Search for a publication by title.
        
        Args:
            title: Publication title
            author: Optional first author name
            year: Optional publication year
            
        Returns:
            Scopus search result or None
        """
        if not self.is_configured:
            return None
            
        self._rate_limit()
        
        try:
            # Build query
            query_parts = [f'TITLE("{title}")']
            
            if author:
                # Use first author's last name
                last_name = author.split()[-1] if author else None
                if last_name:
                    query_parts.append(f'AUTHOR-NAME({last_name})')
            
            if year:
                query_parts.append(f'PUBYEAR = {year}')
            
            query = ' AND '.join(query_parts)
            
            url = f"{self.BASE_URL}/search/scopus"
            params = {
                'query': query,
                'field': 'dc:title,dc:creator,prism:coverDate,prism:publicationName,'
                        'prism:volume,prism:issueIdentifier,prism:pageRange,'
                        'prism:doi,citedby-count,eid,prism:issn,source-id,'
                        'affiliation,author'
            }
            
            response = requests.get(
                url,
                headers=self._get_headers(),
                params=params,
                timeout=config.REQUEST_TIMEOUT
            )
            
            if response.status_code == 200:
                data = response.json()
                results = data.get('search-results', {}).get('entry', [])
                
                if not results:
                    return None
                
                # Find best match
                clean_search_title = self._clean_title(title)
                
                for result in results:
                    if not result.get('eid'):
                        continue
                        
                    result_title = result.get('dc:title', '')
                    clean_result_title = self._clean_title(result_title)
                    
                    # Check title similarity
                    search_words = set(clean_search_title.split())
                    result_words = set(clean_result_title.split())
                    
                    if not search_words:
                        continue
                    
                    overlap = len(search_words & result_words)
                    score = overlap / max(len(search_words), len(result_words))
                    
                    if score >= 0.6:
                        return result
                
            return None
            
        except Exception as e:
            print(f"Scopus title search error: {e}")
            return None
    
    def check_scopus_indexed(self, publication: Publication) -> bool:
        """
        Check if a publication is indexed in Scopus.
        
        Args:
            publication: The publication to check
            
        Returns:
            True if indexed in Scopus
        """
        if not self.is_configured:
            return False
        
        result = None
        
        # Try DOI first
        if publication.doi:
            result = self.search_by_doi(publication.doi)
        
        # Fall back to title search
        if not result and publication.title:
            author_name = None
            if publication.authors:
                author_name = publication.authors[0].name
                
            result = self.search_by_title(
                publication.title,
                author=author_name,
                year=publication.year
            )
        
        return result is not None
    
    def enrich_publication(self, publication: Publication) -> Publication:
        """
        Enrich a publication with Scopus metadata.
        
        Args:
            publication: Publication to enrich
            
        Returns:
            Enriched publication
        """
        if not self.is_configured:
            return publication
        
        result = None
        
        # Try DOI first
        if publication.doi:
            result = self.search_by_doi(publication.doi)
        
        # Fall back to title search
        if not result and publication.title:
            author_name = None
            if publication.authors:
                author_name = publication.authors[0].name
                
            result = self.search_by_title(
                publication.title,
                author=author_name,
                year=publication.year
            )
        
        if not result:
            publication.is_scopus_indexed = False
            return publication
        
        # Publication is in Scopus
        publication.is_scopus_indexed = True
        publication.scopus_verified = True
        
        # Extract Scopus ID (EID)
        publication.scopus_id = result.get('eid')
        
        # Extract citation count from Scopus
        citedby = result.get('citedby-count')
        if citedby:
            publication.citation_count_scopus = int(citedby)
        
        # Extract additional metadata if not already present
        if not publication.doi and result.get('prism:doi'):
            publication.doi = result['prism:doi']
        
        if not publication.journal_name and result.get('prism:publicationName'):
            publication.journal_name = result['prism:publicationName']
        
        if not publication.volume and result.get('prism:volume'):
            publication.volume = result['prism:volume']
        
        if not publication.issue and result.get('prism:issueIdentifier'):
            publication.issue = result['prism:issueIdentifier']
        
        if not publication.pages and result.get('prism:pageRange'):
            publication.pages = result['prism:pageRange']
        
        if not publication.issn and result.get('prism:issn'):
            publication.issn = result['prism:issn']
        
        # Extract publication date
        if not publication.publication_date and result.get('prism:coverDate'):
            publication.publication_date = result['prism:coverDate']
        
        return publication
    
    def enrich_publications(
        self, 
        publications: List[Publication],
        progress_callback=None
    ) -> List[Publication]:
        """
        Enrich multiple publications with Scopus metadata.
        
        Args:
            publications: List of publications to enrich
            progress_callback: Optional callback for progress updates
            
        Returns:
            List of enriched publications
        """
        if not self.is_configured:
            print("Scopus API not configured. Skipping Scopus enrichment.")
            return publications
        
        enriched = []
        total = len(publications)
        
        for i, pub in enumerate(publications):
            try:
                enriched_pub = self.enrich_publication(pub)
                enriched.append(enriched_pub)
                
                if progress_callback:
                    progress_callback(i + 1, total, pub.title)
                    
            except Exception as e:
                print(f"Error enriching with Scopus '{pub.title}': {e}")
                enriched.append(pub)
        
        return enriched


class ScopusSourceChecker:
    """
    Alternative approach: Check if a journal/conference is Scopus-indexed
    using Scopus source list.
    """
    
    def __init__(self, api_key: Optional[str] = None):
        """Initialize with API key."""
        self.api_key = api_key or config.SCOPUS_API_KEY
        self.source_cache = {}
    
    @property
    def is_configured(self) -> bool:
        """Check if configured."""
        return bool(self.api_key)
    
    def check_journal_indexed(self, issn: str) -> bool:
        """
        Check if a journal is Scopus-indexed by ISSN.
        
        Args:
            issn: The ISSN of the journal
            
        Returns:
            True if the journal is Scopus-indexed
        """
        if not self.is_configured or not issn:
            return False
        
        # Check cache
        if issn in self.source_cache:
            return self.source_cache[issn]
        
        try:
            url = "https://api.elsevier.com/content/serial/title"
            params = {'issn': issn}
            headers = {
                'X-ELS-APIKey': self.api_key,
                'Accept': 'application/json'
            }
            
            response = requests.get(
                url, 
                headers=headers, 
                params=params,
                timeout=config.REQUEST_TIMEOUT
            )
            
            if response.status_code == 200:
                data = response.json()
                # If we get a valid response, the journal is in Scopus
                entries = data.get('serial-metadata-response', {}).get('entry', [])
                is_indexed = len(entries) > 0
                self.source_cache[issn] = is_indexed
                return is_indexed
            
            self.source_cache[issn] = False
            return False
            
        except Exception as e:
            print(f"Error checking journal ISSN {issn}: {e}")
            return False
