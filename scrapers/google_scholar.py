"""
Google Scholar scraper using the scholarly library.
"""

import re
import time
from typing import Optional, List, Tuple, Dict
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from scholarly import scholarly, ProxyGenerator
from tenacity import retry, stop_after_attempt, wait_exponential

from models import (
    Publication, Author, ResearcherProfile, 
    PublicationType, AuthorRole
)
from config import config


class GoogleScholarScraper:
    """Scraper for Google Scholar profiles and publications."""
    
    def __init__(self, use_proxy: bool = False):
        """
        Initialize the scraper.
        
        Args:
            use_proxy: Whether to use free proxies (slower but avoids blocking)
        """
        self.use_proxy = use_proxy
        if use_proxy:
            self._setup_proxy()
    
    def _setup_proxy(self):
        """Set up proxy for avoiding rate limits."""
        pg = ProxyGenerator()
        # Use free proxies (can be slow)
        pg.FreeProxies()
        scholarly.use_proxy(pg)
    
    @staticmethod
    def extract_scholar_id(url: str) -> Optional[str]:
        """
        Extract the Google Scholar author ID from a profile URL.
        
        Args:
            url: Google Scholar profile URL
            
        Returns:
            The author ID or None if not found
        """
        # Pattern: https://scholar.google.com/citations?user=AUTHOR_ID&...
        patterns = [
            r'citations\?.*user=([a-zA-Z0-9_-]+)',
            r'citations\?user=([a-zA-Z0-9_-]+)',
            r'user=([a-zA-Z0-9_-]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        # Maybe the user just provided the ID directly
        if re.match(r'^[a-zA-Z0-9_-]+$', url):
            return url
            
        return None
    
    @retry(stop=stop_after_attempt(config.MAX_RETRIES), 
           wait=wait_exponential(multiplier=1, min=4, max=10))
    def get_author_profile(self, scholar_id: str) -> Optional[ResearcherProfile]:
        """
        Fetch an author's profile from Google Scholar.
        
        Args:
            scholar_id: The Google Scholar author ID
            
        Returns:
            ResearcherProfile object or None if not found
        """
        try:
            # Search for the author by ID
            author = scholarly.search_author_id(scholar_id)
            
            if not author:
                return None
            
            # Fill in all available details
            author = scholarly.fill(author, sections=['basics', 'indices', 'coauthors'])
            
            # Create the profile
            profile = ResearcherProfile(
                name=author.get('name', 'Unknown'),
                scholar_id=scholar_id,
                affiliation=author.get('affiliation', ''),
                email=author.get('email_domain', ''),
                h_index=author.get('hindex'),
                i10_index=author.get('i10index'),
                total_citations=author.get('citedby'),
                interests=author.get('interests', []),
                google_scholar_url=f"https://scholar.google.com/citations?user={scholar_id}"
            )
            
            return profile
            
        except Exception as e:
            print(f"Error fetching author profile: {e}")
            raise
    
    def _determine_author_role(
        self, 
        researcher_name: str, 
        authors: List[Author]
    ) -> Tuple[AuthorRole, int]:
        """
        Determine the researcher's role in the publication.
        
        Args:
            researcher_name: Name of the researcher
            authors: List of authors
            
        Returns:
            Tuple of (AuthorRole, position)
        """
        if not authors:
            return AuthorRole.UNKNOWN, 0
        
        # Normalize researcher name for comparison
        researcher_name_lower = researcher_name.lower()
        researcher_parts = set(researcher_name_lower.split())
        
        position = 0
        for i, author in enumerate(authors):
            author_name_lower = author.name.lower()
            author_parts = set(author_name_lower.split())
            
            # Check for name match (handling different name formats)
            if (researcher_name_lower in author_name_lower or 
                author_name_lower in researcher_name_lower or
                len(researcher_parts & author_parts) >= 2):
                position = i + 1
                break
        
        if position == 0:
            return AuthorRole.UNKNOWN, 0
        
        # Determine role based on position
        is_first = position == 1
        is_last = position == len(authors) and len(authors) > 1
        
        # Check if corresponding author
        is_corresponding = any(
            a.is_corresponding for a in authors 
            if a.name.lower() in researcher_name_lower or 
               researcher_name_lower in a.name.lower()
        )
        
        if is_first and is_corresponding:
            return AuthorRole.FIRST_AND_CORRESPONDING, position
        elif is_first:
            return AuthorRole.FIRST_AUTHOR, position
        elif is_corresponding:
            return AuthorRole.CORRESPONDING_AUTHOR, position
        elif is_last:
            return AuthorRole.LAST_AUTHOR, position
        else:
            return AuthorRole.CO_AUTHOR, position
    
    def _parse_publication(
        self, 
        pub_data: dict, 
        researcher_name: str
    ) -> Publication:
        """
        Parse a publication from scholarly data.
        
        Args:
            pub_data: Publication data from scholarly
            researcher_name: Name of the researcher
            
        Returns:
            Publication object
        """
        # Parse authors
        authors_str = pub_data.get('author', '')
        author_names = [a.strip() for a in authors_str.split(' and ')]
        if len(author_names) == 1 and ',' in author_names[0]:
            # Try comma separation
            author_names = [a.strip() for a in authors_str.split(',')]
        
        authors = [Author(name=name) for name in author_names if name]
        
        # Determine publication type
        pub_type = PublicationType.OTHER
        venue = pub_data.get('journal', '') or pub_data.get('venue', '') or ''
        
        if 'conference' in venue.lower() or 'proceedings' in venue.lower():
            pub_type = PublicationType.CONFERENCE_PAPER
        elif 'journal' in venue.lower() or pub_data.get('journal'):
            pub_type = PublicationType.JOURNAL_ARTICLE
        elif 'arxiv' in venue.lower():
            pub_type = PublicationType.PREPRINT
        elif 'book' in venue.lower():
            pub_type = PublicationType.BOOK_CHAPTER
        
        # Create publication
        pub = Publication(
            title=pub_data.get('title', 'Untitled'),
            authors=authors,
            year=pub_data.get('year'),
            publication_date=(
                pub_data.get('publication_date')
                or pub_data.get('pub_date')
                or pub_data.get('date')
                or (str(pub_data.get('year')) if pub_data.get('year') else None)
            ),
            journal_name=pub_data.get('journal', ''),
            publisher=pub_data.get('publisher', ''),
            publication_type=pub_type,
            citation_count=pub_data.get('num_citations', 0),
            url=pub_data.get('pub_url', ''),
            google_scholar_url=pub_data.get('pub_url', ''),
            abstract=pub_data.get('abstract', ''),
            volume=pub_data.get('volume'),
            issue=pub_data.get('issue') or pub_data.get('number'),
            pages=pub_data.get('pages'),
        )
        
        # Set conference name if applicable
        if pub_type == PublicationType.CONFERENCE_PAPER:
            pub.conference_name = venue
        
        # Determine researcher's role
        role, position = self._determine_author_role(researcher_name, authors)
        pub.researcher_role = role
        pub.researcher_position = position
        
        return pub

    @staticmethod
    def _normalize_meta_key(key: str) -> str:
        return (key or "").strip().lower()

    @staticmethod
    def _first_nonempty(*values: Optional[str]) -> Optional[str]:
        for v in values:
            if v is None:
                continue
            v2 = str(v).strip()
            if v2:
                return v2
        return None

    def _extract_citation_meta(self, html: str) -> Dict[str, List[str]]:
        """
        Extract publisher metadata from HTML meta tags.
        Returns dict: key -> list of values (order preserved).
        """
        soup = BeautifulSoup(html, "lxml")
        metas: Dict[str, List[str]] = {}
        for m in soup.find_all("meta"):
            name = m.get("name") or m.get("property") or m.get("itemprop")
            content = m.get("content")
            if not name or not content:
                continue
            k = self._normalize_meta_key(name)
            v = str(content).strip()
            if not v:
                continue
            metas.setdefault(k, []).append(v)
        return metas

    def _looks_like_google_scholar_url(self, url: str) -> bool:
        try:
            host = (urlparse(url).netloc or "").lower()
            return "scholar.google" in host
        except Exception:
            return False

    def enrich_publication_from_landing_page(self, pub: Publication) -> Publication:
        """
        Best-effort enrichment by visiting the publication landing page (pub.url).
        Uses common meta tags like citation_doi/citation_issn/citation_volume/etc.
        """
        if not pub.url:
            return pub

        if self._looks_like_google_scholar_url(pub.url):
            return pub

        try:
            headers = {"User-Agent": config.USER_AGENT}
            resp = requests.get(
                pub.url,
                headers=headers,
                timeout=config.REQUEST_TIMEOUT,
                allow_redirects=True,
            )
            if resp.status_code >= 400 or not resp.text:
                return pub

            meta = self._extract_citation_meta(resp.text)

            pub.doi = self._first_nonempty(pub.doi, (meta.get("citation_doi") or [None])[0])

            issn_vals = meta.get("citation_issn") or meta.get("prism.issn") or []
            eissn_vals = meta.get("citation_eissn") or meta.get("prism.eissn") or []
            pub.issn = self._first_nonempty(pub.issn, issn_vals[0] if issn_vals else None)
            pub.eissn = self._first_nonempty(pub.eissn, eissn_vals[0] if eissn_vals else None)

            pub.journal_name = self._first_nonempty(
                pub.journal_name,
                (meta.get("citation_journal_title") or [None])[0],
                (meta.get("prism.publicationname") or [None])[0],
            )
            pub.conference_name = self._first_nonempty(
                pub.conference_name,
                (meta.get("citation_conference_title") or [None])[0],
            )
            pub.publisher = self._first_nonempty(
                pub.publisher,
                (meta.get("citation_publisher") or [None])[0],
                (meta.get("dc.publisher") or [None])[0],
            )

            pub.volume = self._first_nonempty(pub.volume, (meta.get("citation_volume") or [None])[0])
            pub.issue = self._first_nonempty(
                pub.issue,
                (meta.get("citation_issue") or [None])[0],
                (meta.get("citation_number") or [None])[0],
            )

            first_page = (meta.get("citation_firstpage") or [None])[0]
            last_page = (meta.get("citation_lastpage") or [None])[0]
            pub.page_start = self._first_nonempty(pub.page_start, first_page)
            pub.page_end = self._first_nonempty(pub.page_end, last_page)
            if not pub.pages and pub.page_start and pub.page_end:
                pub.pages = f"{pub.page_start}-{pub.page_end}"

            pub.publication_date = self._first_nonempty(
                pub.publication_date,
                (meta.get("citation_publication_date") or [None])[0],
                (meta.get("citation_online_date") or [None])[0],
                (meta.get("dc.date") or [None])[0],
            )
            pub.date_of_issue = self._first_nonempty(
                pub.date_of_issue,
                (meta.get("citation_issue_date") or [None])[0],
                (meta.get("citation_date") or [None])[0],
            )

        except Exception:
            return pub

        return pub

    def enrich_publications_from_links(
        self,
        publications: List[Publication],
        limit: Optional[int] = None,
    ) -> List[Publication]:
        """
        Best-effort: visit each publication URL and extract missing details.
        """
        if not publications:
            return publications

        subset = publications[:limit] if limit else publications
        for i, pub in enumerate(subset, 1):
            time.sleep(1.0 / max(config.GOOGLE_SCHOLAR_RATE_LIMIT, 0.1))
            subset[i - 1] = self.enrich_publication_from_landing_page(pub)

        if limit:
            return subset + publications[limit:]
        return subset
    
    @retry(stop=stop_after_attempt(config.MAX_RETRIES), 
           wait=wait_exponential(multiplier=1, min=4, max=10))
    def get_publications(
        self, 
        scholar_id: str, 
        researcher_name: str,
        limit: Optional[int] = None
    ) -> List[Publication]:
        """
        Fetch all publications for an author.
        
        Args:
            scholar_id: The Google Scholar author ID
            researcher_name: Name of the researcher
            limit: Maximum number of publications to fetch (None for all)
            
        Returns:
            List of Publication objects
        """
        publications = []
        
        try:
            # Get author with publications
            author = scholarly.search_author_id(scholar_id)
            author = scholarly.fill(author, sections=['publications'])
            
            pubs_data = author.get('publications', [])
            
            if limit:
                pubs_data = pubs_data[:limit]
            
            for i, pub_summary in enumerate(pubs_data):
                try:
                    # Rate limiting
                    time.sleep(1.0 / config.GOOGLE_SCHOLAR_RATE_LIMIT)
                    
                    # Get full publication details
                    pub_filled = scholarly.fill(pub_summary)
                    bib = pub_filled.get('bib', {})
                    
                    # Merge summary and filled data
                    pub_data = {
                        **bib,
                        'num_citations': pub_filled.get('num_citations', 0),
                        'pub_url': pub_filled.get('pub_url', ''),
                    }
                    
                    pub = self._parse_publication(pub_data, researcher_name)
                    publications.append(pub)
                    
                    print(f"  [{i+1}/{len(pubs_data)}] Fetched: {pub.title[:50]}...")
                    
                except Exception as e:
                    print(f"  Error fetching publication {i+1}: {e}")
                    # Create a minimal publication entry
                    pub = Publication(
                        title=pub_summary.get('bib', {}).get('title', 'Unknown'),
                        year=pub_summary.get('bib', {}).get('year'),
                        citation_count=pub_summary.get('num_citations', 0)
                    )
                    publications.append(pub)
            
        except Exception as e:
            print(f"Error fetching publications: {e}")
            raise
        
        return publications
    
    def fetch_complete_profile(
        self, 
        profile_url: str,
        publication_limit: Optional[int] = None
    ) -> Optional[ResearcherProfile]:
        """
        Fetch a complete researcher profile with all publications.
        
        Args:
            profile_url: Google Scholar profile URL or author ID
            publication_limit: Maximum number of publications to fetch
            
        Returns:
            Complete ResearcherProfile or None if not found
        """
        # Extract scholar ID
        scholar_id = self.extract_scholar_id(profile_url)
        
        if not scholar_id:
            print(f"Could not extract Scholar ID from: {profile_url}")
            return None
        
        print(f"Fetching profile for Scholar ID: {scholar_id}")
        
        # Get basic profile
        profile = self.get_author_profile(scholar_id)
        
        if not profile:
            print("Could not fetch author profile")
            return None
        
        print(f"Found researcher: {profile.name}")
        print(f"Affiliation: {profile.affiliation}")
        print(f"H-index: {profile.h_index}, Citations: {profile.total_citations}")
        
        # Get publications
        print("\nFetching publications...")
        publications = self.get_publications(
            scholar_id, 
            profile.name,
            limit=publication_limit
        )
        
        profile.publications = publications
        print(f"\nFetched {len(publications)} publications")
        
        return profile
