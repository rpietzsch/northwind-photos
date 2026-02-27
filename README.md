# northwind-photos

Utility script to extract employee photos from a Northwind SQL dump, keep the original BMP files, convert them to PNG, and generate FOAF `depiction` triples in Turtle.

## Requirements

- `uv` (required to run the shebang script): <https://docs.astral.sh/uv/>

## Usage

```bash
./extract_photos.py
```

Optional flags:

- `--sql-iri <iri>`: SQL dump IRI to download and process (default: Microsoft Northwind raw dump URL).
- `--output-root <dir>`: prepend a base directory for extracted image paths (default: current directory).
- `--ttl-output <file>`: Turtle output path (default: `./employees.ttl`).

The script writes BMP files using the SQL `PhotoPath` value (domain removed), writes matching `.png` files, and writes triples to the Turtle file.

## Source / Attribution

- <https://github.com/rpietzsch/northwind-photos>
- This repository content is derived from the Northwind SQL dump: <https://raw.githubusercontent.com/microsoft/sql-server-samples/master/samples/databases/northwind-pubs/instnwnd.sql>
