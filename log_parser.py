#!/usr/bin/env python3
"""
log_parser.py

Search a single log file or a folder of log files for a plain-text term or regex pattern.
Shows matching lines with configurable before/after context and optionally exports results.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Pattern, Sequence, Tuple

DEFAULT_CONTEXT = 10

# File extensions searched by default when scanning folders. Users can override
# this list with --extensions or bypass it with --all-files.
DEFAULT_EXTENSIONS = {
    ".log",
    ".txt",
    ".out",
    ".err",
    ".trace",
    ".json",
    ".jsonl",
    ".csv",
    ".xml",
    ".yaml",
    ".yml",
}


@dataclass(frozen=True)
class MatchRange:
    start_line: int
    end_line: int
    match_lines: Tuple[int, ...]


@dataclass(frozen=True)
class FileSearchResult:
    file_path: Path
    ranges: Tuple[MatchRange, ...]
    lines: Tuple[str, ...]


def parse_arguments(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Search log files and show matching lines with context."
    )

    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--file", type=Path, help="Path to a single log file.")
    source_group.add_argument("--folder", type=Path, help="Path to a folder of log files.")

    parser.add_argument(
        "--search",
        required=True,
        help="Plain-text search term or regex pattern when --regex is used.",
    )
    parser.add_argument(
        "--regex",
        action="store_true",
        help="Treat --search as a regular expression pattern.",
    )
    parser.add_argument(
        "--case-sensitive",
        action="store_true",
        help="Use case-sensitive search. Default is case-insensitive.",
    )
    parser.add_argument(
        "--before",
        type=int,
        default=None,
        help=f"Number of lines to show before each match. Default: {DEFAULT_CONTEXT}.",
    )
    parser.add_argument(
        "--after",
        type=int,
        default=None,
        help=f"Number of lines to show after each match. Default: {DEFAULT_CONTEXT}.",
    )
    parser.add_argument(
        "--context",
        type=int,
        default=None,
        help="Number of lines to show before and after each match. Overrides --before and --after.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to export the results. Results are always printed to the terminal.",
    )
    parser.add_argument(
        "--non-recursive",
        action="store_true",
        help="When using --folder, search only the top-level folder.",
    )
    parser.add_argument(
        "--all-files",
        action="store_true",
        help="Search all non-binary files, not just common log/text extensions.",
    )
    parser.add_argument(
        "--extensions",
        nargs="+",
        default=None,
        help="Optional list of extensions to search, such as .log .txt .json. Overrides defaults unless --all-files is used.",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="File encoding to use when reading logs. Default: utf-8.",
    )

    return parser.parse_args(argv)


def validate_arguments(args: argparse.Namespace) -> Tuple[int, int, set[str]]:
    if args.file is not None and not args.file.is_file():
        raise ValueError(f"File does not exist or is not a file: {args.file}")

    if args.folder is not None and not args.folder.is_dir():
        raise ValueError(f"Folder does not exist or is not a folder: {args.folder}")

    # --context is a convenience option for setting both sides at once. When it
    # is omitted, each side falls back independently to the default.
    if args.context is not None:
        before = args.context
        after = args.context
    else:
        before = DEFAULT_CONTEXT if args.before is None else args.before
        after = DEFAULT_CONTEXT if args.after is None else args.after

    if before < 0 or after < 0:
        raise ValueError("--before, --after, and --context must be zero or greater.")

    extensions = DEFAULT_EXTENSIONS

    if args.extensions:
        # Normalize extensions so users may pass either "log" or ".log".
        extensions = {
            ext if ext.startswith(".") else f".{ext}"
            for ext in args.extensions
        }
        extensions = {ext.lower() for ext in extensions}

    return before, after, extensions


def compile_search_pattern(search: str, regex: bool, case_sensitive: bool) -> Pattern[str]:
    flags = 0 if case_sensitive else re.IGNORECASE
    # Plain-text searches are escaped so characters like "." and "*" are
    # treated literally unless --regex is explicitly enabled.
    pattern = search if regex else re.escape(search)

    try:
        return re.compile(pattern, flags)
    except re.error as exc:
        raise ValueError(f"Invalid regex pattern: {exc}") from exc


def is_binary_file(file_path: Path, sample_size: int = 4096) -> bool:
    try:
        with file_path.open("rb") as file_obj:
            sample = file_obj.read(sample_size)
    except OSError:
        # Unreadable files are skipped by treating them as non-searchable.
        return True

    return b"\0" in sample


def should_search_file(file_path: Path, all_files: bool, extensions: set[str]) -> bool:
    # Keep folder scans focused on real, readable text-like files.
    if not file_path.is_file():
        return False

    if is_binary_file(file_path):
        return False

    if all_files:
        return True

    return file_path.suffix.lower() in extensions


def discover_files(
    file_path: Optional[Path],
    folder_path: Optional[Path],
    recursive: bool,
    all_files: bool,
    extensions: set[str],
) -> List[Path]:
    if file_path is not None:
        # A direct file search should not be blocked by extension filtering.
        return [file_path] if should_search_file(file_path, True, extensions) else []

    assert folder_path is not None

    # Folder searches can be recursive by default or limited to one directory.
    iterator: Iterable[Path] = (
        folder_path.rglob("*") if recursive else folder_path.glob("*")
    )

    files = [
        path
        for path in iterator
        if should_search_file(path, all_files, extensions)
    ]

    return sorted(files)


def read_lines(file_path: Path, encoding: str) -> List[str]:
    try:
        with file_path.open("r", encoding=encoding, errors="replace") as file_obj:
            return file_obj.readlines()
    except OSError as exc:
        raise ValueError(f"Could not read file {file_path}: {exc}") from exc


def merge_overlapping_ranges(ranges: List[MatchRange]) -> List[MatchRange]:
    if not ranges:
        return []

    # Merge overlapping or adjacent context windows so nearby matches are shown
    # once instead of duplicating the same lines in multiple result blocks.
    ranges.sort(key=lambda item: item.start_line)
    merged = [ranges[0]]

    for current in ranges[1:]:
        previous = merged[-1]

        if current.start_line <= previous.end_line + 1:
            combined_matches = tuple(
                sorted(set(previous.match_lines + current.match_lines))
            )

            merged[-1] = MatchRange(
                start_line=previous.start_line,
                end_line=max(previous.end_line, current.end_line),
                match_lines=combined_matches,
            )
        else:
            merged.append(current)

    return merged


def search_file(
    file_path: Path,
    pattern: Pattern[str],
    before: int,
    after: int,
    encoding: str,
) -> Optional[FileSearchResult]:
    lines = read_lines(file_path, encoding)

    if not lines:
        return None

    ranges: List[MatchRange] = []
    total_lines = len(lines)

    for index, line in enumerate(lines, start=1):
        if pattern.search(line):
            # Clamp context to the file boundaries so the first and last lines
            # are handled without special cases elsewhere.
            start_line = max(1, index - before)
            end_line = min(total_lines, index + after)

            ranges.append(
                MatchRange(
                    start_line=start_line,
                    end_line=end_line,
                    match_lines=(index,),
                )
            )

    merged_ranges = merge_overlapping_ranges(ranges)

    if not merged_ranges:
        return None

    return FileSearchResult(
        file_path=file_path,
        ranges=tuple(merged_ranges),
        lines=tuple(lines),
    )


def format_results(results: Sequence[FileSearchResult], search: str) -> str:
    if not results:
        return f"No matches found for: {search}\n"

    output: List[str] = []

    # Count original matched lines, not merged display blocks.
    total_matches = sum(
        len(match_range.match_lines)
        for result in results
        for match_range in result.ranges
    )

    output.append(f"Search term/pattern: {search}")
    output.append(f"Files with matches: {len(results)}")
    output.append(f"Total matches: {total_matches}")
    output.append("")

    for result in results:
        for range_number, match_range in enumerate(result.ranges, start=1):
            output.append("=" * 80)
            output.append(f"File: {result.file_path}")
            output.append(f"Result block: {range_number}")
            output.append(
                f"Matched line(s): {', '.join(str(line) for line in match_range.match_lines)}"
            )
            output.append("=" * 80)

            match_line_set = set(match_range.match_lines)

            for line_number in range(match_range.start_line, match_range.end_line + 1):
                # Mark matching lines while leaving surrounding context unmarked.
                marker = ">>" if line_number in match_line_set else "  "
                line_text = result.lines[line_number - 1].rstrip("\n")
                output.append(f"{marker} {line_number:>8} | {line_text}")

            output.append("")

    return "\n".join(output)


def write_output(output_path: Path, text: str) -> None:
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"Could not write output file {output_path}: {exc}") from exc


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        # Parse and validate CLI input before any file work begins.
        args = parse_arguments(argv)
        before, after, extensions = validate_arguments(args)

        pattern = compile_search_pattern(
            search=args.search,
            regex=args.regex,
            case_sensitive=args.case_sensitive,
        )

        files = discover_files(
            file_path=args.file,
            folder_path=args.folder,
            recursive=not args.non_recursive,
            all_files=args.all_files,
            extensions=extensions,
        )

        if not files:
            print("No searchable files found.")
            return 1

        results: List[FileSearchResult] = []
        skipped_files: List[str] = []

        for path in files:
            try:
                # Keep searching even if one file cannot be read with the
                # selected encoding or otherwise fails during processing.
                result = search_file(
                    file_path=path,
                    pattern=pattern,
                    before=before,
                    after=after,
                    encoding=args.encoding,
                )
            except ValueError as exc:
                skipped_files.append(str(exc))
                continue

            if result is not None:
                results.append(result)

        output = format_results(results, args.search)

        if skipped_files:
            output += "\nSkipped files:\n"
            output += "\n".join(f"- {item}" for item in skipped_files)
            output += "\n"

        print(output)

        if args.output is not None:
            write_output(args.output, output)
            print(f"Results exported to: {args.output}")

        return 0 if results else 1

    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
