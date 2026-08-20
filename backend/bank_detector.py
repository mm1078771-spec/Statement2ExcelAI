def detect_bank(text: str):
    """
    Detect the bank name from the extracted PDF text.
    Returns the bank name as a string.
    """

    text = text.upper()

    if "CANARA BANK" in text:
        return "CANARA"

    if "STATE BANK OF INDIA" in text or "SBI" in text:
        return "SBI"

    if "UNION BANK OF INDIA" in text or "UNION BANK" in text:
        return "UNION"

    if "HDFC BANK" in text:
        return "HDFC"

    if "ICICI BANK" in text:
        return "ICICI"

    return "UNKNOWN"