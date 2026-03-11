"""
Excel exporter for bibliometric data.
Creates a comprehensive Excel file with researcher profile and publications.
"""

import os
from datetime import datetime
from typing import Optional
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.utils import get_column_letter

from models import ResearcherProfile, Publication, PublicationType


class ExcelExporter:
    """Export bibliometric data to Excel format."""
    
    # Column configuration for publications sheet
    PUBLICATION_COLUMNS = [
        ('S.No.', 'serial', 8),
        ('Title', 'title', 50),
        ('Authors', 'authors', 40),
        ('Year', 'year', 8),
        ('Publication Date', 'publication_date', 15),
        ('Author Role', 'researcher_role', 20),
        ('Author Position', 'researcher_position', 15),
        ('Publication Type', 'publication_type', 18),
        ('Journal Name', 'journal_name', 40),
        ('Conference Name', 'conference_name', 40),
        ('Publisher', 'publisher', 25),
        ('Volume', 'volume', 10),
        ('Issue', 'issue', 10),
        ('Pages', 'pages', 15),
        ('DOI', 'doi', 35),
        ('ISSN', 'issn', 15),
        ('eISSN', 'eissn', 15),
        ('Scopus Indexed', 'is_scopus_indexed', 15),
        ('Scopus ID', 'scopus_id', 20),
        ('Citations (Scholar)', 'citation_count', 18),
        ('Citations (Scopus)', 'citation_count_scopus', 18),
        ('Keywords', 'keywords', 30),
        ('Abstract', 'abstract', 60),
        ('URL', 'url', 40),
        ('Google Scholar URL', 'google_scholar_url', 40),
    ]
    
    def __init__(self):
        """Initialize the exporter."""
        self.header_font = Font(bold=True, color='FFFFFF')
        self.header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        self.header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        
        self.cell_alignment = Alignment(vertical='top', wrap_text=True)
        self.thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        # Alternating row colors
        self.alt_fill = PatternFill(start_color='E9EFF7', end_color='E9EFF7', fill_type='solid')
    
    def _get_publication_value(self, pub: Publication, field: str, index: int) -> str:
        """Get the value of a field from a publication."""
        if field == 'serial':
            return str(index)
        elif field == 'authors':
            return pub.get_coauthors_string()
        elif field == 'researcher_role':
            return pub.researcher_role.value
        elif field == 'publication_type':
            return pub.publication_type.value
        elif field == 'is_scopus_indexed':
            if pub.is_scopus_indexed is None:
                return 'Unknown'
            return 'Yes' if pub.is_scopus_indexed else 'No'
        elif field == 'keywords':
            return ', '.join(pub.keywords) if pub.keywords else ''
        elif field == 'pages':
            return pub.get_pages_string()
        elif field == 'abstract':
            # Truncate abstract for Excel
            abstract = pub.abstract or ''
            if len(abstract) > 500:
                return abstract[:500] + '...'
            return abstract
        else:
            value = getattr(pub, field, None)
            if value is None:
                return ''
            return str(value)
    
    def _create_profile_sheet(self, wb: Workbook, profile: ResearcherProfile):
        """Create a sheet with researcher profile summary."""
        ws = wb.create_sheet("Researcher Profile", 0)
        
        # Profile data
        profile_data = [
            ('Name', profile.name),
            ('Affiliation', profile.affiliation or 'N/A'),
            ('Google Scholar ID', profile.scholar_id or 'N/A'),
            ('Google Scholar URL', profile.google_scholar_url or 'N/A'),
            ('ORCID', profile.orcid or 'N/A'),
            ('Scopus Author ID', profile.scopus_author_id or 'N/A'),
            ('', ''),
            ('METRICS', ''),
            ('H-Index (Scholar)', profile.h_index or 'N/A'),
            ('H-Index (Scopus)', profile.h_index_scopus or 'N/A'),
            ('i10-Index', profile.i10_index or 'N/A'),
            ('Total Citations', profile.total_citations or 'N/A'),
            ('Total Publications', profile.total_publications),
            ('Scopus-Indexed Publications', profile.scopus_indexed_count),
            ('', ''),
            ('RESEARCH INTERESTS', ''),
            ('Interests', ', '.join(profile.interests) if profile.interests else 'N/A'),
            ('', ''),
            ('PUBLICATION STATISTICS', ''),
            ('First Author Publications', len(profile.get_publications_as_first_author())),
            ('Corresponding Author Publications', len(profile.get_publications_as_corresponding_author())),
            ('', ''),
            ('REPORT GENERATED', ''),
            ('Generated At', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
        ]
        
        for row_idx, (label, value) in enumerate(profile_data, 1):
            cell_label = ws.cell(row=row_idx, column=1, value=label)
            cell_value = ws.cell(row=row_idx, column=2, value=value)
            
            # Style section headers
            if label in ['METRICS', 'RESEARCH INTERESTS', 'PUBLICATION STATISTICS', 'REPORT GENERATED']:
                cell_label.font = Font(bold=True, size=12)
                cell_label.fill = PatternFill(start_color='D6DCE4', end_color='D6DCE4', fill_type='solid')
                cell_value.fill = PatternFill(start_color='D6DCE4', end_color='D6DCE4', fill_type='solid')
            else:
                cell_label.font = Font(bold=True)
        
        # Adjust column widths
        ws.column_dimensions['A'].width = 30
        ws.column_dimensions['B'].width = 60
    
    def _create_publications_sheet(self, wb: Workbook, profile: ResearcherProfile):
        """Create a sheet with all publications."""
        ws = wb.create_sheet("Publications", 1)
        
        # Create header row
        for col_idx, (header, field, width) in enumerate(self.PUBLICATION_COLUMNS, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.alignment = self.header_alignment
            cell.border = self.thin_border
            ws.column_dimensions[get_column_letter(col_idx)].width = width
        
        # Freeze header row
        ws.freeze_panes = 'A2'
        
        # Add publication data
        for row_idx, pub in enumerate(profile.publications, 2):
            for col_idx, (header, field, width) in enumerate(self.PUBLICATION_COLUMNS, 1):
                value = self._get_publication_value(pub, field, row_idx - 1)
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.alignment = self.cell_alignment
                cell.border = self.thin_border
                
                # Alternating row colors
                if row_idx % 2 == 0:
                    cell.fill = self.alt_fill
        
        # Set row heights
        ws.row_dimensions[1].height = 30
        for row_idx in range(2, len(profile.publications) + 2):
            ws.row_dimensions[row_idx].height = 45
    
    def _create_summary_sheet(self, wb: Workbook, profile: ResearcherProfile):
        """Create a summary statistics sheet."""
        ws = wb.create_sheet("Summary Statistics", 2)
        
        # Publication by year
        year_counts = {}
        for pub in profile.publications:
            year = pub.year or 'Unknown'
            year_counts[year] = year_counts.get(year, 0) + 1
        
        # Publication by type
        type_counts = {}
        for pub in profile.publications:
            pub_type = pub.publication_type.value
            type_counts[pub_type] = type_counts.get(pub_type, 0) + 1
        
        # Author role distribution
        role_counts = {}
        for pub in profile.publications:
            role = pub.researcher_role.value
            role_counts[role] = role_counts.get(role, 0) + 1
        
        # Scopus indexing
        scopus_indexed = sum(1 for p in profile.publications if p.is_scopus_indexed)
        scopus_not_indexed = sum(1 for p in profile.publications if p.is_scopus_indexed is False)
        scopus_unknown = sum(1 for p in profile.publications if p.is_scopus_indexed is None)
        
        # Write statistics
        row = 1
        
        # Publication by Year
        ws.cell(row=row, column=1, value="Publications by Year").font = Font(bold=True, size=12)
        row += 1

        # Sort years: numeric years first (descending), then 'Unknown'
        sorted_years = sorted(
            year_counts.keys(), 
            key=lambda x: (x == 'Unknown', -x if isinstance(x, int) else 0),
            reverse=False
        )

        for year in sorted_years:
            ws.cell(row=row, column=1, value=str(year))
            ws.cell(row=row, column=2, value=year_counts[year])
            row += 1
        
        row += 1
        
        # Publication by Type
        ws.cell(row=row, column=1, value="Publications by Type").font = Font(bold=True, size=12)
        row += 1
        for pub_type, count in sorted(type_counts.items(), key=lambda x: x[1], reverse=True):
            ws.cell(row=row, column=1, value=pub_type)
            ws.cell(row=row, column=2, value=count)
            row += 1
        
        row += 1
        
        # Author Role Distribution
        ws.cell(row=row, column=1, value="Author Role Distribution").font = Font(bold=True, size=12)
        row += 1
        for role, count in sorted(role_counts.items(), key=lambda x: x[1], reverse=True):
            ws.cell(row=row, column=1, value=role)
            ws.cell(row=row, column=2, value=count)
            row += 1
        
        row += 1
        
        # Scopus Indexing
        ws.cell(row=row, column=1, value="Scopus Indexing Status").font = Font(bold=True, size=12)
        row += 1
        ws.cell(row=row, column=1, value="Indexed")
        ws.cell(row=row, column=2, value=scopus_indexed)
        row += 1
        ws.cell(row=row, column=1, value="Not Indexed")
        ws.cell(row=row, column=2, value=scopus_not_indexed)
        row += 1
        ws.cell(row=row, column=1, value="Unknown")
        ws.cell(row=row, column=2, value=scopus_unknown)
        
        # Adjust column widths
        ws.column_dimensions['A'].width = 30
        ws.column_dimensions['B'].width = 15
    
    def export(
        self, 
        profile: ResearcherProfile, 
        output_path: Optional[str] = None
    ) -> str:
        """
        Export researcher profile to Excel.
        
        Args:
            profile: The researcher profile to export
            output_path: Optional output file path
            
        Returns:
            Path to the created Excel file
        """
        if not output_path:
            # Generate filename from researcher name
            safe_name = "".join(c for c in profile.name if c.isalnum() or c in (' ', '-', '_')).strip()
            safe_name = safe_name.replace(' ', '_')
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = f"{safe_name}_bibliometric_profile_{timestamp}.xlsx"
        
        # Create workbook
        wb = Workbook()
        
        # Remove default sheet
        if 'Sheet' in wb.sheetnames:
            del wb['Sheet']
        
        # Create sheets
        self._create_profile_sheet(wb, profile)
        self._create_publications_sheet(wb, profile)
        self._create_summary_sheet(wb, profile)
        
        # Save workbook
        wb.save(output_path)
        
        return output_path


def export_to_dataframe(profile: ResearcherProfile) -> pd.DataFrame:
    """
    Export publications to a pandas DataFrame.
    
    Args:
        profile: The researcher profile
        
    Returns:
        DataFrame with publication data
    """
    data = []
    
    for i, pub in enumerate(profile.publications, 1):
        row = {
            'S.No.': i,
            'Title': pub.title,
            'Authors': pub.get_coauthors_string(),
            'Year': pub.year,
            'Publication Date': pub.publication_date,
            'Author Role': pub.researcher_role.value,
            'Author Position': pub.researcher_position,
            'Publication Type': pub.publication_type.value,
            'Journal Name': pub.journal_name,
            'Conference Name': pub.conference_name,
            'Publisher': pub.publisher,
            'Volume': pub.volume,
            'Issue': pub.issue,
            'Pages': pub.get_pages_string(),
            'DOI': pub.doi,
            'ISSN': pub.issn,
            'eISSN': pub.eissn,
            'Scopus Indexed': 'Yes' if pub.is_scopus_indexed else ('No' if pub.is_scopus_indexed is False else 'Unknown'),
            'Scopus ID': pub.scopus_id,
            'Citations (Scholar)': pub.citation_count,
            'Citations (Scopus)': pub.citation_count_scopus,
            'Keywords': ', '.join(pub.keywords) if pub.keywords else '',
            'Abstract': pub.abstract[:500] + '...' if pub.abstract and len(pub.abstract) > 500 else pub.abstract,
            'URL': pub.url,
            'Google Scholar URL': pub.google_scholar_url,
        }
        data.append(row)
    
    return pd.DataFrame(data)


def quick_export_csv(profile: ResearcherProfile, output_path: str) -> str:
    """
    Quick export to CSV format.
    
    Args:
        profile: The researcher profile
        output_path: Output CSV file path
        
    Returns:
        Path to the created CSV file
    """
    df = export_to_dataframe(profile)
    df.to_csv(output_path, index=False, encoding='utf-8-sig')
    return output_path
