#!/usr/bin/env python3
"""
PsyArXiv Preprint Fetcher

This script queries the PsyArXiv API (psyarxiv.org, which replaced the OSF-hosted
PsyArXiv) for all your preprints and formats them into a BibTeX file.

A preprint counts as published, and is left out, once the DOI of the journal
article has been added to it on PsyArXiv (My preprints > Manage). Preprints that
are not on PsyArXiv go into data/bib/preprints.bib by hand.
"""

import requests
import json
import re
from datetime import datetime
from pathlib import Path


def clean_for_bibtex(text):
    """Clean text for BibTeX format."""
    if not text:
        return ""
    
    # Remove or replace problematic characters
    text = text.replace('\n', ' ').replace('\r', ' ')
    text = re.sub(r'\s+', ' ', text)  # Multiple spaces to single space
    text = text.strip()
    
    # Escape special characters for BibTeX
    replacements = {
        '&': r'\&',
        '%': r'\%',
        '$': r'\$',
        '#': r'\#',
        '^': r'\^{}',
        '_': r'\_',
        '~': r'\textasciitilde{}',
        '\\': r'\textbackslash{}'
    }
    
    for char, replacement in replacements.items():
        text = text.replace(char, replacement)
    
    return text


def create_bibtex_key(title, authors, year):
    """Create a BibTeX key from title, authors, and year."""
    # Get first author's last name
    if authors:
        first_author = authors[0].get('family_name', 'unknown')
    else:
        first_author = "unknown"
    
    # Get first significant word from title
    title_words = re.findall(r'\b[A-Za-z]{3,}\b', title)
    title_word = title_words[0] if title_words else "untitled"
    
    # Create key: firstAuthorTitleWordYear
    key = f"{first_author.lower()}{title_word.title()}{year}"
    
    # Remove non-alphanumeric characters
    key = re.sub(r'[^a-zA-Z0-9]', '', key)
    
    return key


API_URL = "https://www.psyarxiv.org/api/v1/preprints"


ARTICLES_BIB = Path("data/bib/articles.bib")


def status_label(tags):
    """Label shown in the CV for an unpublished preprint, from its tags."""
    tags = [t.lower() for t in tags or []]
    for label in ("accepted", "submitted"):
        if label in tags:
            return label
    return "unknown"


def get_preprint(preprint_id):
    """Fetch the preprint's own record (search results can be out of date)."""
    response = requests.get(f"{API_URL}/{preprint_id}", timeout=30)
    response.raise_for_status()
    return response.json()


def normalize(text):
    """Reduce text to lowercase letters and digits, for comparing titles."""
    return re.sub(r'[\W_]+', '', text.lower())


def get_my_psyarxiv_preprints(author_name="Matthias Mittner", author_id="osf:dwha7"):
    """Fetch all preprints for an author from the PsyArXiv API.

    PsyArXiv moved off OSF (new preprints are not in the OSF API), so we search
    psyarxiv.org by author name and keep only entries with our author id.
    """
    print(f"Fetching PsyArXiv preprints for {author_name} ({author_id})...")

    results = []
    url = API_URL
    params = {"q": f'author:"{author_name}"', "per_page": 100}
    while url:
        response = requests.get(url, params=params, timeout=30)
        if response.status_code != 200:
            print(f"Error fetching preprints: {response.status_code}")
            print(f"Response: {response.text}")
            return []
        data = response.json()
        results.extend(data["results"])
        next_link = data.get("links", {}).get("next")
        url = f"https://www.psyarxiv.org{next_link}" if next_link else None
        params = None  # the next link already carries the query

    results = [p for p in results
               if any(a.get("id") == author_id for a in p.get("authors", []))]
    print(f"Found {len(results)} preprints")

    articles = normalize(ARTICLES_BIB.read_text(encoding='utf-8')) if ARTICLES_BIB.exists() else ""

    preprints = []
    published_count = 0
    for p in results:
        if p.get("state") == "withdrawn":
            print(f"  Skipping withdrawn preprint: {p['title'][:60]}...")
            continue
        if not p.get("publicationDoi"):
            p = get_preprint(p["id"])
        if p.get("publicationDoi"):  # linked to a journal article
            published_count += 1
            print(f"  Skipping {p['title'][:60]}... (published: {p['publicationDoi']})")
            continue
        if normalize(p["title"]) in articles:
            print(f"  WARNING: {p['id']} is in {ARTICLES_BIB} but has no journal DOI on PsyArXiv: "
                  f"{p['title'][:60]}...")
        details = {
            'id': p['id'],
            'title': p.get('title', ''),
            'abstract': p.get('abstract', ''),
            'date_published': p.get('versionPostedAt'),
            'date_created': p.get('firstPostedAt'),
            'doi': p.get('doi'),
            'authors': [{'family_name': a.get('familyName', ''),
                         'given_name': a.get('givenName', ''),
                         'middle_names': ''} for a in p.get('authors', [])],
            'status': status_label(p.get("tags")),
            'html_url': f"https://www.psyarxiv.org/preprint/{p['id']}/v{p['version']}",
        }
        preprints.append(details)

    preprints.sort(key=lambda d: d['date_published'] or '', reverse=True)  # newest first
    print(f"Included {len(preprints)} unpublished preprints, skipped {published_count} published ones")
    return preprints


