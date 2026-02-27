#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "Pillow>=10.0.0",
# ]
# ///

from __future__ import annotations

import argparse
import base64
import io
import struct
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from PIL import Image


EMPLOYEE_INSERT_PREFIXES = ('INSERT "Employees"', 'INSERT INTO "Employees"')
DEFAULT_SQL_IRI = (
    "https://raw.githubusercontent.com/microsoft/sql-server-samples/master/"
    "samples/databases/northwind-pubs/instnwnd.sql"
)


def split_sql_values(values_text: str) -> list[str]:
    values: list[str] = []
    current: list[str] = []
    in_string = False
    i = 0

    while i < len(values_text):
        ch = values_text[i]
        if ch == "'":
            current.append(ch)
            if in_string and i + 1 < len(values_text) and values_text[i + 1] == "'":
                current.append("'")
                i += 2
                continue
            in_string = not in_string
            i += 1
            continue

        if ch == "," and not in_string:
            values.append("".join(current).strip())
            current = []
            i += 1
            continue

        current.append(ch)
        i += 1

    if current:
        values.append("".join(current).strip())
    return values


def unquote_sql_string(token: str) -> str:
    token = token.strip()
    if token.upper().startswith("N'") and token.endswith("'"):
        body = token[2:-1]
    elif token.startswith("'") and token.endswith("'"):
        body = token[1:-1]
    else:
        return token
    return body.replace("''", "'")


def path_from_url(photo_url: str) -> Path:
    parsed = urlsplit(photo_url)
    if parsed.path:
        return Path(parsed.path.lstrip("/"))
    return Path(photo_url)


def extract_bmp_from_blob(blob: bytes) -> bytes:
    for offset in range(0, len(blob) - 14):
        if blob[offset : offset + 2] != b"BM":
            continue
        if offset + 6 > len(blob):
            continue
        file_size = struct.unpack_from("<I", blob, offset + 2)[0]
        end = offset + file_size
        if file_size >= 54 and end <= len(blob):
            return blob[offset:end]
    raise ValueError("could not locate embedded BMP payload in image blob")


def parse_employee_row(line: str) -> tuple[int, bytes, str]:
    values_start = line.find("VALUES(")
    if values_start == -1:
        raise ValueError("missing VALUES(...) in employee insert")
    values_text = line[values_start + len("VALUES(") :].rstrip()
    if values_text.endswith(")"):
        values_text = values_text[:-1]
    if values_text.endswith(";"):
        values_text = values_text[:-1]

    values = split_sql_values(values_text)
    if len(values) != 18:
        raise ValueError(f"expected 18 values for Employees row, got {len(values)}")

    employee_id = int(values[0])
    photo_hex = values[14]
    if not photo_hex.lower().startswith("0x"):
        raise ValueError("photo column is not a hex blob")
    blob = bytes.fromhex(photo_hex[2:])

    photo_path = unquote_sql_string(values[17])
    return employee_id, blob, photo_path


def bmp_to_png_bytes(bmp_bytes: bytes) -> bytes:
    out = io.BytesIO()
    with Image.open(io.BytesIO(bmp_bytes)) as img:
        img.save(out, format="PNG")
    return out.getvalue()


def iter_sql_statements(sql_iri: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []

    with urlopen(sql_iri) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8", errors="replace")
            if line.strip().lower() == "go":
                statement = "".join(current).strip()
                if statement:
                    statements.append(statement)
                current = []
                continue
            current.append(line)

    trailing = "".join(current).strip()
    if trailing:
        statements.append(trailing)
    return statements


def extract_photos(sql_iri: str, output_root: Path, ttl_output: Path) -> tuple[int, int]:
    extracted = 0
    converted = 0

    ttl_output.parent.mkdir(parents=True, exist_ok=True)
    with ttl_output.open("w", encoding="utf-8") as ttl_file:
        for statement in iter_sql_statements(sql_iri):
            compact = statement.lstrip()
            if not compact.startswith(EMPLOYEE_INSERT_PREFIXES):
                continue

            employee_id, blob, photo_url = parse_employee_row(compact)
            rel_bmp_path = path_from_url(photo_url)
            bmp_path = output_root / rel_bmp_path
            png_path = bmp_path.with_suffix(".png")

            bmp_bytes = extract_bmp_from_blob(blob)
            bmp_path.parent.mkdir(parents=True, exist_ok=True)
            bmp_path.write_bytes(bmp_bytes)
            extracted += 1

            png_bytes = bmp_to_png_bytes(bmp_bytes)
            png_path.parent.mkdir(parents=True, exist_ok=True)
            png_path.write_bytes(png_bytes)
            converted += 1

            png_b64 = base64.b64encode(png_bytes).decode("ascii")
            ttl_file.write(
                f"<http://example.org/northwind/employee-{employee_id}> "
                f"<http://xmlns.com/foaf/0.1/depiction> "
                f"<data:image/png;base64,{png_b64}> .\n"
            )

    return extracted, converted


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Extract employee photos from the Northwind SQL dump, "
            "writing BMP files using PhotoPath (without domain) and PNG copies."
        )
    )
    parser.add_argument(
        "--sql-iri",
        default=DEFAULT_SQL_IRI,
        help=f"IRI of the SQL dump file (default: {DEFAULT_SQL_IRI}).",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("."),
        help="Directory prepended to extracted relative file paths (default: current dir).",
    )
    parser.add_argument(
        "--ttl-output",
        type=Path,
        default=Path("./employees.ttl"),
        help="Path to Turtle output file (default: ./employees.ttl).",
    )
    args = parser.parse_args()

    extracted, converted = extract_photos(args.sql_iri, args.output_root, args.ttl_output)
    print(
        f"Extracted {extracted} BMP files and converted {converted} PNG files.",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
