"""CLI: parse DBF900 records and export RK02–RK13 CSVs.

Example: python -m src.root_key_extraction --source dbf900.txt --copybooks copybooks --output output
"""
import argparse
import csv
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from .copybook_parser import load_copybooks, parse_record
from .wellbore_integration import iter_enriched_records

NAMES = {"02":"WBCOMPL","03":"WBDATE","04":"WBRMKS","05":"WBTUBE",
         "06":"WBCASE","07":"WBPERF","08":"WBLINE","09":"WBFORM",
         "10":"WBSQEZE","11":"WBFRESH","12":"WBOLDLOC","13":"WBNEWLOC"}

def parsed_records(source, layouts):
    with open(source, encoding="latin-1") as stream:
        for number, line in enumerate(stream, 1):
            key = line[:2]
            # A missing optional RK01 layout must not erase wellbore boundaries.
            if key == "01" and key not in layouts:
                yield number, key, {}
                continue
            if key not in layouts or (key != "01" and key not in NAMES):
                continue
            try:
                row = parse_record(line.rstrip("\r\n"), layouts[key])
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Line {number}, key {key}: {exc}") from exc
            yield number, key, row


def extract(source, copybooks, output):
    layouts = load_copybooks(copybooks)
    columns = defaultdict(dict)
    counts = Counter()
    destination = Path(output)
    destination.mkdir(parents=True, exist_ok=True)

    # Fields can first appear midway through a table, e.g. after its first
    # completion. Stage values on disk until the full header is known.
    with TemporaryDirectory(dir=destination) as folder:
        staging = Path(folder)
        with TemporaryFile(mode="w+", newline="", encoding="utf-8", dir=staging) as spool:
            writer = csv.writer(spool)
            for number, key, row in iter_enriched_records(parsed_records(source, layouts)):
                values = {"LineNumber": number, **row}
                fields = columns[key]
                for field in values:
                    fields.setdefault(field)
                writer.writerow([key, *(values.get(field) for field in fields)])
                counts[key] += 1
            spool.seek(0)

            with ExitStack() as files:
                tables = {}
                for key, fields in columns.items():
                    path = staging / f"{key}_{NAMES[key]}_out.csv"
                    stream = files.enter_context(path.open("w", newline="", encoding="utf-8"))
                    tables[key] = csv.writer(stream)
                    tables[key].writerow(fields)
                for key, *cells in csv.reader(spool):
                    cells.extend([""] * (len(columns[key]) - len(cells)))
                    tables[key].writerow(cells)

        for path in staging.glob("*.csv"):
            path.replace(destination / path.name)
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--copybooks", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    print(extract(args.source, args.copybooks, args.output))

if __name__ == "__main__":
    main()
