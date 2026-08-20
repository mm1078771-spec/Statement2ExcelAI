import pdfplumber
import re

PDF = None

DATE_X_MIN = 15
DATE_X_MAX = 95

DESCRIPTION_X_MIN = 95
DESCRIPTION_X_MAX = 315

DEPOSIT_X_MIN = 315
DEPOSIT_X_MAX = 405

WITHDRAWAL_X_MIN = 405
WITHDRAWAL_X_MAX = 505

BALANCE_X_MIN = 505
BALANCE_X_MAX = 610

DATE_PATTERN = re.compile(r"^\d{2}-\d{2}-\d{4}$")
AMOUNT_PATTERN = re.compile(r"^[\d,]+\.\d{2}$")


def is_date(word):
    return bool(DATE_PATTERN.match(word["text"].strip()))


def is_amount(text):
    return bool(AMOUNT_PATTERN.match(text.strip()))


def group_words_into_lines(words):
    words = sorted(words, key=lambda w: (w["top"], w["x0"]))

    lines = []
    current_line = []
    current_y = None

    for word in words:
        y = word["top"]

        if current_y is None or abs(y - current_y) > 2:
            if current_line:
                lines.append(current_line)

            current_line = [word]
            current_y = y
        else:
            current_line.append(word)

    if current_line:
        lines.append(current_line)

    return lines


def join_pdf_words(line):
    """
    Join words from the same physical PDF line.
    """

    line = sorted(line, key=lambda w: w["x0"])

    result = ""

    for word in line:
        text = word["text"].strip()

        if not result:
            result = text

        elif text.startswith("/"):
            result += text

        else:
            result += " " + text

    return result


def join_description_lines(lines):
    """
    Reconstruct Canara Bank narration into one continuous string.

    Important distinction:

    PDF wrapping:
        .../KARNAT
        AKA/KKBK/...
        -> .../KARNATAKA/KKBK/...

    Genuine separate pieces:
        MB/.../M
        SHIVAPRASAD/...
        -> MB/.../M SHIVAPRASAD/...

        .../0945260000044
        0/M
        -> .../0945260000044 0/M
    """

    if not lines:
        return ""

    result = ""

    for line in lines:

        line = line.strip()

        if not line:
            continue

        if not result:
            result = line
            continue

        previous = result.rstrip()
        current = line

        # -------------------------------------------------
        # CHQ IS ALWAYS A SEPARATE FIELD
        # -------------------------------------------------

        if re.match(r"^Chq\s*:", current, re.IGNORECASE):
            result += " " + current
            continue

        # -------------------------------------------------
        # PREVIOUS LAST SEGMENT
        #
        # Example:
        # UPI/.../KARNAT
        #
        # We need "KARNAT", not the whole UPI string.
        # -------------------------------------------------

        previous_last = previous.split()[-1]

        if "/" in previous_last:
            previous_fragment = previous_last.rsplit("/", 1)[-1]
        else:
            previous_fragment = previous_last

        # -------------------------------------------------
        # CURRENT FIRST PIECE
        # -------------------------------------------------

        match = re.match(r"^([A-Za-z0-9]+)(.*)$", current)

        if match:
            current_first = match.group(1)
            current_remainder = match.group(2)
        else:
            current_first = ""
            current_remainder = current

        # -------------------------------------------------
        # DATE FRAGMENT
        #
        # /01/04/
        # 2024 11:22:51
        #
        # -> /01/04/2024 11:22:51
        # -------------------------------------------------

        if (
            previous.endswith("/")
            and re.match(r"^\d{4}\b", current)
        ):
            result += current
            continue

        # -------------------------------------------------
        # ALPHABETIC PDF WORD WRAPPING
        #
        # KARNAT + AKA -> KARNATAKA
        # PAY + MENT   -> PAYMENT
        # BHARTI + AI  -> BHARTIAI
        #
        # We ONLY join when the previous fragment is the
        # final slash-separated piece of the previous line.
        # -------------------------------------------------

        if (
            previous_fragment.isalpha()
            and current_first.isalpha()
            and len(previous_fragment) <= 8
            and len(current_first) <= 8
            and previous_last.endswith(previous_fragment)
            and (
                "/" in previous_last
                or previous_fragment == previous_last
            )
        ):
            # Replace only the final fragment.
            prefix = previous[:-len(previous_fragment)]

            result = (
                prefix
                + previous_fragment
                + current_first
                + current_remainder
            )

            continue

        # -------------------------------------------------
        # PDF REFERENCE / ID WRAPPING
        #
        # Examples:
        #
        # KMBMWEPL000000
        # 000000000000285160196
        #
        # becomes one continuous reference.
        #
        # Also:
        #
        # ...D9BE2
        # 1046D1A810BA
        #
        # becomes:
        #
        # ...D9BE21046D1A810BA
        #
        # But:
        #
        # 0945260000044
        # 0/M
        #
        # must remain separate.
        # -------------------------------------------------

        current_prefix = current.split("/", 1)[0]

        if (
            previous_last[-1:].isdigit()
            and current_prefix
            and current_prefix[0].isalnum()
            and len(current_prefix) >= 4
        ):
            result += current
            continue
        # -------------------------------------------------
        # EVERYTHING ELSE IS A SEPARATE LOGICAL PIECE
        # -------------------------------------------------

        result += " " + current

    return result

