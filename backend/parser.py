import re
import sys
import pdfplumber


DATE_PATTERN = re.compile(r"^\d{2}/\d{2}/\d{4}$")
AMOUNT_PATTERN = re.compile(r"^[\d,]+\.\d{2}$")


def clean_text(value):
    if value is None:
        return ""

    value = str(value)

    # Remove PDF line breaks / repeated whitespace
    value = value.replace("\n", " ")
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def is_date(value):
    value = clean_text(value)
    return bool(DATE_PATTERN.fullmatch(value))


def is_amount(value):
    value = clean_text(value)
    return bool(AMOUNT_PATTERN.fullmatch(value))


def parse_sbi_pdf(pdf_path):

    transactions = []

    with pdfplumber.open(pdf_path) as pdf:

        print("Pages:", len(pdf.pages))

        for page_number, page in enumerate(pdf.pages, 1):

            print(f"Processing page {page_number}...")

            # ---------------------------------------------------------
            # THE SBI PDF IS A REAL TABLE.
            #
            # Use the horizontal/vertical lines in the PDF instead
            # of trying to guess transaction boundaries from text.
            # ---------------------------------------------------------

            tables = page.extract_tables(
                table_settings={
                    "vertical_strategy": "lines",
                    "horizontal_strategy": "lines",
                    "snap_tolerance": 3,
                    "join_tolerance": 3,
                    "edge_min_length": 20,
                    "intersection_tolerance": 3,
                }
            )

            if not tables:
                print(f"  No table found on page {page_number}")
                continue

            for table_number, table in enumerate(tables, 1):

                if not table:
                    continue

                for row in table:

                    if not row:
                        continue

                    # -------------------------------------------------
                    # We expect approximately:
                    #
                    # 0 = Value Date
                    # 1 = Post Date
                    # 2 = Details
                    # 3 = Ref No / Cheque No
                    # 4 = Debit
                    # 5 = Credit
                    # 6 = Balance
                    #
                    # Some extraction variations may produce fewer
                    # columns, so protect against that.
                    # -------------------------------------------------

                    row = list(row)

                    while len(row) < 7:
                        row.append("")

                    value_date = clean_text(row[0])
                    post_date = clean_text(row[1])
                    details = clean_text(row[2])
                    ref_no = clean_text(row[3])
                    debit = clean_text(row[4])
                    credit = clean_text(row[5])
                    balance = clean_text(row[6])

                    # -------------------------------------------------
                    # Ignore table header
                    # -------------------------------------------------

                    if value_date.lower() in (
                        "value date",
                        "date",
                    ):
                        continue

                    # -------------------------------------------------
                    # A REAL TRANSACTION MUST HAVE A VALUE DATE.
                    #
                    # This automatically excludes:
                    # - Statement Summary
                    # - Closing Balance
                    # - Bank warning/footer
                    # - Page number
                    # -------------------------------------------------

                    if not is_date(value_date):
                        continue

                    # -------------------------------------------------
                    # Clean amount columns
                    #
                    # PDF may represent empty cells as "-"
                    # -------------------------------------------------

                    if debit == "-":
                        debit = ""

                    if credit == "-":
                        credit = ""

                    if balance == "-":
                        balance = ""

                    # -------------------------------------------------
                    # Only accept proper amount values.
                    # This prevents random text from entering
                    # Debit/Credit/Balance.
                    # -------------------------------------------------

                    if debit and not is_amount(debit):
                        debit = ""

                    if credit and not is_amount(credit):
                        credit = ""

                    if balance and not is_amount(balance):
                        balance = ""

                    # -------------------------------------------------
                    # DESCRIPTION
                    #
                    # The Ref/Cheque number belongs to the transaction.
                    # Merge it into Description because our final
                    # Excel format has no separate Ref/Cheque column.
                    # -------------------------------------------------

                    description_parts = []

                    if details:
                        description_parts.append(details)

                    # Add Ref/Cheque number only when it is not
                    # already present inside the Details text.
                    if ref_no and ref_no != "-":
                        if ref_no not in details:
                            description_parts.append(ref_no)

                    description = " ".join(description_parts).strip()

                    # -------------------------------------------------
                    # Do not create empty transactions.
                    # -------------------------------------------------

                    if not description and not debit and not credit:
                        continue

                    transactions.append({
                        "Date": value_date,
                        "Description": description,
                        "Debit": debit,
                        "Credit": credit,
                        "Balance": balance,
                    })

    return transactions


def remove_duplicate_transactions(transactions):

    cleaned = []
    seen = set()

    for transaction in transactions:

        key = (
            transaction["Date"],
            transaction["Description"],
            transaction["Debit"],
            transaction["Credit"],
            transaction["Balance"],
        )

        if key in seen:
            continue

        seen.add(key)
        cleaned.append(transaction)

    return cleaned


def print_diagnostics(transactions):

    print()
    print("=" * 70)
    print("SBI PARSER DIAGNOSTICS")
    print("=" * 70)

    print("Transactions:", len(transactions))

    missing_date = sum(
        1 for t in transactions
        if not t["Date"]
    )

    missing_description = sum(
        1 for t in transactions
        if not t["Description"]
    )

    missing_balance = sum(
        1 for t in transactions
        if not t["Balance"]
    )

    print("Missing Date:", missing_date)
    print("Missing Description:", missing_description)
    print("Missing Balance:", missing_balance)

    print("=" * 70)


if __name__ == "__main__":

    if len(sys.argv) != 2:

        print("Usage:")
        print("python backend/parser.py <pdf>")
        print()
        print("Example:")
        print("python backend/parser.py 'sample-pdfs/SBI Bank St_unlocked.pdf'")

        sys.exit(1)

    pdf_path = sys.argv[1]

    transactions = parse_sbi_pdf(pdf_path)

    transactions = remove_duplicate_transactions(transactions)

    print_diagnostics(transactions)

    for i, transaction in enumerate(transactions, 1):

        print(f"\n{i}.")
        print(transaction)
