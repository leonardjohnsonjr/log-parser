# Log Parser

A Python command-line utility for searching log files by plain-text terms or regular expressions. The script supports searching a single log file or an entire folder of logs, showing matching lines with configurable context before and after each match.

Results are always printed to the terminal and can optionally be exported to a file.

---

## Project Overview

This project was created to make log analysis faster and easier when troubleshooting application, infrastructure, or system issues.

The script allows you to:

* Search a single log file
* Search a folder of log files
* Search recursively through subfolders
* Use plain-text search
* Use regex search
* Show matching lines with surrounding context
* Customize how many lines appear before and after each match
* Export results to a text file
* Skip binary files automatically
* Avoid duplicate output when matches are close together

This is useful for investigating errors, warnings, failed jobs, connection issues, authentication problems, and other operational events.

---

## Features

* Single-file log search
* Folder-based log search
* Recursive search by default
* Regex support
* Case-insensitive search by default
* Optional case-sensitive search
* Configurable context before and after matches
* Default context of 10 lines before and 10 lines after
* Terminal output
* Optional export to file
* Binary file detection and skipping
* Custom file extension filtering
* Graceful handling of invalid regex patterns
* Graceful handling of unreadable files

---

## Requirements

Python 3.9 or newer is recommended.

No external Python packages are required. The script only uses Python standard library modules.

---

## File Structure

```text
log-parser/
├── log_parser.py
└── README.md
```

---

## Basic Usage

Search a single file:

```bash
python log_parser.py --file app.log --search "ERROR"
```

Search a single file with a custom number of lines before and after each match:

```bash
python log_parser.py --file app.log --search "database connection failed" --before 5 --after 20
```

Search with the same amount of context before and after:

```bash
python log_parser.py --file app.log --search "timeout" --context 15
```

If no context is provided, the script defaults to:

```text
10 lines before
10 lines after
```

---

## Folder Search

Search all supported log/text files in a folder recursively:

```bash
python log_parser.py --folder ./logs --search "ERROR"
```

Search only the top-level folder without subfolders:

```bash
python log_parser.py --folder ./logs --search "ERROR" --non-recursive
```

---

## Regex Search

Plain-text search is used by default.

To enable regex search, add the `--regex` flag:

```bash
python log_parser.py --folder ./logs --search "ERROR|WARN|CRITICAL" --regex
```

Example regex search for common connection issues:

```bash
python log_parser.py --folder ./logs --search "timeout|connection refused|reset by peer" --regex
```

---

## Case Sensitivity

Search is case-insensitive by default.

This means the following search:

```bash
python log_parser.py --file app.log --search "error"
```

Will match:

```text
error
ERROR
Error
```

To force case-sensitive search:

```bash
python log_parser.py --file app.log --search "ERROR" --case-sensitive
```

---

## Exporting Results

Results are always shown in the terminal.

To also export results to a file:

```bash
python log_parser.py --folder ./logs --search "ERROR" --output results.txt
```

Export using regex and custom context:

```bash
python log_parser.py --folder ./logs --search "ERROR|WARN|CRITICAL" --regex --context 20 --output reports/log_findings.txt
```

If the export folder does not exist, the script creates it automatically.

---

## Supported File Types

By default, folder searches include common log and text-based file extensions:

```text
.log
.txt
.out
.err
.trace
.json
.jsonl
.csv
.xml
.yaml
.yml
```

To search specific extensions:

```bash
python log_parser.py --folder ./logs --search "failed login" --extensions .log .txt .out
```

To search all non-binary files:

```bash
python log_parser.py --folder ./logs --search "ERROR" --all-files
```

---

## Example Output

```text
Search term/pattern: ERROR
Files with matches: 1
Total matches: 1

================================================================================
File: ./logs/app.log
Result block: 1
Matched line(s): 245
================================================================================
       235 | Previous context line
       236 | Previous context line
       237 | Previous context line
>>     245 | ERROR database connection failed
       246 | Following context line
       247 | Following context line
```

The matching line is marked with:

```text
>>
```

---

## Design Notes

### Search Strategy

The script compiles the search term into a Python regular expression object.

For plain-text searches, the search term is escaped before being compiled. This prevents special regex characters from being treated as regex syntax unless `--regex` is explicitly provided.

Example:

```bash
python log_parser.py --file app.log --search "error.code[500]"
```

Without `--regex`, this is treated as plain text.

With `--regex`, it is treated as a regex pattern.

---

### Context Handling

When a match is found, the script calculates a range around that match:

```text
start line = matched line - before
end line   = matched line + after
```

The script prevents line numbers from going below line 1 or beyond the end of the file.

---

### Duplicate Context Prevention

If multiple matches are close together, their context ranges may overlap.

For example:

```text
Match 1: line 100 with 10 lines before and after
Match 2: line 105 with 10 lines before and after
```

Instead of printing the same lines twice, the script merges overlapping or adjacent result blocks.

---

### Binary File Skipping

The script checks files for null bytes before reading them as text.

This helps avoid accidentally reading binary files such as:

* `.zip`
* `.exe`
* `.db`
* images
* compiled files

---

### Encoding Handling

Files are read as UTF-8 by default.

Unreadable characters are replaced instead of crashing the script.

You can specify a different encoding:

```bash
python log_parser.py --file app.log --search "ERROR" --encoding latin-1
```

---

## Known Issues Found and Fixed

### 1. Invalid Regex Patterns

Problem:

An invalid regex pattern could cause the script to crash.

Example:

```bash
python log_parser.py --file app.log --search "[" --regex
```

Fix:

The script catches `re.error` and returns a clean error message.

---

### 2. Binary Files in Folder Searches

Problem:

Folder searches may contain binary files that are not useful for log parsing.

Fix:

The script checks each file for binary content and skips files that appear to be binary.

---

### 3. Duplicate Output From Nearby Matches

Problem:

If two matches are close together, their before/after context could overlap and produce duplicate output.

Fix:

The script merges overlapping and adjacent match ranges before printing the results.

---

### 4. Mixed or Invalid Characters in Logs

Problem:

Some logs may contain characters that do not decode cleanly as UTF-8.

Fix:

The script uses `errors="replace"` when reading files so the search can continue.

---

### 5. Missing Export Folder

Problem:

Exporting to a nested folder could fail if the folder did not already exist.

Fix:

The script creates parent folders automatically before writing the output file.

---

## Exit Codes

The script returns the following exit codes:

```text
0 = matches found
1 = no matches found or no searchable files found
2 = error, such as invalid input or invalid regex
```

---

## Original AI Prompt

The original request that led to this project is preserved below.

```text
I need help creating a python script that will be able to parse a log file. The format for each is unique. I will want to pass in a search term and the script should be able to show the line containing that search parameter. It shuold also give the ability to set to show specific number of lines before and after the found term. If nothing is passed in for that parameter, it should default to 10 lines before and after. Ask me any questions that I have not provided guidance beforehand. Explain the plan and let me either approve or ask for modifications. Once the plan is completed, find 3 known issues with the design and fix them.

Support regex
It should either support a single file or a folder of log files
Support exporting, but also show in terminal
```

---

## Future Enhancements

Possible future improvements:

* Add JSON export support
* Add CSV export support
* Add timestamp filtering
* Add compressed log support for `.gz` files
* Add match highlighting in terminal output
* Add include/exclude filename patterns
* Add max file size controls
* Add summary-only mode
* Add unit tests with `pytest`
* Add packaging support for command-line installation

---

## License

No license has been selected yet.

Consider adding a license such as MIT if this project will be shared publicly.