def format_authors_bibtex(authors):
    """Format authors for BibTeX."""
    author_strings = []
    
    for author in authors:
        family = author.get('family_name', '')
        given = author.get('given_name', '')
        middle = author.get('middle_names', '')
        
        if family:
            if middle:
                full_name = f"{family}, {given} {middle}"
            else:
                full_name = f"{family}, {given}"
            author_strings.append(full_name.strip())
    
    return ' and '.join(author_strings)


def convert_to_bibtex(preprints):
    """Convert preprints to BibTeX format."""
    bibtex_entries = []
    
    for preprint in preprints:
        # Extract basic information
        title = clean_for_bibtex(preprint['title'])
        abstract = clean_for_bibtex(preprint['abstract'])
        
        # Extract date
        date_published = preprint.get('date_published')
        date_created = preprint.get('date_created')
        date_str = date_published or date_created
        
        if date_str:
            try:
                date_obj = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                year = date_obj.year
                formatted_date = date_obj.strftime('%Y-%m-%d')
            except:
                year = datetime.now().year
                formatted_date = str(year)
        else:
            year = datetime.now().year
            formatted_date = str(year)
        
        # Format authors
        authors = format_authors_bibtex(preprint['authors'])
        
        # Create BibTeX key
        bibtex_key = create_bibtex_key(title, preprint['authors'], year)
        
        # Determine the provider (PsyArXiv, etc.)
        url = preprint['html_url']
        if 'psyarxiv' in url.lower():
            eprinttype = "PsyArXiv"
        elif 'arxiv' in url.lower():
            eprinttype = "arXiv"
        else:
            eprinttype = "Preprint"
        
        # Create BibTeX entry
        bibtex_entry = f"""@online{{{bibtex_key},
  title = {{{title}}},
  author = {{{authors}}},
  date = {{{formatted_date}}},
  eprinttype = {{{eprinttype}}},
  eprintclass = {{Preprint}},
  url = {{{url}}},"""
        
        # Add DOI if available
        if preprint.get('doi'):
            bibtex_entry += f"\n  doi = {{{preprint['doi']}}},"
        
        # Add abstract if available (truncated)
        if abstract:
            if len(abstract) > 1000:
                abstract = abstract[:1000] + "..."
            bibtex_entry += f"\n  abstract = {{{abstract}}},"
        
        # Add publication status
        bibtex_entry += f"\n  pubstate = {{prepublished}},"
        
        # Add status field
        status = preprint.get('status', 'unknown')
        bibtex_entry += f"\n  status = {{{status}}},"
        
        bibtex_entry += f"\n  langid = {{english}}\n}}\n"
        
        bibtex_entries.append(bibtex_entry)
    
    return bibtex_entries


def main():
    """Main function to fetch preprints and save to BibTeX file."""
    print("PsyArXiv Preprint Fetcher")
    print("=" * 40)
    
    # Fetch preprints from the PsyArXiv API
    preprints = get_my_psyarxiv_preprints()
    
    if not preprints:
        print("No preprints found!")
        return
    
    # Convert to BibTeX
    print("Converting to BibTeX format...")
    bibtex_entries = convert_to_bibtex(preprints)
    
    # Create output directory if it doesn't exist
    output_dir = Path("data/bib")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Write to file
    output_file = output_dir / "psyarxiv.bib"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("% PsyArXiv and other preprints - automatically generated\n")
        f.write(f"% Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        for entry in bibtex_entries:
            f.write(entry)
            f.write("\n")
    
    print(f"Successfully wrote {len(bibtex_entries)} entries to {output_file}")
    
    # Show sample titles
    print("\nFound preprints:")
    for i, preprint in enumerate(preprints, 1):
        status = f" ({preprint['status']})" if preprint['status'] != 'unknown' else ""
        print(f"{i}. {preprint['title'][:80]}...{status}")


if __name__ == "__main__":
    main()
