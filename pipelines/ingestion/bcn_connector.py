"""Conector en Python puro para BCN Ley Chile (https://www.bcn.cl/leychile)."""

from __future__ import annotations

import hashlib
import re
import urllib.request
from dataclasses import asdict, dataclass
from html.parser import HTMLParser

BCN_BASE_URL = "https://www.bcn.cl/leychile/navegar"
DEFAULT_USER_AGENT = "tributaria-Chile/0.2 (+https://github.com/tributaria-chile)"

_ARTICLE_RE = re.compile(
    r"\b(?:[Aa]rt(?:[íi]culo|\.)|ART(?:[ÍI]CULO|\.)?)\s+"
    r"(\d+(?:\s*(?:°|º))?(?:\s+(?:bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies|[A-Z]\b))?)",
)


@dataclass(frozen=True)
class BCNNormaDocument:
    """Representación estructurada de una norma parseada desde BCN Ley Chile."""

    id_norma: str
    url: str
    title: str
    text: str
    sha256: str
    articles: list[str]

    def to_dict(self) -> dict:
        """Convierte el documento a un diccionario serializable."""
        return asdict(self)


class _BCNHtmlParser(HTMLParser):
    """Parser HTML que extrae título y texto normalizado ignorando scripts y estilos."""

    _IGNORED_TAGS = frozenset({"script", "style", "noscript"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignore_depth = 0
        self._in_title = False
        self._in_h1 = False
        self._title_chunks: list[str] = []
        self._h1_chunks: list[str] = []
        self._body_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in self._IGNORED_TAGS:
            self._ignore_depth += 1
            return
        if self._ignore_depth == 0:
            if lower == "title":
                self._in_title = True
            elif lower == "h1":
                self._in_h1 = True

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self._IGNORED_TAGS:
            if self._ignore_depth > 0:
                self._ignore_depth -= 1
            return
        if lower == "title":
            self._in_title = False
        elif lower == "h1":
            self._in_h1 = False

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0 or not data:
            return
        if self._in_h1:
            self._h1_chunks.append(data)
        if self._in_title:
            self._title_chunks.append(data)
        self._body_chunks.append(data)

    @property
    def title(self) -> str:
        raw = " ".join(self._h1_chunks) if self._h1_chunks else " ".join(self._title_chunks)
        return re.sub(r"\s+", " ", raw).strip()

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._body_chunks)).strip()


def _extract_articles(text: str) -> list[str]:
    """Extrae números de artículos únicos preservando su orden de aparición."""
    seen: set[str] = set()
    articles: list[str] = []
    for match in _ARTICLE_RE.finditer(text):
        raw_num = match.group(1)
        normalized = re.sub(r"[°º]", "", raw_num)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            articles.append(normalized)
    return articles


def parse_bcn_html(html: str, id_norma: str) -> dict:
    """Parsea HTML de BCN Ley Chile y extrae título, texto, hash SHA-256 y artículos."""
    norma_id = str(id_norma).strip()
    if not norma_id:
        raise ValueError("id_norma no puede estar vacío")

    parser = _BCNHtmlParser()
    parser.feed(html or "")
    parser.close()

    normalized_text = parser.text
    sha256_hash = hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()
    articles = _extract_articles(normalized_text)
    url = f"{BCN_BASE_URL}?idNorma={norma_id}"

    doc = BCNNormaDocument(
        id_norma=norma_id,
        url=url,
        title=parser.title,
        text=normalized_text,
        sha256=sha256_hash,
        articles=articles,
    )
    return doc.to_dict()


def fetch_norma(id_norma: str, timeout: int = 20) -> dict:
    """Descarga y parsea una norma desde BCN Ley Chile por su idNorma."""
    norma_id = str(id_norma).strip()
    if not norma_id:
        raise ValueError("id_norma no puede estar vacío")

    url = f"{BCN_BASE_URL}?idNorma={norma_id}"
    req = urllib.request.Request(url, headers={"User-Agent": DEFAULT_USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw_bytes = response.read()

    try:
        html = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        html = raw_bytes.decode("latin-1", errors="replace")

    return parse_bcn_html(html=html, id_norma=norma_id)
