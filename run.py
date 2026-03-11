"""
Simple interactive script to run the Bibliometric Profile Builder.
Run this script and follow the prompts.
"""

import sys
from profile_builder import BibliometricProfileBuilder


def main():
    """Interactive mode for building bibliometric profiles."""
    print("=" * 60)
    print("  AUTOMATED BIBLIOMETRIC PROFILE BUILDER")
    print("  Interactive Mode")
    print("=" * 60)
    print()
    
    # Get Google Scholar URL
    print("Enter the Google Scholar profile URL or Author ID:")
    print("Example: https://scholar.google.com/citations?user=xxxxxx")
    print()
    
    scholar_url = input("URL/ID: ").strip()
    
    if not scholar_url:
        print("Error: No URL provided.")
        return 1
    
    # Ask about publication limit
    print()
    print("How many publications to fetch? (press Enter for all)")
    limit_input = input("Limit: ").strip()
    
    limit = None
    if limit_input:
        try:
            limit = int(limit_input)
        except ValueError:
            print("Invalid number, fetching all publications.")
    
    # Ask about output file
    print()
    print("Output file name? (press Enter for auto-generated name)")
    output = input("Filename: ").strip() or None
    
    # Add .xlsx extension if needed
    if output and not output.endswith('.xlsx'):
        output += '.xlsx'
    
    # Ask about Scopus API key
    print()
    print("Do you have a Scopus API key? (press Enter to skip)")
    print("Get one at: https://dev.elsevier.com/")
    scopus_key = input("Scopus API Key: ").strip() or None
    
    print()
    print("Starting profile build...")
    print("-" * 60)
    
    try:
        # Initialize builder
        builder = BibliometricProfileBuilder(
            scopus_api_key=scopus_key
        )
        
        # Build and export
        output_file = builder.build_and_export(
            scholar_url=scholar_url,
            output_path=output,
            publication_limit=limit,
            verbose=True
        )
        
        if output_file:
            print()
            print("=" * 60)
            print("SUCCESS!")
            print(f"Profile exported to: {output_file}")
            print("=" * 60)
            return 0
        else:
            print()
            print("Failed to build profile.")
            return 1
            
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        return 130
    except Exception as e:
        print(f"\nError: {e}")
        return 1


if __name__ == '__main__':
    sys.exit(main())