def parse_canara_pdf(pdf_path):
    PDF = pdf_path

    # ---------------------------------------------------------

    # ---------------------------------------------------------

    all_lines = []

    with pdfplumber.open(PDF) as pdf:

        for page_number, page in enumerate(pdf.pages, start=1):

            words = page.extract_words(
                x_tolerance=2,
                y_tolerance=3,
                keep_blank_chars=False
            )

            lines = group_words_into_lines(words)

            for line in lines:

                all_lines.append({
                    "page": page_number,
                    "y": line[0]["top"],
                    "words": line,
                    "text": join_pdf_words(line)
                })


    # ---------------------------------------------------------
    # REMOVE HEADERS / FOOTERS
    # ---------------------------------------------------------

    transaction_lines = []

    for line in all_lines:

        text = line["text"].strip()

        if not text:
            continue

        # Stop completely at the statement footer.
        if "END OF STATEMENT" in text.upper():
            break

        # Ignore known headers.
        if (
            text == "Date"
            or text == "Particulars"
            or text == "Deposits"
            or text == "Withdrawals"
            or text == "Balance"
        ):
            continue

        if (
            text.startswith("Date")
            and "Particulars" in text
        ):
            continue

        # Ignore page number.
        if re.fullmatch(
            r"page\s+\d+",
            text,
            re.IGNORECASE
        ):
            continue

        transaction_lines.append(line)


    # ---------------------------------------------------------
    # START FROM TRANSACTION TABLE
    # ---------------------------------------------------------
    #
    # Customer/account information is above the transaction
    # table. The transaction table begins after the column
    # headers:
    #
    # Date | Particulars | Deposits | Withdrawals | Balance
    #
    # Find the table header using the DATE/PARTICULARS
    # positions rather than arbitrary text.
    # ---------------------------------------------------------

    table_header_index = None

    for i, line in enumerate(transaction_lines):

        has_date_header = False
        has_particulars_header = False

        for word in line["words"]:

            text = word["text"].strip().lower()
            x0 = word["x0"]

            if text == "date" and DATE_X_MIN <= x0 <= DATE_X_MAX:
                has_date_header = True

            if (
                text == "particulars"
                and DESCRIPTION_X_MIN <= x0 < DESCRIPTION_X_MAX
            ):
                has_particulars_header = True

        if has_date_header and has_particulars_header:
            table_header_index = i
            break


    if table_header_index is not None:

        # Keep everything after the table header.
        transaction_lines = transaction_lines[
            table_header_index + 1:
        ]


    # ---------------------------------------------------------
    # FIND FIRST REAL TRANSACTION
    # ---------------------------------------------------------
    #
    # IMPORTANT:
    #
    # We DO NOT assume the first transaction starts with MB/.
    #
    # Different Canara statements may start with:
    #
    # MB/
    # UPI/
    # NEFT/
    # IMPS/
    # ATM/
    # CASH/
    # etc.
    #
    # The reliable structural marker is the FIRST DATE found
    # in the LEFT DATE COLUMN.
    #
    # Everything transaction-specific immediately before that
    # date belongs to the first transaction.
    #
    # Example:
    #
    # MB/09451400000102/M
    # SHIVAPRASAD/0945260000044
    # 0/M
    # 01-04-2024
    #
    # The first three lines must NOT be discarded.
    # ---------------------------------------------------------

    first_date_index = None

    for i, line in enumerate(transaction_lines):

        for word in line["words"]:

            if (
                DATE_X_MIN <= word["x0"] <= DATE_X_MAX
                and is_date(word)
            ):
                first_date_index = i
                break

        if first_date_index is not None:
            break


    if first_date_index is None:

        transaction_lines = []

    else:


        # -----------------------------------------------------
        # KEEP ONLY LINES THAT ARE ACTUALLY PART OF THE
        # FIRST TRANSACTION BEFORE THE FIRST DATE
        # -----------------------------------------------------

        pre_date_lines = transaction_lines[:first_date_index]

        transaction_prefix = []

        # Scan backwards from the first date.
        # The first transaction's continuation lines are the
        # Particulars-column lines immediately preceding the date.
        #
        # Stop when we reach the account/customer information.

        for line in reversed(pre_date_lines):

            has_description = any(
                DESCRIPTION_X_MIN <= word["x0"] < DESCRIPTION_X_MAX
                for word in line["words"]
            )

            if not has_description:
                break

            text = line["text"].strip()

            # Ignore obvious account/header information.
            if (
                "for A/c" in text
                or "between" in text
                or "Customer" in text
                or "Branch" in text
                or "IFSC" in text
                or "Address" in text
                or "Phone" in text
                or "Name" in text
                or "Opening" in text
            ):
                break

            transaction_prefix.append(line)

        transaction_prefix.reverse()

        transaction_lines = (
            transaction_prefix
            + transaction_lines[first_date_index:]
        )
    # ---------------------------------------------------------
    # BUILD TRANSACTION BLOCKS
    #
    # CANARA BANK RULE
    #
    # The first transaction may have description lines before
    # its date.
    #
    # Therefore:
    #
    #   MB/...                         \
    #   SHIVAPRASAD/...                |
    #   0/M                            | Transaction 1
    #   01-04-2024                     |
    #   SHIVAPRASAD/CANARA/...         |
    #   155266/...                     |
    #   Chq: 0                        /
    #
    # After the first transaction has started, Chq: marks the
    # end of the transaction in this Canara PDF format.
    #
    # We DO NOT assume that the first transaction starts with
    # MB/.
    # ---------------------------------------------------------

    transactions = []

    current = []

    seen_date = False
    seen_amount = False


    for line in transaction_lines:

        text = line["text"].strip()

        if not text:
            continue

        # -----------------------------------------------------
        # CHECK FOR LEFT-COLUMN DATE
        # -----------------------------------------------------

        has_date = False

        for word in line["words"]:

            if (
                DATE_X_MIN <= word["x0"] <= DATE_X_MAX
                and is_date(word)
            ):
                has_date = True
                break

        if has_date:
            seen_date = True

        # -----------------------------------------------------
        # CHECK FOR TRANSACTION AMOUNT
        # -----------------------------------------------------

        for word in line["words"]:

            x0 = word["x0"]
            text_value = word["text"].strip()

            if (
                DEPOSIT_X_MIN <= x0 < DEPOSIT_X_MAX
                or WITHDRAWAL_X_MIN <= x0 < WITHDRAWAL_X_MAX
                or BALANCE_X_MIN <= x0 <= BALANCE_X_MAX
            ):

                if is_amount(text_value):
                    seen_amount = True

        # -----------------------------------------------------
        # ADD LINE TO CURRENT TRANSACTION
        # -----------------------------------------------------

        current.append(line)

        # -----------------------------------------------------
        # CHQ ENDS THE TRANSACTION
        # -----------------------------------------------------

        if (
            re.search(
                r"\bChq\s*:",
                text,
                re.IGNORECASE
            )
            and seen_date
            and seen_amount
        ):

            transactions.append(current)

            current = []

            seen_date = False
            seen_amount = False


    # ---------------------------------------------------------
    # SAVE FINAL TRANSACTION
    # ---------------------------------------------------------

    if current and seen_date:
        transactions.append(current)


    # ---------------------------------------------------------
    # EXTRACT TRANSACTION DATA
    # ---------------------------------------------------------

    final_transactions = []


    for transaction in transactions:

        date = ""
        debit = ""
        credit = ""
        balance = ""

        description_lines = []

        # -----------------------------------------------------
        # PROCESS EACH PDF LINE
        # -----------------------------------------------------

        for line in transaction:

            line_description = []

            for word in line["words"]:

                text = word["text"].strip()
                x0 = word["x0"]

                # ---------------------------------------------
                # DATE
                # ---------------------------------------------

                if (
                    DATE_X_MIN <= x0 <= DATE_X_MAX
                    and is_date(word)
                ):

                    date = text

                # ---------------------------------------------
                # DESCRIPTION
                # ---------------------------------------------

                elif (
                    DESCRIPTION_X_MIN <= x0 < DESCRIPTION_X_MAX
                ):

                    line_description.append(word)

                # ---------------------------------------------
                # CREDIT
                # ---------------------------------------------

                elif (
                    DEPOSIT_X_MIN <= x0 < DEPOSIT_X_MAX
                    and is_amount(text)
                ):

                    credit = text

                # ---------------------------------------------
                # DEBIT
                # ---------------------------------------------

                elif (
                    WITHDRAWAL_X_MIN <= x0 < WITHDRAWAL_X_MAX
                    and is_amount(text)
                ):

                    debit = text

                # ---------------------------------------------
                # BALANCE
                # ---------------------------------------------

                elif (
                    BALANCE_X_MIN <= x0 <= BALANCE_X_MAX
                    and is_amount(text)
                ):

                    balance = text

            # -------------------------------------------------
            # SAVE DESCRIPTION LINE
            # -------------------------------------------------

            if line_description:

                line_description.sort(
                    key=lambda w: w["x0"]
                )

                text = join_pdf_words(line_description)

                if text:
                    description_lines.append(text)

        # -----------------------------------------------------
        # JOIN DESCRIPTION
        # -----------------------------------------------------

        description = join_description_lines(
            description_lines
        )

        # -----------------------------------------------------
        # SAVE
        # -----------------------------------------------------

        final_transactions.append({
            "Date": date,
            "Description": description,
            "Debit": debit,
            "Credit": credit,
            "Balance": balance
        })

    return final_transactions
