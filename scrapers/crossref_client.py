"""
CrossRef API client for enriching publication metadata.
CrossRef is free and provides DOI-based metadata including ISSN, volume, pages, etc.
"""

import time
import re
from typing import Optional, List, Dict, Any
from habanero import Crossref
from tenacity import retry, stop_after_attempt, wait_exponential

from models import Publication, Author
from config import config


class CrossRefClient:
    """Client for the CrossRef API to enrich publication metadata."""
    
    def __init__(self, mailto: Optional[str] = None):
        """
        Initialize the CrossRef client.
        
        Args:
            mailto: Email for polite pool (faster rate limits)
        """
        self.mailto = mailto or config.CROSSREF_MAILTO
        self.cr = Crossref(mailto=self.mailto)
        self.last_request_time = 0
    
    def _rate_limit(self):
        """Implement rate limiting."""
        elapsed = time.time() - self.last_request_time
        wait_time = 1.0 / config.CROSSREF_RATE_LIMIT
        if elapsed < wait_time:
            time.sleep(wait_time - elapsed)
        self.last_request_time = time.time()
    
    def _clean_title(self, title: str) -> str:
        """Clean title for better matching."""
        # Remove special characters and extra whitespace
        title = re.sub(r'[^\w\s]', ' ', title.lower())
        title = ' '.join(title.split())
        return title
    
    def _extract_issn(self, item: Dict[str, Any]) -> tuple:
        """Extract ISSN and eISSN from CrossRef item."""
        issn = None
        eissn = None
        
        issn_list = item.get('ISSN', [])
        issn_types = item.get('issn-type', [])
        
        for issn_info in issn_types:
            if issn_info.get('type') == 'print':
                issn = issn_info.get('value')
            elif issn_info.get('type') == 'electronic':
                eissn = issn_info.get('value')
        
        # Fallback if types not specified
        if not issn and issn_list:
            issn = issn_list[0]
        if not eissn and len(issn_list) > 1:
            eissn = issn_list[1]
            
        return issn, eissn
    
    def _extract_pages(self, item: Dict[str, Any]) -> tuple:
        """Extract page information from CrossRef item."""
        pages = item.get('page', '')
        page_start = None
        page_end = None
        article_number = item.get('article-number')
        
        if pages and '-' in pages:
            parts = pages.split('-')
            if len(parts) == 2:
                page_start = parts[0].strip()
                page_end = parts[1].strip()
        elif pages:
            page_start = pages
            
        return pages, page_start, page_end, article_number
    
    def _extract_authors(self, item: Dict[str, Any]) -> List[Author]:
        """Extract authors from CrossRef item."""
        authors = []
        
        for author_data in item.get('author', []):
            name_parts = []
            if author_data.get('given'):
                name_parts.append(author_data['given'])
            if author_data.get('family'):
                name_parts.append(author_data['family'])
            
            if name_parts:
                author = Author(
                    name=' '.join(name_parts),
                    affiliation=', '.join(
                        aff.get('name', '') 
                        for aff in author_data.get('affiliation', [])
                    ) or None
                )
                authors.append(author)
        
        return authors
    
    def _extract_date(self, item: Dict[str, Any]) -> tuple:
        """Extract publication date from CrossRef item."""
        year = None
        pub_date = None
        
        # Try different date fields
        date_fields = [
            'published-print',
            'published-online', 
            'issued',
            'created'
        ]
        
        for field in date_fields:
            if field in item:
                date_parts = item[field].get('date-parts', [[]])
                if date_parts and date_parts[0]:
                    parts = date_parts[0]
                    if len(parts) >= 1:
                        year = parts[0]
                    if len(parts) >= 2:
                        month = str(parts[1]).zfill(2)
                        day = str(parts[2]).zfill(2) if len(parts) >= 3 else '01'
                        pub_date = f"{year}-{month}-{day}"
                    break
        
        return year, pub_date
    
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
            author: Optional author name for better matching
            year: Optional publication year
            
        Returns:
            CrossRef item dict or None
        """
        self._rate_limit()
        
        try:
            # Build query
            query = title
            
            # Search with filters
            filters = {}
            if year:
                # Search within a 2-year window
                filters['from-pub-date'] = str(year - 1)
                filters['until-pub-date'] = str(year + 1)
            
            # Perform search
            results = self.cr.works(
                query=query,
                query_author=author,
                filter=filters if filters else None,
                limit=5
            )
            
            if not results or 'message' not in results:
                return None
            
            items = results['message'].get('items', [])
            
            if not items:
                return None
            
            # Find best match by title similarity
            clean_search_title = self._clean_title(title)
            
            best_match = None
            best_score = 0
            
            for item in items:
                item_titles = item.get('title', [])
                if not item_titles:
                    continue
                    
                item_title = item_titles[0] if isinstance(item_titles, list) else item_titles
                clean_item_title = self._clean_title(item_title)
                
                # Simple word overlap score
                search_words = set(clean_search_title.split())
                item_words = set(clean_item_title.split())
                
                if not search_words:
                    continue
                    
                overlap = len(search_words & item_words)
                score = overlap / max(len(search_words), len(item_words))
                
                if score > best_score:
                    best_score = score
                    best_match = item
            
            # Only return if good match (>60% word overlap)
            if best_score >= 0.6:
                return best_match
                
            return None
            
        except Exception as e:
            print(f"CrossRef search error: {e}")
            return None
    
    @retry(stop=stop_after_attempt(config.MAX_RETRIES),
           wait=wait_exponential(multiplier=1, min=2, max=10))
    def get_by_doi(self, doi: str) -> Optional[Dict[str, Any]]:
        """
        Get publication metadata by DOI.
        
        Args:
            doi: The DOI of the publication
            
        Returns:
            CrossRef item dict or None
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
            
            result = self.cr.works(ids=doi)
            
            if result and 'message' in result:
                return result['message']
                
            return None
            
        except Exception as e:
            print(f"CrossRef DOI lookup error: {e}")
            return None
    
    def enrich_publication(self, publication: Publication) -> Publication:
        """
        Enrich a publication with CrossRef metadata.
        
        Args:
            publication: Publication to enrich
            
        Returns:
            Enriched publication
        """
        item = None
        
        # Try DOI first
        if publication.doi:
            item = self.get_by_doi(publication.doi)
        
        # Fall back to title search
        if not item and publication.title:
            author_name = None
            if publication.authors:
                author_name = publication.authors[0].name
            
            item = self.search_by_title(
                publication.title,
                author=author_name,
                year=publication.year
            )
        
        if not item:
            return publication
        
        # Extract and update metadata
        # DOI
        if not publication.doi and item.get('DOI'):
            publication.doi = item['DOI']
        
        # ISSN
        issn, eissn = self._extract_issn(item)
        if issn:
            publication.issn = issn
        if eissn:
            publication.eissn = eissn
        
        # Volume and Issue
        if item.get('volume') and not publication.volume:
            publication.volume = item['volume']
        if item.get('issue') and not publication.issue:
            publication.issue = item['issue']
        
        # Pages
        pages, page_start, page_end, article_number = self._extract_pages(item)
        if pages and not publication.pages:
            publication.pages = pages
        if page_start and not publication.page_start:
            publication.page_start = page_start
        if page_end and not publication.page_end:
            publication.page_end = page_end
        if article_number and not publication.article_number:
            publication.article_number = article_number
        
        # Journal name
        if not publication.journal_name:
            container = item.get('container-title', [])
            if container:
                publication.journal_name = container[0] if isinstance(container, list) else container
        
        # Publisher
        if not publication.publisher and item.get('publisher'):
            publication.publisher = item['publisher']
        
        # Date
        year, pub_date = self._extract_date(item)
        if year and not publication.year:
            publication.year = year
        if pub_date and not publication.publication_date:
            publication.publication_date = pub_date
        
        # Update authors with affiliations if we have better data
        if item.get('author') and len(item['author']) > 0:
            crossref_authors = self._extract_authors(item)
            if crossref_authors and len(crossref_authors) >= len(publication.authors):
                # Merge affiliation data
                for i, cr_author in enumerate(crossref_authors):
                    if i < len(publication.authors):
                        if cr_author.affiliation and not publication.authors[i].affiliation:
                            publication.authors[i].affiliation = cr_author.affiliation
        
        # URL
        if not publication.url and item.get('URL'):
            publication.url = item['URL']
        
        publication.crossref_verified = True
        
        return publication
    
    def enrich_publications(
        self, 
        publications: List[Publication],
        progress_callback=None
    ) -> List[Publication]:
        """
        Enrich multiple publications with CrossRef metadata.
        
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
                print(f"Error enriching publication '{pub.title}': {e}")
                enriched.append(pub)
        
        return enriched
