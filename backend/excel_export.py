from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from openpyxl.utils import get_column_letter
import re
from datetime import datetime


def clean_description(value):
    """
    Clean description text without changing its actual content.
    Converts HTML <br> tags to real Excel line breaks.
    Removes any other HTML tags.
    """

    if value is None:
        return ""

    value = str(value)

    # Convert HTML line breaks to real line breaks
    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.IGNORECASE)

    # Remove any remaining HTML tags
    value = re.sub(r"<[^>]+>", "", value)

    # Normalize line endings
    value = value.replace("\r\n", "\n").replace("\r", "\n")

    return value.strip()


def clean_amount(value):
    """
    Convert bank amount text into a real Python number.

    Examples:
        '1,234.50' -> 1234.50
        '₹1,234.50' -> 1234.50
        ' 1,234.50 ' -> 1234.50

    Empty values remain None.
    """

    if value is None:
        return None

    if isinstance(value, (int, float)):
        return value

    value = str(value).strip()

    if not value:
        return None


    # Remove currency symbols, commas and spaces
    value = value.replace(",", "")
    value = value.replace("₹", "")
    value = value.replace("Rs.", "")
    value = value.replace("Rs", "")
    value = value.strip()

    # Keep only a valid number
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", value):
        return None

    try:
        return float(value)
    except ValueError:
        return None


def clean_date(value):
    """
    Convert DD-MM-YYYY bank date text into a real Python date.
    """

    if value is None:
        return None

    if isinstance(value, datetime):
        return value.date()

    value = str(value).strip()

    if not value:
        return None

    try:
        return datetime.strptime(
            value,
            "%d-%m-%Y"
        ).date()
    except ValueError:
        return None


def transactions_to_excel(transactions, output_path):
    """
    Convert parsed bank transactions into an Excel file.

    Columns:
    Date | Description | Debit | Credit | Balance
    """

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Transactions"

    headers = [
        "Date",
        "Description",
        "Debit",
        "Credit",
        "Balance"
    ]

    # Header row
    for column, header in enumerate(headers, start=1):

        cell = worksheet.cell(
            row=1,
            column=column,
            value=header
        )

        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")

    # Transaction rows
    for row_number, transaction in enumerate(
        transactions,
        start=2
    ):

        # Date
        date_value = clean_date(
            transaction.get("Date")
        )

        date_cell = worksheet.cell(
            row=row_number,
            column=1,
            value=date_value
        )

        if date_value:
            date_cell.number_format = "dd-mm-yyyy"

        # Description
        description = clean_description(
            transaction.get("Description", "")
        )

        worksheet.cell(
            row=row_number,
            column=2,
            value=description
        )

        # Debit
        debit = clean_amount(
            transaction.get("Debit")
        )

        worksheet.cell(
            row=row_number,
            column=3,
            value=debit
        )

        # Credit
        credit = clean_amount(
            transaction.get("Credit")
        )

        worksheet.cell(
            row=row_number,
            column=4,
            value=credit
        )

        # Balance
        balance = clean_amount(
            transaction.get("Balance")
        )

        worksheet.cell(
            row=row_number,
            column=5,
            value=balance
        )

    # Number formatting
    for row in worksheet.iter_rows(
        min_row=2,
        min_col=3,
        max_col=5
    ):

        for cell in row:

            if isinstance(cell.value, (int, float)):
                cell.number_format = '#,##0.00'

    # Column widths
    widths = {
        1: 15,
        2: 90,
        3: 18,
        4: 18,
        5: 18
    }

    for column, width in widths.items():

        worksheet.column_dimensions[
            get_column_letter(column)
        ].width = width

    # Wrap long descriptions
    for row in worksheet.iter_rows(
        min_row=2,
        min_col=2,
        max_col=2
    ):

        row[0].alignment = Alignment(
            wrap_text=True,
            vertical="top"
        )

    # Freeze header
    worksheet.freeze_panes = "A2"

    # Auto-filter
    worksheet.auto_filter.ref = worksheet.dimensions

    workbook.save(output_path)

    return output_path
