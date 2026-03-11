"""
Data models for bibliometric information.
"""

from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class AuthorRole(Enum):
    """Role of the researcher in the publication."""
    FIRST_AUTHOR = "First Author"
    CORRESPONDING_AUTHOR = "Corresponding Author"
    FIRST_AND_CORRESPONDING = "First & Corresponding Author"
    CO_AUTHOR = "Co-Author"
    LAST_AUTHOR = "Last Author"
    UNKNOWN = "Unknown"


class PublicationType(Enum):
    """Type of publication."""
    JOURNAL_ARTICLE = "Journal Article"
    CONFERENCE_PAPER = "Conference Paper"
    BOOK_CHAPTER = "Book Chapter"
    BOOK = "Book"
    THESIS = "Thesis"
    PREPRINT = "Preprint"
    PATENT = "Patent"
    OTHER = "Other"


@dataclass
class Author:
    """Represents an author of a publication."""
    name: str
    affiliation: Optional[str] = None
    is_corresponding: bool = False
    author_id: Optional[str] = None  # Scholar ID, ORCID, etc.
    email: Optional[str] = None


@dataclass
class Publication:
    """Represents a single publication with all bibliometric details."""
    
    # Basic info
    title: str
    authors: List[Author] = field(default_factory=list)
    year: Optional[int] = None
    publication_date: Optional[str] = None
    
    # Publication venue
    journal_name: Optional[str] = None
    conference_name: Optional[str] = None
    publisher: Optional[str] = None
    publication_type: PublicationType = PublicationType.OTHER
    
    # Identifiers
    doi: Optional[str] = None
    issn: Optional[str] = None
    eissn: Optional[str] = None  # Electronic ISSN
    isbn: Optional[str] = None
    pmid: Optional[str] = None  # PubMed ID
    arxiv_id: Optional[str] = None
    
    # Volume/Issue/Pages
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None  # e.g., "123-145"
    page_start: Optional[str] = None
    page_end: Optional[str] = None
    article_number: Optional[str] = None
    
    # Indexing status
    is_scopus_indexed: Optional[bool] = None
    is_wos_indexed: Optional[bool] = None  # Web of Science
    scopus_id: Optional[str] = None
    wos_id: Optional[str] = None
    
    # Citations
    citation_count: Optional[int] = None
    citation_count_scopus: Optional[int] = None
    
    # Researcher's role in this publication
    researcher_role: AuthorRole = AuthorRole.UNKNOWN
    researcher_position: Optional[int] = None  # 1-indexed position in author list
    
    # Additional metadata
    abstract: Optional[str] = None
    keywords: List[str] = field(default_factory=list)
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    
    # Source tracking
    google_scholar_url: Optional[str] = None
    crossref_verified: bool = False
    scopus_verified: bool = False
    
    def get_author_names(self) -> List[str]:
        """Return list of author names."""
        return [author.name for author in self.authors]
    
    def get_coauthors_string(self) -> str:
        """Return comma-separated string of all authors."""
        return ", ".join(self.get_author_names())
    
    def get_venue(self) -> str:
        """Return the publication venue (journal or conference)."""
        if self.journal_name:
            return self.journal_name
        elif self.conference_name:
            return self.conference_name
        return ""
    
    def get_pages_string(self) -> str:
        """Return formatted page string."""
        if self.pages:
            return self.pages
        elif self.page_start and self.page_end:
            return f"{self.page_start}-{self.page_end}"
        elif self.page_start:
            return self.page_start
        elif self.article_number:
            return f"Article {self.article_number}"
        return ""


@dataclass
class ResearcherProfile:
    """Represents a researcher's complete profile."""
    
    # Basic info
    name: str
    scholar_id: Optional[str] = None
    affiliation: Optional[str] = None
    email: Optional[str] = None
    
    # Identifiers
    orcid: Optional[str] = None
    scopus_author_id: Optional[str] = None
    researcher_id: Optional[str] = None  # Web of Science
    
    # Metrics
    h_index: Optional[int] = None
    h_index_scopus: Optional[int] = None
    i10_index: Optional[int] = None
    total_citations: Optional[int] = None
    
    # Profile URLs
    google_scholar_url: Optional[str] = None
    scopus_profile_url: Optional[str] = None
    orcid_url: Optional[str] = None
    
    # Research interests
    interests: List[str] = field(default_factory=list)
    
    # Publications
    publications: List[Publication] = field(default_factory=list)
    
    # Timestamps
    profile_fetched_at: Optional[datetime] = None
    
    @property
    def total_publications(self) -> int:
        """Return total number of publications."""
        return len(self.publications)
    
    @property
    def scopus_indexed_count(self) -> int:
        """Return count of Scopus-indexed publications."""
        return sum(1 for p in self.publications if p.is_scopus_indexed)
    
    def get_publications_as_first_author(self) -> List[Publication]:
        """Return publications where researcher is first author."""
        return [
            p for p in self.publications 
            if p.researcher_role in [AuthorRole.FIRST_AUTHOR, AuthorRole.FIRST_AND_CORRESPONDING]
        ]
    
    def get_publications_as_corresponding_author(self) -> List[Publication]:
        """Return publications where researcher is corresponding author."""
        return [
            p for p in self.publications 
            if p.researcher_role in [AuthorRole.CORRESPONDING_AUTHOR, AuthorRole.FIRST_AND_CORRESPONDING]
        ]
