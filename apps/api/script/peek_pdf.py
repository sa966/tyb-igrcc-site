import pdfplumber

def inspect():
    with pdfplumber.open("tests/files/test_handicap_extraction.pdf") as pdf:
        for i in range(min(2, len(pdf.pages))):
            print(f"--- PAGE {i+1} ---")
            print(pdf.pages[i].extract_text())
            print("-" * 20)

if __name__ == "__main__":
    inspect()
