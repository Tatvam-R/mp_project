"""
Automated Bibliometric Profile Builder - Main CLI Application

This tool fetches a researcher's publication data from Google Scholar
and enriches it with metadata from CrossRef, Scopus, and Semantic Scholar.
The output is a comprehensive Excel file with all publication details.

Usage:
    python main.py "https://scholar.google.com/citations?user=AUTHOR_ID"
    python main.py --help
"""

import sys
import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from profile_builder import BibliometricProfileBuilder
from config import config


console = Console()


def print_banner():
    """Print application banner."""
    banner = """
╔═══════════════════════════════════════════════════════════════╗
║     AUTOMATED BIBLIOMETRIC PROFILE BUILDER                    ║
║     ─────────────────────────────────────                     ║
║     Build comprehensive publication profiles from             ║
║     Google Scholar with Scopus/CrossRef enrichment           ║
╚═══════════════════════════════════════════════════════════════╝
    """
    console.print(banner, style="bold blue")


@click.command()
@click.argument('scholar_url', required=True)
@click.option(
    '--output', '-o',
    default=None,
    help='Output Excel file path (default: auto-generated)'
)
@click.option(
    '--limit', '-l',
    default=None,
    type=int,
    help='Maximum number of publications to fetch (default: all)'
)
@click.option(
    '--no-crossref',
    is_flag=True,
    default=False,
    help='Skip CrossRef enrichment'
)
@click.option(
    '--no-scopus',
    is_flag=True,
    default=False,
    help='Skip Scopus enrichment'
)
@click.option(
    '--no-semantic-scholar',
    is_flag=True,
    default=False,
    help='Skip Semantic Scholar enrichment'
)
@click.option(
    '--use-proxy',
    is_flag=True,
    default=False,
    help='Use proxy for Google Scholar (slower but avoids blocking)'
)
@click.option(
    '--scopus-key',
    default=None,
    envvar='SCOPUS_API_KEY',
    help='Scopus API key (or set SCOPUS_API_KEY env var)'
)
@click.option(
    '--quiet', '-q',
    is_flag=True,
    default=False,
    help='Minimal output'
)
def main(
    scholar_url: str,
    output: str,
    limit: int,
    no_crossref: bool,
    no_scopus: bool,
    no_semantic_scholar: bool,
    use_proxy: bool,
    scopus_key: str,
    quiet: bool
):
    """
    Build a bibliometric profile from a Google Scholar URL.
    
    SCHOLAR_URL: Google Scholar profile URL or author ID
    
    Examples:
    
        python main.py "https://scholar.google.com/citations?user=xxxxxx"
        
        python main.py "https://scholar.google.com/citations?user=xxxxxx" -o output.xlsx
        
        python main.py "https://scholar.google.com/citations?user=xxxxxx" --limit 50
    """
    if not quiet:
        print_banner()
    
    try:
        # Initialize builder
        builder = BibliometricProfileBuilder(
            use_proxy=use_proxy,
            scopus_api_key=scopus_key
        )
        
        # Build and export
        output_file = builder.build_and_export(
            scholar_url=scholar_url,
            output_path=output,
            publication_limit=limit,
            enrich_crossref=not no_crossref,
            enrich_scopus=not no_scopus,
            enrich_semantic_scholar=not no_semantic_scholar,
            verbose=not quiet
        )
        
        if output_file:
            console.print(
                Panel(
                    f"[green]✓ Profile exported successfully![/green]\n\n"
                    f"Output file: [bold]{output_file}[/bold]",
                    title="Success",
                    border_style="green"
                )
            )
            return 0
        else:
            console.print("[red]Failed to build profile.[/red]")
            return 1
            
    except KeyboardInterrupt:
        console.print("\n[yellow]Operation cancelled by user.[/yellow]")
        return 130
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        if not quiet:
            console.print_exception()
        return 1


if __name__ == '__main__':
    sys.exit(main())
