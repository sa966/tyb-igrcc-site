import io
import re
from typing import Any, Dict, List, Tuple, Optional

from oguild.response import Error
from src import logger


class ExcelService:
    """
    Service for processing Excel files (XLS and XLSX formats).
    Handles file reading, column normalization, and data extraction.
    """

    @staticmethod
    def _normalize_column_name(key: str) -> str:
        """
        Normalize column names to handle case-insensitive matching and common variations.
        Handles both string and integer keys (like year columns: 2022, 2023, etc.)
        """
        if not key:
            return ""
        # Convert to string first to handle integers (year columns) or numbers
        key_str = str(key) if not isinstance(key, str) else key
        
        # Basic cleanup
        normalized = key_str.lower().strip()
        
        # Remove common separators to unify variations (e.g. "first_name", "first-name", "first name" -> "firstname")
        normalized = normalized.replace(" ", "").replace("_", "").replace("-", "").replace(".", "")
        
        return normalized

    @staticmethod
    def _get_column_mapping() -> Dict[str, List[str]]:
        """
        Returns a dictionary mapping standardized field names to their possible aliases/misspellings.
        """
        return {
            "s_n": ["sn", "sno", "serial", "serialnumber", "serialno", "s/n", "no", "number"],
            "first_name": ["firstname", "first", "fname", "givenname"],
            "last_name": ["lastname", "last", "lname", "surname", "suname", "familyname"],
            "middle_name": ["middlename", "middle", "mname", "initials"],
            "title": ["title", "prefix", "honorific", "salutation"],
            "tybid": ["tybid", "tybnumber", "tybno", "membershipid", "id", "tyb_id"],
            "membership_plan": ["membershipplan", "plan", "membershiptype", "category"],
            "membership_number": ["membershipnumber", "membershipno", "memberno"],
            "email": ["email", "emailaddress", "e-mail"],
            "phone": ["phone", "phonenumber", "mobile", "contact"],
            "gender": ["gender", "sex"],
            "date_of_birth": ["dob", "dateofbirth", "birthdate", "birthday"],
            "exact": ["exact", "handicap", "hcp"],
            "playing": ["playing", "playinghcp", "playing_hcp", "phcp"],
        }

    @staticmethod
    def _match_column_name(clean_key: str) -> Optional[str]:
        """
        Match a cleaned column key against known field mappings.
        Returns the standardized field name if found, else None.
        """
        mapping = ExcelService._get_column_mapping()
        
        # Direct match check
        if clean_key in mapping:
            return clean_key
            
        # Alias check
        for standard_key, aliases in mapping.items():
            if clean_key == standard_key: # exact match with standard key (after cleaning)
                return standard_key
            if clean_key in aliases:
                return standard_key
                
        return None

    @staticmethod
    def _normalize_member_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normalize member data by mapping identified columns to standard keys.
        Prioritizes name-based matching over positional assumptions.
        """
        normalized = dict(data)
        
        # Iterate over all keys in the data row
        for key, value in data.items():
            # Skip empty keys
            if not key:
                continue
                
            clean_key = ExcelService._normalize_column_name(key)
            
            # Check if it's a year column (4 digits, e.g., 2022)
            if clean_key.isdigit() and len(clean_key) == 4 and 1900 <= int(clean_key) <= 2100:
                # It's likely a year column, leave it as is or ensure it's an integer key
                try:
                    normalized[int(clean_key)] = str(value).strip() if value is not None else ""
                except ValueError:
                    normalized[key] = str(value).strip() if value is not None else ""
                continue
                
            matched_field = ExcelService._match_column_name(clean_key)
            
            if matched_field:
                val = str(value).strip() if value is not None else ""
                if val: # Only update if we have a value (don't overwrite with empty if we already have data)
                    # For duplicate matches (e.g. "Surname" and "Last Name" columns both present), 
                    # we prefer the first one found or we could overwrite. 
                    # Overwriting usually fine as they should be identical.
                    normalized[matched_field] = val
                    
                    # Special handling for aliases that map to multiple internal fields
                    if matched_field == "last_name":
                        normalized["surname"] = val
                    if matched_field == "s_n":
                        normalized["sn"] = val

        return normalized

    @staticmethod
    def _detect_file_format(file_bytes: io.BytesIO) -> tuple[bool, bool]:
        """
        Detect Excel file format by checking file signature.
        Returns (is_xls, is_xlsx)
        """
        file_bytes.seek(0)
        file_signature = file_bytes.read(8)
        file_bytes.seek(0)
        # XLS files start with OLE2 compound document signature
        is_xls = file_signature[:8] == b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
        # XLSX files are ZIP archives (start with PK signature)
        is_xlsx = file_signature[:2] == b'PK'
        return is_xls, is_xlsx

    @staticmethod
    def _find_header_row(df, max_rows_to_check=10) -> int:
        """
        Dynamically find the index of the header row.
        Scans the first few rows and counts matches against known column names.
        """
        import pandas as pd
        
        best_row_idx = -1
        max_matches = 0
        
        # Get mapping keys and aliases to check against
        mapping = ExcelService._get_column_mapping()
        all_keywords = set()
        for k, aliases in mapping.items():
            all_keywords.add(k)
            all_keywords.update(aliases)
        
        rows_to_check = min(len(df), max_rows_to_check)
        
        for idx in range(rows_to_check):
            row_values = df.iloc[idx].values
            matches = 0
            for val in row_values:
                if pd.isna(val):
                    continue
                clean_val = ExcelService._normalize_column_name(str(val))
                if clean_val in all_keywords:
                    matches += 1
                elif clean_val.isdigit() and len(clean_val) == 4: # Check for year columns
                     matches += 1
            
            print(f"DEBUG: Row {idx} matches: {matches} (values: {row_values})", flush=True)
            # Heuristic: If we find a row with multiple matches, it's a strong candidate
            if matches > max_matches:
                max_matches = matches
                best_row_idx = idx
        
        # If no good match found, default to row 1 (index 1) if available, else 0
        if best_row_idx == -1:
            print(f"DEBUG: Header detection failed, defaulting to 1", flush=True)
            logger.warning("Could not dynamically detect header row. Defaulting to index 1 (row 2).")
            return 1
            
        print(f"DEBUG: Detected header at row index {best_row_idx} with {max_matches} matches.", flush=True)
        logger.info(f"Detected header at row index {best_row_idx} with {max_matches} matches.")
        return best_row_idx

    @staticmethod
    async def read_excel_with_pandas(file_bytes: io.BytesIO) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Read Excel file using pandas (supports both XLS and XLSX).
        Handles 2-row headers where regular columns are merged vertically (Name in row 1)
        and year columns are merged horizontally (Status in row 1, Years in row 2).
        """
        import pandas as pd

        # Read first few rows without header to detect structure
        file_bytes.seek(0)
        # Read enough rows to find the header
        preview_df = pd.read_excel(file_bytes, header=None, nrows=15, engine=None)
        
        header_row_idx = ExcelService._find_header_row(preview_df)
        
        # Now read the full file starting from the detected header row
        file_bytes.seek(0)
        df = pd.read_excel(file_bytes, header=None, skiprows=header_row_idx, engine=None)
        print(f"DEBUG: Read df with shape {df.shape}", flush=True)
        
        if len(df) < 1:
            return [], {"total_rows_read": 0, "valid_rows_after_filter": 0, "duplicates_removed": 0}

        # Pre-processing: Detect and remove "column index" rows (e.g. containing "(a)", "(b)", etc.)
        # These sometimes appear after headers and should be ignored.
        import re
        rows_to_drop = []
        # Check the first few rows after the main header (index 1 to 5)
        for i in range(1, min(6, len(df))): 
            row = df.iloc[i]
            match_count = 0
            total_filled = 0
            for val in row:
                s_val = str(val).strip()
                if pd.notna(val) and s_val:
                    total_filled += 1
                    if re.match(r'^\(\s*[a-zA-Z]\s*\)$', s_val):
                        match_count += 1
            
            # If we find at least 2 matches or more than 50% of filled cells match, it's likely a column index row
            if total_filled > 0 and (match_count >= 2 or (match_count / total_filled) > 0.5):
                 rows_to_drop.append(i)
        
        if rows_to_drop:
             logger.info(f"Dropping rows detected as column indices (e.g. '(a)'): {rows_to_drop}. indices are relative to detected header.")
             df = df.drop(df.index[rows_to_drop]).reset_index(drop=True)

        # Row 0 is the main detected header.
        row0 = df.iloc[0]
        
        # Log detected raw headers
        # Convert row0 to list of strings
        row0_list = [str(x) if pd.notna(x) else "" for x in row0.tolist()]
        logger.info(f"Raw Header Row 1 (Index {header_row_idx}): {row0_list}")

        is_two_row_header = False
        headers = []

        if len(df) >= 2:
            row1 = df.iloc[1]
            row1_list = [str(x) if pd.notna(x) else "" for x in row1.tolist()]
            logger.info(f"Potential Header Row 2 (Index {header_row_idx + 1}): {row1_list}")
            
            # Heuristic to decide if Row 1 is a sub-header or data:
            # Check "anchor" columns like "First Name", "Email", "S/N".
            # In a 2-row merge, these are vertically merged, so Row 1 should be empty (NaN or "") for these columns.
            # In a 1-row header, Row 1 is data, so these columns should have values (names, emails).
            
            anchor_indices = []
            for idx, val in enumerate(row0):
                clean_val = ExcelService._normalize_column_name(str(val))
                if clean_val in ["firstname", "lastname", "surname", "email", "sn", "sno", "serialnumber"]:
                    anchor_indices.append(idx)
            
            empty_anchors_in_row1 = 0
            has_year_in_row1 = False
            
            for idx in anchor_indices:
                val1 = row1[idx]
                if pd.isna(val1) or str(val1).strip() == "":
                    empty_anchors_in_row1 += 1
            
            # Also check if row1 contains explicit years (common in the 2-row format)
            for val in row1:
                s_val = str(val).strip()
                if s_val.replace('.', '').isdigit() and len(s_val.split('.')[0]) == 4:
                     year_val = int(s_val.split('.')[0])
                     if 2000 <= year_val <= 2100:
                         has_year_in_row1 = True
                         break

            # Decision Logic:
            # If we found known anchor columns and they are mostly empty in Row 1 -> Likely 2-row header (vertically merged)
            # OR if Row 1 has years (and Row 0 didn't have years in those spots) -> Likely 2-row header
            # Otherwise -> Likely 1-row header
            
            if (anchor_indices and empty_anchors_in_row1 == len(anchor_indices)) or has_year_in_row1:
                is_two_row_header = True
                logger.info("Detected 2-row header structure based on empty anchor columns in row 2 or presence of years.")
            else:
                is_two_row_header = False
                logger.info("Detected 1-row header structure (Row 2 looks like data).")

        if is_two_row_header:
            # Construct composite header
            row1 = df.iloc[1]
            for c0, c1 in zip(row0, row1):
                v0 = str(c0).strip() if pd.notna(c0) else ""
                v1 = str(c1).strip() if pd.notna(c1) else ""
                
                # If v1 is a year, use it
                if v1.replace('.', '').isdigit() and len(v1.split('.')[0]) == 4:
                    headers.append(v1)
                elif v1: 
                    headers.append(v1)
                else:
                    headers.append(v0)
            
            df.columns = headers
            df = df.iloc[2:] # specific to 2-row header
        else:
            # Single row header
            headers = [str(v).strip() if pd.notna(v) else "" for v in row0]
            df.columns = headers
            df = df.iloc[1:] # Skip just the header row

        logger.info(f"Final Resolved Headers: {headers}")

        members_data = df.replace({pd.NA: None, pd.NaT: None}).to_dict("records")
        
        # Clean up and normalize data
        cleaned_data = []
        
        for member in members_data:
            # First pass: clean values and preserve strict keys
            cleaned_member = {}
            for key, value in member.items():
                if value is None or (isinstance(value, float) and pd.isna(value)):
                    cleaned_member[key] = ""
                else:
                    cleaned_member[key] = str(value).strip()
            
            # Normalize column names using our robust mapper
            normalized_member = ExcelService._normalize_member_data(cleaned_member)
            
            # Filter out empty rows (where all normalized fields are empty)
            has_data = False
            meaningful_fields = ["first_name", "last_name", "surname", "middle_name", "email", "tybid", "membership_number", "phone"]
            
            # Also check if any year column has data
            for k, v in normalized_member.items():
                if v and (k in meaningful_fields or (isinstance(k, int) and 2000 <= k <= 2100)):
                     has_data = True
                     break
                     
            if has_data:
                cleaned_data.append(normalized_member)

        logger.info(
            f"Excel import: Read {len(members_data)} rows from detected header, "
            f"found {len(cleaned_data)} valid data rows."
        )

        # Remove duplicates
        unique_members = []
        seen_members = set()
        removed_duplicates = []

        for member in cleaned_data:
            f_name = (member.get("first_name") or "").lower().strip()
            l_name = (member.get("last_name") or member.get("surname") or "").lower().strip()
            m_name = (member.get("middle_name") or "").strip().lower()
            tybid = (member.get("tybid") or "").strip().lower()
            email = (member.get("email") or "").strip().lower()
            
            if not f_name and not l_name and not m_name and not tybid and not email:
                continue

            # Create a simple unique key. Priority: TYBID -> Email -> Name
            if tybid:
                 unique_key = f"tybid:{tybid}"
            elif member.get("email"):
                 unique_key = f"email:{member.get('email').lower().strip()}"
            else:
                 unique_key = f"name:{f_name}|{l_name}"

            if unique_key not in seen_members:
                seen_members.add(unique_key)
                unique_members.append(member)
            else:
                removed_duplicates.append(unique_key)
        
        stats = {
            "total_rows_read": len(members_data),
            "valid_rows_after_filter": len(cleaned_data),
            "duplicates_removed": len(removed_duplicates),
             "header_row_index": header_row_idx
        }

        return unique_members, stats

    @staticmethod
    async def read_excel_with_xlrd(file_content: bytes) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Read XLS file using xlrd library using dynamic header detection logic with 2-row support.
        """
        import xlrd
        
        workbook = xlrd.open_workbook(file_contents=file_content)
        sheet = workbook.sheet_by_index(0)
        
        # Basic dynamic header detection for xlrd
        best_row_idx = 0
        max_matches = 0
        mapping = ExcelService._get_column_mapping()
        all_keywords = set()
        for k, aliases in mapping.items():
            all_keywords.add(k)
            all_keywords.update(aliases)
            
        rows_to_check = min(sheet.nrows, 15)
        for idx in range(rows_to_check):
            matches = 0
            for col_idx in range(sheet.ncols):
                val = str(sheet.cell_value(idx, col_idx))
                clean_val = ExcelService._normalize_column_name(val)
                if clean_val in all_keywords:
                    matches += 1
            if matches > max_matches:
                max_matches = matches
                best_row_idx = idx
        
        logger.info(f"XLRD: Detected header at row {best_row_idx}")
        
        # Determine effective headers by checking 2 rows
        headers = []
        has_next_row = (best_row_idx + 1) < sheet.nrows
        
        for col_idx in range(sheet.ncols):
            v0 = str(sheet.cell_value(best_row_idx, col_idx)).strip()
            v1 = str(sheet.cell_value(best_row_idx + 1, col_idx)).strip() if has_next_row else ""
            
            if v1.replace('.', '').isdigit() and len(v1.split('.')[0]) == 4:
                headers.append(v1)
            elif v1:
                headers.append(v1)
            else:
                headers.append(v0)
            
        members_data = []
        # Iterate rows after header (skip best_row_idx and the next one if we used it)
        start_data_row = best_row_idx + 2 if has_next_row else best_row_idx + 1
        
        for row_idx in range(start_data_row, sheet.nrows):
            row_data = {}
            for col_idx, header in enumerate(headers):
                value = sheet.cell_value(row_idx, col_idx)
                row_data[header] = str(value).strip() if value else ""
            
            normalized_member = ExcelService._normalize_member_data(row_data)
            
            # Basic validation
            if any(normalized_member.get(k) for k in ["first_name", "last_name", "surname", "middle_name", "tybid", "email"]):
                members_data.append(normalized_member)
        
        return members_data, {"duplicates_removed": 0, "total_rows": len(members_data)}

    @staticmethod
    async def read_excel_with_openpyxl(file_bytes: io.BytesIO) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Read XLSX file using openpyxl with dynamic header detection and 2-row support.
        """
        import openpyxl
        
        workbook = openpyxl.load_workbook(file_bytes)
        sheet = workbook.active
        
        # Manual scanning for header
        best_row_idx = 1 # 1-based index
        max_matches = 0
        mapping = ExcelService._get_column_mapping()
        all_keywords = set()
        for k, aliases in mapping.items():
            all_keywords.add(k)
            all_keywords.update(aliases)
            
        # Scan first 15 rows
        for i, row in enumerate(sheet.iter_rows(min_row=1, max_row=15, values_only=True), 1):
            matches = 0
            for cell in row:
                if cell:
                    clean_val = ExcelService._normalize_column_name(str(cell))
                    if clean_val in all_keywords:
                        matches += 1
            if matches > max_matches:
                max_matches = matches
                best_row_idx = i
                
        logger.info(f"OpenPyXL: Detected header at row {best_row_idx}")
        
        # Combine 2 rows for headers
        row0 = list(sheet.iter_rows(min_row=best_row_idx, max_row=best_row_idx, values_only=True))[0]
        try:
            row1 = list(sheet.iter_rows(min_row=best_row_idx + 1, max_row=best_row_idx + 1, values_only=True))[0]
        except IndexError:
            row1 = [None] * len(row0)
            
        headers = []
        # get headers from the combined rows
        for i in range(len(row0)):
            c0 = row0[i] if i < len(row0) else None
            c1 = row1[i] if i < len(row1) else None
            
            v0 = str(c0).strip() if c0 else ""
            v1 = str(c1).strip() if c1 else ""
            
            if v1.replace('.', '').isdigit() and len(v1.split('.')[0]) == 4:
                headers.append(v1)
            elif v1:
                headers.append(v1)
            else:
                 headers.append(v0 if v0 else f"Unnamed:{i}")
            
        members_data = []
        
        # Start reading from row after the 2 header rows
        start_row = best_row_idx + 2
        
        for row in sheet.iter_rows(min_row=start_row, values_only=True):
            row_data = {}
            for idx, cell_value in enumerate(row):
                if idx < len(headers):
                    header = headers[idx]
                    row_data[header] = str(cell_value).strip() if cell_value else ""
            
            normalized_member = ExcelService._normalize_member_data(row_data)
             # Basic validation
            if any(normalized_member.get(k) for k in ["first_name", "last_name", "surname", "middle_name", "tybid", "email"]):
                members_data.append(normalized_member)

        return members_data, {"duplicates_removed": 0, "total_rows": len(members_data)}

    @staticmethod
    async def read_pdf_file(file) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Read PDF file containing tabular member data using pdfplumber.
        Extracts tables from all pages, detects headers, and normalizes data.
        Handles 2-row merged headers and repeated headers across pages.
        """
        import pdfplumber

        file_content = await file.read()
        file_bytes = io.BytesIO(file_content)

        all_rows = []
        with pdfplumber.open(file_bytes) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        if row:
                            # Clean newlines within cell values (PDF wrapping)
                            cleaned = [
                                str(v).replace("\n", " ").strip() if v else None
                                for v in row
                            ]
                            all_rows.append(cleaned)

        if not all_rows:
            raise Error("No tables found in the PDF file", 400)

        # Detect header row: prioritize rows with the most known column-name
        # keyword matches. Year-only rows (sub-headers) are scored lower.
        mapping = ExcelService._get_column_mapping()
        all_keywords = set()
        for k, aliases in mapping.items():
            all_keywords.add(k)
            all_keywords.update(aliases)

        best_row_idx = 0
        best_keyword_matches = 0
        best_total_matches = 0
        rows_to_check = min(len(all_rows), 15)

        for idx in range(rows_to_check):
            keyword_matches = 0
            year_matches = 0
            for val in all_rows[idx]:
                if val:
                    clean_val = ExcelService._normalize_column_name(str(val))
                    if clean_val in all_keywords:
                        keyword_matches += 1
                    elif clean_val.isdigit() and len(clean_val) == 4 and 2000 <= int(clean_val) <= 2100:
                        year_matches += 1
            total = keyword_matches + year_matches
            # Prefer rows with more keyword matches; break ties with total
            if (keyword_matches > best_keyword_matches) or (
                keyword_matches == best_keyword_matches and total > best_total_matches
            ):
                best_keyword_matches = keyword_matches
                best_total_matches = total
                best_row_idx = idx

        logger.info(
            f"PDF: Detected header at row {best_row_idx} "
            f"with {best_keyword_matches} keyword matches, {best_total_matches} total matches"
        )

        if best_total_matches == 0:
            raise Error("Could not detect a valid header row in the PDF tables", 400)

        # Check for 2-row header: row 0 has column names + group header (e.g.
        # "Membership Payment Status"), row 1 has years under the group span.
        header_row = all_rows[best_row_idx]
        has_next_row = (best_row_idx + 1) < len(all_rows)

        headers = []
        is_two_row_header = False

        if has_next_row:
            next_row = all_rows[best_row_idx + 1]
            # Check if next row contains year values
            has_year_in_next = False
            for val in next_row:
                if val:
                    s_val = str(val).strip().replace('.', '')
                    if s_val.isdigit() and len(s_val) == 4 and 2000 <= int(s_val) <= 2100:
                        has_year_in_next = True
                        break

            # Check if anchor columns in next row are empty (vertically merged)
            anchor_indices = []
            for idx, val in enumerate(header_row):
                if val:
                    clean_val = ExcelService._normalize_column_name(str(val))
                    if clean_val in ["firstname", "lastname", "surname", "email", "sn", "sno", "s/n"]:
                        anchor_indices.append(idx)

            empty_anchors = 0
            for idx in anchor_indices:
                if idx < len(next_row):
                    val = next_row[idx]
                    if not val or str(val).strip() == "":
                        empty_anchors += 1

            if (anchor_indices and empty_anchors == len(anchor_indices)) or has_year_in_next:
                is_two_row_header = True

        if is_two_row_header:
            next_row = all_rows[best_row_idx + 1]
            col_count = max(len(header_row), len(next_row))
            for i in range(col_count):
                v0 = str(header_row[i]).strip() if i < len(header_row) and header_row[i] else ""
                v1 = str(next_row[i]).strip() if i < len(next_row) and next_row[i] else ""

                # If sub-header is a year, use the year
                if v1.replace('.', '').isdigit() and len(v1.split('.')[0]) == 4:
                    headers.append(v1)
                elif v0:
                    # Use the main header value (column name)
                    headers.append(v0)
                elif v1:
                    headers.append(v1)
                else:
                    headers.append("")
            data_start = best_row_idx + 2
        else:
            headers = [str(v).strip() if v else "" for v in header_row]
            data_start = best_row_idx + 1

        logger.info(f"PDF: Final headers ({len(headers)}): {headers}")

        # Build a fingerprint of the header row(s) to filter out repeated
        # headers on subsequent pages.
        header_fingerprint = tuple(
            (str(v).strip().lower() if v else "") for v in header_row
        )

        # Parse data rows, skipping repeated header rows
        members_data = []
        for row in all_rows[data_start:]:
            # Skip rows that match the header fingerprint (repeated on new pages)
            row_fingerprint = tuple(
                (str(v).strip().lower() if v else "") for v in row[:len(header_fingerprint)]
            )
            if row_fingerprint == header_fingerprint:
                continue

            # Skip sub-header rows (all years or empty)
            if is_two_row_header:
                non_empty = [v for v in row if v and str(v).strip()]
                is_year_row = all(
                    str(v).strip().replace('.', '').isdigit()
                    and len(str(v).strip().split('.')[0]) == 4
                    and 2000 <= int(str(v).strip().split('.')[0]) <= 2100
                    for v in non_empty
                ) if non_empty else False
                if is_year_row:
                    continue

            row_data = {}
            for idx, val in enumerate(row):
                if idx < len(headers) and headers[idx]:
                    row_data[headers[idx]] = str(val).strip() if val else ""

            normalized_member = ExcelService._normalize_member_data(row_data)

            meaningful_fields = [
                "first_name", "last_name", "surname", "middle_name",
                "email", "tybid", "membership_number", "phone",
            ]
            has_data = False
            for k, v in normalized_member.items():
                if v and (k in meaningful_fields or (isinstance(k, int) and 2000 <= k <= 2100)):
                    has_data = True
                    break

            if has_data:
                members_data.append(normalized_member)

        # Remove duplicates
        unique_members = []
        seen_members = set()
        removed_duplicates = 0

        for member in members_data:
            f_name = (member.get("first_name") or "").lower().strip()
            l_name = (member.get("last_name") or member.get("surname") or "").lower().strip()
            m_name = (member.get("middle_name") or "").strip().lower()
            tybid = (member.get("tybid") or "").strip().lower()
            email = (member.get("email") or "").strip().lower()

            if not f_name and not l_name and not m_name and not tybid and not email:
                continue

            if tybid:
                unique_key = f"tybid:{tybid}"
            elif email:
                unique_key = f"email:{email}"
            else:
                unique_key = f"name:{f_name}|{l_name}"

            if unique_key not in seen_members:
                seen_members.add(unique_key)
                unique_members.append(member)
            else:
                removed_duplicates += 1

        stats = {
            "total_rows_read": len(all_rows) - data_start,
            "valid_rows_after_filter": len(members_data),
            "duplicates_removed": removed_duplicates,
            "header_row_index": best_row_idx,
        }

        logger.info(
            f"PDF import: Read {stats['total_rows_read']} rows, "
            f"found {len(unique_members)} unique valid members."
        )

        return unique_members, stats

    @staticmethod
    async def read_excel_file(file) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Read Excel file (XLS or XLSX) and return list of dictionaries.
        Tries pandas first, then falls back to xlrd/openpyxl.
        """
        file_content = await file.read()
        file_bytes = io.BytesIO(file_content)
        
        is_xls, is_xlsx = ExcelService._detect_file_format(file_bytes)
        
        # Try pandas first (supports both formats)
        try:
            return await ExcelService.read_excel_with_pandas(file_bytes)
        except (ImportError, Exception) as e:
            # Fallback to direct library usage if pandas fails or is not available
            logger.warning(f"Pandas import/read failed, using fallback: {str(e)}")
            try:
                if is_xls:
                    return await ExcelService.read_excel_with_xlrd(file_content)
                elif is_xlsx:
                    return await ExcelService.read_excel_with_openpyxl(file_bytes)
                else:
                    raise Error(
                        "Unsupported file format. Please use XLS or XLSX format.",
                        400
                    )
            except (ImportError, Exception) as e:
                error_msg = str(e)
                if is_xls and "xlrd" in error_msg.lower():
                    raise Error(
                        "XLS file format requires xlrd library. Please install it: pip install xlrd",
                        400
                    )
                elif not is_xls and not is_xlsx:
                    raise Error(
                        "Unsupported file format. Please use XLS or XLSX format.",
                        400
                    )
                else:
                    raise Error(
                        f"Failed to read Excel file: {error_msg}",
                        400
                    )
