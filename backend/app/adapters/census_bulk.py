"""Bounded Census bulk CSV sections. Never extract archive paths."""
import csv
from io import BytesIO, StringIO
from zipfile import BadZipFile, ZipFile


def read_census_sections(raw, program):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()
            files = [item for item in entries if item.filename == program+"-mf.csv"]
            if len(entries) > 5 or len(files) != 1 or files[0].file_size > 5_000_000 or files[0].flag_bits & 1:
                raise ValueError("CENSUS_ARCHIVE_INVALID_OR_EXCESSIVE")
            content = archive.read(files[0]).decode("utf-8-sig")
    except (BadZipFile, UnicodeError) as error:
        raise ValueError("CENSUS_ARCHIVE_UNREADABLE") from error
    sections, name, header = {}, None, None
    known = {"CATEGORIES", "DATA TYPES", "ERROR TYPES", "GEO LEVELS", "TIME PERIODS", "NOTES", "DATA UPDATED ON", "DATA"}
    for row in csv.reader(StringIO(content)):
        if not row:
            continue
        if row[0] in known and len(row) == 1:
            if row[0] in sections:
                raise ValueError("CENSUS_DUPLICATE_SECTION")
            name, header = row[0], None
            sections[name] = []
        elif name in {"CATEGORIES", "DATA TYPES", "GEO LEVELS", "TIME PERIODS", "DATA"}:
            if header is None:
                if len(set(row)) != len(row):
                    raise ValueError("CENSUS_DUPLICATE_COLUMN")
                header = row
            else:
                if len(row) != len(header):
                    raise ValueError("CENSUS_COLUMNS_CHANGED")
                sections[name].append(dict(zip(header, row)))
    if not all(sections.get(name) for name in ("CATEGORIES", "DATA TYPES", "GEO LEVELS", "TIME PERIODS", "DATA")):
        raise ValueError("CENSUS_REQUIRED_SECTION_EMPTY")
    return sections
