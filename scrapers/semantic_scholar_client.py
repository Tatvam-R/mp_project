"""
Semantic Scholar API client for additional publication metadata.
Semantic Scholar is free to use and provides good coverage of CS/AI papers.
"""

import time
import re
import requests
from typing import Optional, List, Dict, Any
from tenacity import retry, stop_after_attempt, wait_exponential

from models import Publication, Author, PublicationType
from config import config


class SemanticScholarClient:
    """Client for the Semantic Scholar API."""
    
    BASE_URL = "https://api.semanticscholar.org/graph/v1"
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the Semantic Scholar client.
        
        Args:
            api_key: Optional API key for higher rate limits
        """
        self.api_key = api_key or config.SEMANTIC_SCHOLAR_API_KEY
        self.last_request_time = 0
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers."""
        headers = {
            'Accept': 'application/json',
            'User-Agent': config.USER_AGENT
        }
        if self.api_key:
            headers['x-api-key'] = self.api_key
        return headers
    
    def _rate_limit(self):
        """Implement rate limiting."""
        elapsed = time.time() - self.last_request_time
        # Without API key: 100 requests per 5 minutes
        # With API key: higher limits
        wait_time = 1.0 / config.SEMANTIC_SCHOLAR_RATE_LIMIT
        if elapsed < wait_time:
            time.sleep(wait_time - elapsed)
        self.last_request_time = time.time()
    
    def _clean_title(self, title: str) -> str:
        """Clean title for matching."""
        title = re.sub(r'[^\w\s]', ' ', title.lower())
        return ' '.join(title.split())
    
    @retry(stop=stop_after_attempt(config.MAX_RETRIES),
           wait=wait_exponential(multiplier=1, min=2, max=10))
    def search_by_title(
        self, 
        title: str,
        year: Optional[int] = None,
        limit: int = 5
    ) -> Optional[Dict[str, Any]]:
        """
        Search for a paper by title.
        
        Args:
            title: Paper title
            year: Optional publication year
            limit: Maximum results to return
            
        Returns:
            Best matching paper or None
        """
        self._rate_limit()
        
        try:
            url = f"{self.BASE_URL}/paper/search"
            params = {
                'query': title,
                'limit': limit,
                'fields': 'paperId,title,abstract,year,venue,publicationVenue,'
                         'authors,citationCount,externalIds,isOpenAccess,'
                         'openAccessPdf,publicationTypes,journal'
            }
            
            if year:
                params['year'] = f"{year-1}-{year+1}"
            
            response = requests.get(
                url,
                headers=self._get_headers(),
                params=params,
                timeout=config.REQUEST_TIMEOUT
            )
            
            if response.status_code == 200:
                data = response.json()
                papers = data.get('data', [])
                
                if not papers:
                    return None
                
                # Find best match
                clean_search_title = self._clean_title(title)
                
                for paper in papers:
                    paper_title = paper.get('title', '')
                    clean_paper_title = self._clean_title(paper_title)
                    
                    search_words = set(clean_search_title.split())
                    paper_words = set(clean_paper_title.split())
                    
                    if not search_words:
                        continue
                    
                    overlap = len(search_words & paper_words)
                    score = overlap / max(len(search_words), len(paper_words))
                    
                    if score >= 0.6:
                        return paper
                
            elif response.status_code == 429:
                print("Semantic Scholar: Rate limit exceeded")
                
            return None
            
        except Exception as e:
            print(f"Semantic Scholar search error: {e}")
            return None
    
    @retry(stop=stop_after_attempt(config.MAX_RETRIES),
           wait=wait_exponential(multiplier=1, min=2, max=10))
    def get_by_doi(self, doi: str) -> Optional[Dict[str, Any]]:
        """
        Get paper by DOI.
        
        Args:
            doi: The DOI of the paper
            
        Returns:
            Paper data or None
        """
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
            
            url = f"{self.BASE_URL}/paper/DOI:{doi}"
            params = {
                'fields': 'paperId,title,abstract,year,venue,publicationVenue,'
                         'authors,citationCount,externalIds,isOpenAccess,'
                         'openAccessPdf,publicationTypes,journal'
            }
            
            response = requests.get(
                url,
                headers=self._get_headers(),
                params=params,
                timeout=config.REQUEST_TIMEOUT
            )
            
            if response.status_code == 200:
                return response.json()
                
            return None
            
        except Exception as e:
            print(f"Semantic Scholar DOI lookup error: {e}")
            return None
    
    def _extract_authors(self, paper: Dict[str, Any]) -> List[Author]:
        """Extract authors from paper data."""
        authors = []
        
        for author_data in paper.get('authors', []):
            author = Author(
                name=author_data.get('name', 'Unknown'),
                author_id=author_data.get('authorId')
            )
            authors.append(author)
        
        return authors
    
    def _determine_publication_type(self, paper: Dict[str, Any]) -> PublicationType:
        """Determine publication type from paper data."""
        pub_types = paper.get('publicationTypes', [])
        
        if 'JournalArticle' in pub_types:
            return PublicationType.JOURNAL_ARTICLE
        elif 'Conference' in pub_types:
            return PublicationType.CONFERENCE_PAPER
        elif 'Book' in pub_types:
            return PublicationType.BOOK
        elif 'BookSection' in pub_types:
            return PublicationType.BOOK_CHAPTER
        
        # Try to determine from venue
        venue = paper.get('venue', '').lower()
        if 'conference' in venue or 'proceedings' in venue or 'workshop' in venue:
            return PublicationType.CONFERENCE_PAPER
        elif 'journal' in venue:
            return PublicationType.JOURNAL_ARTICLE
        elif 'arxiv' in venue:
            return PublicationType.PREPRINT
        
        return PublicationType.OTHER
    
    def enrich_publication(self, publication: Publication) -> Publication:
        """
        Enrich a publication with Semantic Scholar metadata.
        
        Args:
            publication: Publication to enrich
            
        Returns:
            Enriched publication
        """
        paper = None
        
        # Try DOI first
        if publication.doi:
            paper = self.get_by_doi(publication.doi)
        
        # Fall back to title search
        if not paper and publication.title:
            paper = self.search_by_title(
                publication.title,
                year=publication.year
            )
        
        if not paper:
            return publication
        
        # Extract external IDs
        external_ids = paper.get('externalIds', {})
        
        # DOI
        if not publication.doi and external_ids.get('DOI'):
            publication.doi = external_ids['DOI']
        
        # ArXiv ID
        if not publication.arxiv_id and external_ids.get('ArXiv'):
            publication.arxiv_id = external_ids['ArXiv']
        
        # PubMed ID
        if not publication.pmid and external_ids.get('PubMed'):
            publication.pmid = external_ids['PubMed']
        
        # Journal info
        journal_info = paper.get('journal', {})
        if journal_info:
            if not publication.journal_name and journal_info.get('name'):
                publication.journal_name = journal_info['name']
            if not publication.volume and journal_info.get('volume'):
                publication.volume = journal_info['volume']
            if not publication.pages and journal_info.get('pages'):
                publication.pages = journal_info['pages']
        
        # Publication venue (for conferences)
        venue_info = paper.get('publicationVenue', {})
        if venue_info:
            venue_type = venue_info.get('type', '')
            if venue_type == 'conference' and not publication.conference_name:
                publication.conference_name = venue_info.get('name', '')
            if not publication.issn and venue_info.get('issn'):
                publication.issn = venue_info['issn']
        
        # Venue (fallback)
        if not publication.journal_name and not publication.conference_name:
            venue = paper.get('venue', '')
            if venue:
                pub_type = self._determine_publication_type(paper)
                if pub_type == PublicationType.CONFERENCE_PAPER:
                    publication.conference_name = venue
                else:
                    publication.journal_name = venue
        
        # Publication type
        if publication.publication_type == PublicationType.OTHER:
            publication.publication_type = self._determine_publication_type(paper)
        
        # Year
        if not publication.year and paper.get('year'):
            publication.year = paper['year']
        
        # Abstract
        if not publication.abstract and paper.get('abstract'):
            publication.abstract = paper['abstract']
        
        # Open access PDF
        oa_pdf = paper.get('openAccessPdf', {})
        if oa_pdf and not publication.pdf_url:
            publication.pdf_url = oa_pdf.get('url')
        
        return publication
    
    def enrich_publications(
        self, 
        publications: List[Publication],
        progress_callback=None
    ) -> List[Publication]:
        """
        Enrich multiple publications with Semantic Scholar metadata.
        
        Args:
            publications: List of publications to enrich
            progress_callback: Optional callback for progress updates
            
        Returns:
            List of enriched publications
        """
        enriched = []
        total = len(publications)
        
        for i, pub in enumerate(publications):
            try:
                enriched_pub = self.enrich_publication(pub)
                enriched.append(enriched_pub)
                
                if progress_callback:
                    progress_callback(i + 1, total, pub.title)
                    
            except Exception as e:
                print(f"Error enriching with Semantic Scholar '{pub.title}': {e}")
                enriched.append(pub)
        
        return enriched
