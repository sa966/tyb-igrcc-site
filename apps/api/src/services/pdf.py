import io
import pdfplumber
import re
from typing import List, Dict, Any
from src import logger

class PDFService:
    @staticmethod
    def extract_handicap_table(file_content: bytes) -> List[Dict[str, Any]]:
        """
        Extracts handicap data from PDF using a hybrid approach (Table + Text).
        Expected columns: S/N, NAME, EXACT, PLAYING
        """
        results = []
        table_records = []
        text_records = []
        
        try:
            with pdfplumber.open(io.BytesIO(file_content)) as pdf:
                last_headers = None
                for page in pdf.pages:
                    # 1. Try Table Extraction
                    tables = page.extract_tables()
                    for table in tables:
                        if not table: continue
                        
                        header_idx = -1
                        for idx, row in enumerate(table):
                            row_str = [str(c).upper() if c else "" for c in row]
                            # Look for NAME and any handicap-related header
                            has_name = any("NAME" in s for s in row_str)
                            has_hcp = any(s for s in row_str if s in ["EXACT", "PLAYING", "HCP", "PHCP", "HANDICAP"])
                            
                            if has_name and has_hcp:
                                header_idx = idx
                                break
                        
                        if header_idx != -1:
                            # Map headers to standard names if possible
                            raw_headers = table[header_idx]
                            headers = []
                            for j, h in enumerate(raw_headers):
                                h_upper = str(h).strip().upper() if h else ""
                                if "NAME" in h_upper: headers.append("NAME")
                                elif "EXACT" in h_upper or h_upper == "HCP": headers.append("EXACT")
                                elif "PLAYING" in h_upper or h_upper == "PHCP": headers.append("PLAYING")
                                elif "S/N" in h_upper or h_upper == "NO" or h_upper == "SN": headers.append("S/N")
                                else: headers.append(h_upper if h_upper else f"COL_{j}")
                            
                            start_row = header_idx + 1
                            last_headers = headers
                        elif last_headers and len(table[0]) == len(last_headers):
                            start_row = 0
                        else:
                            continue

                        for row_idx in range(start_row, len(table)):
                            row = table[row_idx]
                            if not row or all(not c for c in row): continue
                            rec = {}
                            for j, cell in enumerate(row):
                                if j < len(last_headers):
                                    rec[last_headers[j]] = str(cell).strip() if cell else ""
                            
                            if rec.get("NAME") and rec.get("NAME").upper() != "NAME":
                                name = rec["NAME"].strip()
                                if len(name) > 2:
                                    table_records.append(rec)

                    # 2. Try Text-based extraction as fallback/supplement
                    text = page.extract_text() or ""
                    lines = text.split('\n')
                    for line in lines:
                        line = line.strip()
                        # Skip headers and empty lines
                        if not line or any(h in line.upper() for h in ["S/N", "NAME", "EXACT", "HANDICAP LIST", "PAGE"]): 
                            continue
                        
                        # Regex explanation:
                        # (?:(\d+)\s+)?      -> Optional S/N
                        # ([A-Za-z\s\.\-\(\),]+?) -> Name (mixed case, dots, dashes, etc.)
                        # \s+([\+\-]?\d+\.?\d*|NH|--|0\.0) -> Exact Handicap
                        # \s+([\+\-]?\d+\.?\d*|NH|--) -> Playing Handicap (now allows decimals)
                        regex = r'^(?:(\d+)\s+)?([A-Za-z\s\.\-\(\),]+?)\s+([\+\-]?\d+\.?\d*|NH|--|0\.0)\s+([\+\-]?\d+\.?\d*|NH|--)$'
                        match = re.match(regex, line)
                        
                        if match:
                            name = match.group(2).strip()
                            if name.upper() in ["NAME", "NONE"] or len(name) < 3:
                                continue
                            
                            text_records.append({
                                "S/N": match.group(1) or "",
                                "NAME": name,
                                "EXACT": match.group(3),
                                "PLAYING": match.group(4),
                                "_src": "text"
                            })

            # 3. Merge and Deduplicate with strictness (OUTSIDE page loop)
            seen = set()
            for rec in table_records + text_records:
                name = rec.get("NAME", "").strip().upper()
                if not name or name == "NAME" or len(name) < 3:
                    continue
                if any(x in name for x in ["CAT ", "S/N", "HANDICAP LIST"]):
                    continue
                
                clean_name = " ".join(name.split())
                key = (clean_name, rec["EXACT"], rec["PLAYING"])
                if key not in seen:
                    results.append(rec)
                    seen.add(key)

        except Exception as e:
            logger.error(f"Error extracting PDF: {e}")
            raise Exception(f"Failed to process PDF: {str(e)}")
            
        logger.info(f"PDF Extraction result: {len(results)} records found after filtering and deduplication.")
        return results

pdf_service = PDFService()
