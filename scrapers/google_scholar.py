"""
Google Scholar scraper using the scholarly library.
"""

import re
import time
from typing import Optional, List, Tuple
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
            journal_name=pub_data.get('journal', ''),
            publisher=pub_data.get('publisher', ''),
            publication_type=pub_type,
            citation_count=pub_data.get('num_citations', 0),
            url=pub_data.get('pub_url', ''),
            google_scholar_url=pub_data.get('pub_url', ''),
            abstract=pub_data.get('abstract', ''),
            volume=pub_data.get('volume'),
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
