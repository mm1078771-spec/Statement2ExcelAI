from fastapi import FastAPI, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from bank_detector import detect_bank
from canara_parser_v6_backend import parse_canara_pdf
from parser import parse_sbi_pdf
from excel_export import transactions_to_excel

import tempfile
import os
import uuid


app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {
        "message": "Statement2Excel AI Backend Running"
    }


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):

    temp_pdf = None
    output_excel = None

    try:

        # -------------------------------------------------
        # SAVE UPLOADED PDF
        # -------------------------------------------------

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=".pdf"
        ) as temp:

            temp.write(await file.read())
            temp_pdf = temp.name

        # -------------------------------------------------
        # DETECT BANK
        # -------------------------------------------------

        import pdfplumber

        text = ""

        with pdfplumber.open(temp_pdf) as pdf:

            total_pages = len(pdf.pages)

            for page in pdf.pages:

                page_text = page.extract_text()

                if page_text:
                    text += page_text + "\n"

        bank = detect_bank(text)

        # -------------------------------------------------
        # PARSE TRANSACTIONS
        # -------------------------------------------------

        if bank == "CANARA":

            transactions = parse_canara_pdf(temp_pdf)

        elif bank == "SBI":

            transactions = parse_sbi_pdf(temp_pdf)

        else:

            return {
                "filename": file.filename,
                "bank": bank,
                "pages": total_pages,
                "transactions_found": 0,
                "message": "This bank is not supported yet."
            }

        # -------------------------------------------------
        # CREATE EXCEL
        # -------------------------------------------------

        output_filename = (
            f"Statement2Excel_{uuid.uuid4().hex}.xlsx"
        )

        output_excel = os.path.join(
            tempfile.gettempdir(),
            output_filename
        )

        transactions_to_excel(
            transactions,
            output_excel
        )

        # -------------------------------------------------
        # RETURN EXCEL FILE
        # -------------------------------------------------

        return FileResponse(
            path=output_excel,
            filename="Statement2Excel.xlsx",
            media_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            )
        )

    finally:

        # Delete uploaded temporary PDF
        if temp_pdf and os.path.exists(temp_pdf):
            os.remove(temp_pdf)
