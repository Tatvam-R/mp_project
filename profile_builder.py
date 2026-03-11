"""
Main profile builder that orchestrates data collection from multiple sources.
"""

from datetime import datetime
from typing import Optional, List, Callable
from tqdm import tqdm

from models import ResearcherProfile, Publication
from scrapers.google_scholar import GoogleScholarScraper
from scrapers.crossref_client import CrossRefClient
from scrapers.scopus_client import ScopusClient
from scrapers.semantic_scholar_client import SemanticScholarClient
from exporter import ExcelExporter


class BibliometricProfileBuilder:
    """
    Builds comprehensive bibliometric profiles by aggregating data from multiple sources.
    """
    
    def __init__(
        self,
        use_proxy: bool = False,
        scopus_api_key: Optional[str] = None,
        semantic_scholar_api_key: Optional[str] = None,
        crossref_email: Optional[str] = None
    ):
        """
        Initialize the profile builder.
        
        Args:
            use_proxy: Whether to use proxy for Google Scholar
            scopus_api_key: Optional Scopus API key
            semantic_scholar_api_key: Optional Semantic Scholar API key
            crossref_email: Email for CrossRef polite pool
        """
        self.scholar_scraper = GoogleScholarScraper(use_proxy=use_proxy)
        self.crossref_client = CrossRefClient(mailto=crossref_email)
        self.scopus_client = ScopusClient(api_key=scopus_api_key)
        self.semantic_scholar_client = SemanticScholarClient(api_key=semantic_scholar_api_key)
        self.exporter = ExcelExporter()
    
    def _print_progress(self, current: int, total: int, title: str):
        """Print progress message."""
        short_title = title[:40] + '...' if len(title) > 40 else title
        print(f"  [{current}/{total}] {short_title}")
    
    def build_profile(
        self,
        scholar_url: str,
        publication_limit: Optional[int] = None,
        enrich_crossref: bool = True,
        enrich_scopus: bool = True,
        enrich_semantic_scholar: bool = True,
        verbose: bool = True
    ) -> Optional[ResearcherProfile]:
        """
        Build a complete bibliometric profile from a Google Scholar URL.
        
        Args:
            scholar_url: Google Scholar profile URL or author ID
            publication_limit: Maximum number of publications to fetch
            enrich_crossref: Whether to enrich with CrossRef data
            enrich_scopus: Whether to enrich with Scopus data
            enrich_semantic_scholar: Whether to enrich with Semantic Scholar data
            verbose: Whether to print progress messages
            
        Returns:
            Complete ResearcherProfile or None if failed
        """
        if verbose:
            print("=" * 60)
            print("AUTOMATED BIBLIOMETRIC PROFILE BUILDER")
            print("=" * 60)
        
        # Step 1: Fetch Google Scholar profile
        if verbose:
            print("\n[Step 1/5] Fetching Google Scholar profile...")
        
        profile = self.scholar_scraper.fetch_complete_profile(
            scholar_url, 
            publication_limit=publication_limit
        )
        
        if not profile:
            print("Failed to fetch Google Scholar profile.")
            return None
        
        if verbose:
            print(f"\nFound {len(profile.publications)} publications")
        
        # Step 2: Enrich with CrossRef (free, reliable)
        if enrich_crossref and profile.publications:
            if verbose:
                print("\n[Step 2/5] Enriching with CrossRef metadata...")
            
            with tqdm(total=len(profile.publications), desc="CrossRef", disable=not verbose) as pbar:
                for i, pub in enumerate(profile.publications):
                    try:
                        profile.publications[i] = self.crossref_client.enrich_publication(pub)
                    except Exception as e:
                        if verbose:
                            print(f"  Warning: CrossRef error for '{pub.title[:30]}': {e}")
                    pbar.update(1)
        
        # Step 3: Enrich with Semantic Scholar (free)
        if enrich_semantic_scholar and profile.publications:
            if verbose:
                print("\n[Step 3/5] Enriching with Semantic Scholar metadata...")
            
            with tqdm(total=len(profile.publications), desc="Semantic Scholar", disable=not verbose) as pbar:
                for i, pub in enumerate(profile.publications):
                    try:
                        profile.publications[i] = self.semantic_scholar_client.enrich_publication(pub)
                    except Exception as e:
                        if verbose:
                            print(f"  Warning: Semantic Scholar error for '{pub.title[:30]}': {e}")
                    pbar.update(1)
        
        # Step 4: Check Scopus indexing (requires API key)
        if enrich_scopus and profile.publications:
            if self.scopus_client.is_configured:
                if verbose:
                    print("\n[Step 4/5] Checking Scopus indexing status...")
                
                with tqdm(total=len(profile.publications), desc="Scopus", disable=not verbose) as pbar:
                    for i, pub in enumerate(profile.publications):
                        try:
                            profile.publications[i] = self.scopus_client.enrich_publication(pub)
                        except Exception as e:
                            if verbose:
                                print(f"  Warning: Scopus error for '{pub.title[:30]}': {e}")
                        pbar.update(1)
            else:
                if verbose:
                    print("\n[Step 4/5] Skipping Scopus (no API key configured)")
        
        # Step 5: Set profile timestamp
        if verbose:
            print("\n[Step 5/5] Finalizing profile...")
        
        profile.profile_fetched_at = datetime.now()
        
        # Print summary
        if verbose:
            self._print_summary(profile)
        
        return profile
    
    def _print_summary(self, profile: ResearcherProfile):
        """Print a summary of the built profile."""
        print("\n" + "=" * 60)
        print("PROFILE SUMMARY")
        print("=" * 60)
        print(f"Researcher: {profile.name}")
        print(f"Affiliation: {profile.affiliation or 'N/A'}")
        print(f"H-Index: {profile.h_index or 'N/A'}")
        print(f"Total Citations: {profile.total_citations or 'N/A'}")
        print(f"Total Publications: {profile.total_publications}")
        
        # Count enrichment status
        crossref_count = sum(1 for p in profile.publications if p.crossref_verified)
        scopus_indexed = sum(1 for p in profile.publications if p.is_scopus_indexed)
        scopus_checked = sum(1 for p in profile.publications if p.is_scopus_indexed is not None)
        
        print(f"\nEnrichment Status:")
        print(f"  - CrossRef verified: {crossref_count}/{profile.total_publications}")
        print(f"  - Scopus indexed: {scopus_indexed}/{scopus_checked} (checked)")
        
        # Author role distribution
        first_author = len(profile.get_publications_as_first_author())
        corresponding = len(profile.get_publications_as_corresponding_author())
        
        print(f"\nAuthor Roles:")
        print(f"  - First author: {first_author}")
        print(f"  - Corresponding author: {corresponding}")
        print("=" * 60)
    
    def export_to_excel(
        self, 
        profile: ResearcherProfile, 
        output_path: Optional[str] = None
    ) -> str:
        """
        Export profile to Excel file.
        
        Args:
            profile: The profile to export
            output_path: Optional output path
            
        Returns:
            Path to the created file
        """
        return self.exporter.export(profile, output_path)
    
    def build_and_export(
        self,
        scholar_url: str,
        output_path: Optional[str] = None,
        publication_limit: Optional[int] = None,
        enrich_crossref: bool = True,
        enrich_scopus: bool = True,
        enrich_semantic_scholar: bool = True,
        verbose: bool = True
    ) -> Optional[str]:
        """
        Build profile and export to Excel in one step.
        
        Args:
            scholar_url: Google Scholar profile URL
            output_path: Optional output Excel file path
            publication_limit: Maximum publications to fetch
            enrich_crossref: Whether to use CrossRef
            enrich_scopus: Whether to use Scopus
            enrich_semantic_scholar: Whether to use Semantic Scholar
            verbose: Whether to print progress
            
        Returns:
            Path to Excel file or None if failed
        """
        profile = self.build_profile(
            scholar_url=scholar_url,
            publication_limit=publication_limit,
            enrich_crossref=enrich_crossref,
            enrich_scopus=enrich_scopus,
            enrich_semantic_scholar=enrich_semantic_scholar,
            verbose=verbose
        )
        
        if not profile:
            return None
        
        output_file = self.export_to_excel(profile, output_path)
        
        if verbose:
            print(f"\nExcel file created: {output_file}")
        
        return output_file
