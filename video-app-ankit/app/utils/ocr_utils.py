"""Payment-screenshot OCR helpers — UTR/amount extraction & matching.

pytesseract + Pillow se screenshot text nikalte hain, phir us text se UTR
candidates aur amounts parse karte hain. Text parsing/matching pure functions
hain (bina tesseract ke bhi test ho sakti hain).

NOTE: Tesseract binary system pe install hona chahiye:
    Ubuntu/Debian: sudo apt install tesseract-ocr
    macOS:         brew install tesseract
"""
import io
import re
from typing import List, Optional, Sequence, Tuple

from PIL import Image, ImageOps

try:
    import pytesseract
    from pytesseract import TesseractNotFoundError
except ImportError:  # pragma: no cover — dependency missing
    pytesseract = None

    class TesseractNotFoundError(Exception):
        pass


class OCRUnavailableError(Exception):
    """Tesseract binary ya pytesseract package available nahi hai."""


# OCR noise me confuse hone wale characters → digits.
# Ye mapping SIRF digit-like candidates pe lagti hai (spec ke hisaab se).
_CONFUSION_MAP = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"})

# Typed UTR aur OCR candidate ke beech kitni Levenshtein mismatch ko
# OCR noise maan ke allow karein (sirf digit-only case me).
OCR_UTR_MAX_DISTANCE = 1

# UPI UTR aam taur par 12 digits; kuch apps 12-22 alphanumeric ref dete hain.
_UTR_MIN_LEN = 12
_UTR_MAX_LEN = 22

# Labels jinke baad UTR/transaction ID aata hai
_UTR_LABELS = (
    "utr",
    "upi ref no",
    "upi ref number",
    "upi reference",
    "upi ref",
    "transaction id",
    "transaction ref",
    "txn id",
    "txn ref",
    "reference no",
    "reference number",
    "ref no",
)

# Standalone 12-digit numbers (plain UTR)
_PLAIN_NUMBER_RE = re.compile(r"\b\d{12}\b")
# Grouped numbers: 1234 5678 9012 / 1234-5678-9012 (2-5 groups)
_GROUPED_NUMBER_RE = re.compile(r"\b\d{3,4}(?:[\s\-]\d{3,4}){2,5}\b")
# Label ke baad ka ID token (dashes allowed — normalize me hattenge)
_LABEL_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]{10,30}")
# Amount patterns: ₹199 / Rs 1,234.50 / INR: 199
_AMOUNT_RE = re.compile(
    r"(?:₹|rs\.?|inr)[\s.:]*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.IGNORECASE
)


def normalize_utr(raw: str) -> str:
    """UTR normalize: trim, spaces/dashes hatao, uppercase."""
    return re.sub(r"[\s\-]", "", (raw or "").strip()).upper()


def _normalize_candidate(raw: str) -> Optional[str]:
    """OCR se aaya candidate clean karo.

    - spaces/dashes hatao, 12-22 alnum hona chahiye
    - digit-like candidates (digits + O/o/I/l confusion) ko digits me convert
      karo — sirf tabhi jab result poori tarah digits ho
    """
    cleaned = re.sub(r"[\s\-]", "", (raw or "").strip())
    if not (_UTR_MIN_LEN <= len(cleaned) <= _UTR_MAX_LEN):
        return None
    if not cleaned.isalnum():
        return None
    if all(ch.isdigit() or ch in "OoIl" for ch in cleaned):
        translated = cleaned.translate(_CONFUSION_MAP)
        if translated.isdigit():
            return translated
    return cleaned.upper()


def parse_utr_candidates(text: str) -> List[str]:
    """OCR text se UTR candidates nikalo (order preserved, deduped).

    Sources:
    1. standalone 12-digit numbers
    2. grouped numbers (1234 5678 9012 jaise)
    3. labels ke baad wale IDs ("UTR", "UPI Ref No", "Transaction ID", ...)
    """
    if not text:
        return []
    found: List[str] = []

    def _add(raw: str) -> None:
        cand = _normalize_candidate(raw)
        if cand and cand not in found:
            found.append(cand)

    for m in _PLAIN_NUMBER_RE.finditer(text):
        _add(m.group(0))

    for m in _GROUPED_NUMBER_RE.finditer(text):
        _add(m.group(0))

    for label in _UTR_LABELS:
        for m in re.finditer(re.escape(label) + r"\s*[:\-]?\s*", text, re.IGNORECASE):
            window = text[m.end(): m.end() + 80]
            for gm in _GROUPED_NUMBER_RE.finditer(window):
                _add(gm.group(0))
            for tm in _LABEL_ID_RE.finditer(window):
                _add(tm.group(0))

    return found


def parse_amounts(text: str) -> List[float]:
    """OCR text se ₹/Rs/INR amounts nikalo (deduped floats)."""
    if not text:
        return []
    out: List[float] = []
    for m in _AMOUNT_RE.finditer(text):
        try:
            val = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if val > 0 and val not in out:
            out.append(val)
    return out


def _levenshtein(a: str, b: str) -> int:
    """Classic edit distance."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def match_utr(typed: str, candidates: Sequence[str]) -> bool:
    """Typed UTR candidates me hona chahiye.

    - exact match (normalize ke baad) — always OK
    - digit-only case me Levenshtein <= OCR_UTR_MAX_DISTANCE ko OCR noise
      maan ke allow
    """
    t = normalize_utr(typed)
    if not t:
        return False
    for c in candidates:
        if c == t:
            return True
        if t.isdigit() and c.isdigit() and _levenshtein(t, c) <= OCR_UTR_MAX_DISTANCE:
            return True
    return False


def _preprocess_variants(img: Image.Image) -> List[Image.Image]:
    """OCR ke liye image variants: grayscale → upscale 2x → autocontrast → threshold."""
    gray = img.convert("L")
    upscaled = gray.resize((gray.width * 2, gray.height * 2), Image.LANCZOS)
    auto = ImageOps.autocontrast(upscaled)
    return [auto, auto.point(lambda p: 255 if p > 140 else 0)]


def ocr_image_text(image_bytes: bytes) -> str:
    """Screenshot se OCR text nikalo (2 preprocess variants x 2 psm modes).

    Blocking hai — caller ise thread me chalaye (asyncio.to_thread).
    Raises:
        OCRUnavailableError — tesseract/pytesseract available nahi
        ValueError — image corrupt/unsupported
    """
    if pytesseract is None:
        raise OCRUnavailableError(
            "pytesseract package install nahi hai — pip install pytesseract"
        )

    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.load()
    except Exception as e:
        raise ValueError(f"Screenshot valid image nahi hai: {e}")

    texts: List[str] = []
    for variant in _preprocess_variants(img):
        for psm in (6, 11):  # 6 = uniform block, 11 = sparse text
            try:
                texts.append(pytesseract.image_to_string(variant, config=f"--psm {psm}"))
            except TesseractNotFoundError:
                raise OCRUnavailableError(
                    "Tesseract binary nahi mili — system pe tesseract-ocr install karo "
                    "(Ubuntu: apt install tesseract-ocr / macOS: brew install tesseract)"
                )
    return "\n".join(texts)


def extract_utr_candidates(image_bytes: bytes) -> List[str]:
    """Screenshot se UTR candidates nikalo (spec helper)."""
    return parse_utr_candidates(ocr_image_text(image_bytes))


def analyze_payment_screenshot(image_bytes: bytes) -> Tuple[List[str], List[float]]:
    """Ek OCR pass me UTR candidates + amounts nikalo (router isi ko use karta hai)."""
    text = ocr_image_text(image_bytes)
    return parse_utr_candidates(text), parse_amounts(text)
