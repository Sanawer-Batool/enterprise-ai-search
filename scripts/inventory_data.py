#!/usr/bin/env python3

"""
Inventory only the selected datasets used by Enterprise AI Search.

Reports:
- File count
- Total size
- File formats
- Two sample file paths

Large repositories are restricted to the relevant subdirectories.
"""

import argparse
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_DATA_DIR = PROJECT_ROOT / "data" / "raw" / "enterprise-ai-datasets"

SAMPLE_LIMIT = 2


def format_size(size_bytes):
    """Convert bytes into a human-readable size."""
    size = float(size_bytes)

    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size < 1024 or unit == "TB":
            return f"{size:.2f} {unit}"
        size /= 1024


def get_inventory(folder, extensions=None):
    """
    Inventory files recursively inside a selected folder.

    extensions:
        Optional set of allowed extensions, e.g. {'.pdf'}.
    """

    stats = {
        "file_count": 0,
        "total_size": 0,
        "formats": Counter(),
        "samples": [],
    }

    if not folder.exists():
        print(f"WARNING: Directory does not exist: {folder}")
        return stats

    if not folder.is_dir():
        print(f"WARNING: Expected a directory: {folder}")
        return stats

    for file_path in sorted(folder.rglob("*")):
        if not file_path.is_file():
            continue

        if extensions and file_path.suffix.lower() not in extensions:
            continue

        try:
            file_size = file_path.stat().st_size

            stats["file_count"] += 1
            stats["total_size"] += file_size

            extension = file_path.suffix.lower() or "[no extension]"
            stats["formats"][extension] += 1

            if len(stats["samples"]) < SAMPLE_LIMIT:
                stats["samples"].append(file_path.relative_to(folder).as_posix())

        except OSError as error:
            print(f"WARNING: Could not read {file_path}: {error}")

    return stats


def print_section(name, folder, stats):
    """Print a compact inventory section."""

    print("\n" + "-" * 65)
    print(f"DATASET: {name}")
    print(f"PATH:    {folder}")
    print(f"FILES:   {stats['file_count']:,}")
    print(f"SIZE:    {format_size(stats['total_size'])}")

    print("FORMATS:")

    if stats["formats"]:
        for extension, count in sorted(stats["formats"].items()):
            print(f"  {extension:<15} {count:>8,}")
    else:
        print("  No matching files found")

    print("SAMPLES:")

    if stats["samples"]:
        for sample in stats["samples"]:
            print(f"  - {sample}")
    else:
        print("  No sample files")


def main():
    parser = argparse.ArgumentParser(
        description="Inventory selected Enterprise AI Search datasets."
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Path to enterprise-ai-datasets.",
    )

    args = parser.parse_args()
    root = args.root.expanduser().resolve()

    if not root.is_dir():
        raise SystemExit(f"Dataset directory not found: {root}")

    print("\n" + "=" * 65)
    print("ENTERPRISE AI SEARCH — SELECTED CORPUS INVENTORY")
    print("=" * 65)

    total_files = 0
    total_size = 0

    def report(name, relative_path, extensions=None):
        nonlocal total_files, total_size

        folder = root / relative_path
        stats = get_inventory(folder, extensions)

        print_section(name, folder, stats)

        total_files += stats["file_count"]
        total_size += stats["total_size"]

    # 1. GitLab Handbook
    report(
        "GitLab Handbook",
        Path("gitlab-handbook/handbook/content/handbook"),
    )

    # 2. Kubernetes documentation
    report(
        "Kubernetes Documentation",
        Path("engineering/kubernetes/content/en/docs"),
    )

    # 3. Python documentation
    report(
        "Python Documentation",
        Path("engineering/python/Doc"),
    )

    # 4. Compliance PDFs
    report(
        "Compliance PDFs",
        Path("compliance"),
        extensions={".pdf"},
    )

    # 5. Finance SEC filings: each company folder separately
    finance_path = root / "finance/sec_filings/sec-edgar-filings"

    if finance_path.is_dir():
        company_folders = sorted(path for path in finance_path.iterdir() if path.is_dir())

        if company_folders:
            for company_folder in company_folders:
                stats = get_inventory(company_folder)

                print_section(
                    f"Finance - {company_folder.name}",
                    company_folder,
                    stats,
                )

                total_files += stats["file_count"]
                total_size += stats["total_size"]
        else:
            print(f"\nWARNING: No company folders found in {finance_path}")

    else:
        print(f"\nWARNING: Finance directory not found: {finance_path}")

    # 6. Evaluation JSONL files
    report(
        "Evaluation JSONL",
        Path("evaluation"),
        extensions={".jsonl"},
    )

    # 7. Product JSONL files
    report(
        "Product JSONL",
        Path("products"),
        extensions={".jsonl"},
    )

    print("\n" + "=" * 65)
    print("CORPUS SUMMARY")
    print("=" * 65)
    print(f"Total selected files: {total_files:,}")
    print(f"Total selected size:  {format_size(total_size)}")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
