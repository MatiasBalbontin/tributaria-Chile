"""Conector en Python puro para catálogos del SII (Circulares, Resoluciones y Oficios)."""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from html.parser import HTMLParser

SII_BASE_URL = "https://www.sii.cl"
DEFAULT_USER_AGENT = "tributaria-Chile/0.2 (+https://github.com/tributaria-chile)"

_NUMERO_RE = re.compile(
    r"(?:Circular|Resoluci[óo]n(?:\s+Ex(?:enta)?\.?)?(?:\s+SII)?|Oficio(?:\s+Ord(?:inario)?\.?)?)"
    r"\s*(?:N[°ºo.]*\s*)?(\d+(?:-\d+)?)",
    re.IGNORECASE,
)
_GENERIC_NUM_RE = re.compile(r"\bN[°ºo.]\s*(\d+(?:-\d+)?)\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_DOC_HREF_RE = re.compile(r"\.(?:pdf|html?|aspx?)(?:$|\?)", re.IGNORECASE)


@dataclass(frozen=True)
class SIICatalogEntry:
    """Entrada normalizada del catálogo normativo del SII."""

    tipo: str
    numero: str
    year: int | None
    title: str
    summary: str
    url: str

    def to_dict(self) -> dict:
        """Convierte la entrada a un diccionario serializable."""
        return asdict(self)


class _SIICatalogParser(HTMLParser):
    """Extrae enlaces y contexto textual de filas/listas en catálogos HTML del SII."""

    _IGNORED_TAGS = frozenset({"script", "style", "noscript"})
    _BLOCK_TAGS = frozenset({"tr", "li", "p", "div"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignore_depth = 0
        self._block_stack: list[list[str]] = []
        self._pending_links_stack: list[list[tuple[str, str]]] = []
        self._current_href: str | None = None
        self._link_chunks: list[str] = []
        self.raw_links: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in self._IGNORED_TAGS:
            self._ignore_depth += 1
            return
        if self._ignore_depth > 0:
            return

        if lower in self._BLOCK_TAGS:
            self._block_stack.append([])
            self._pending_links_stack.append([])

        if lower == "a":
            attr_map = dict(attrs)
            self._current_href = (attr_map.get("href") or "").strip()
            self._link_chunks = []

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self._IGNORED_TAGS:
            if self._ignore_depth > 0:
                self._ignore_depth -= 1
            return
        if self._ignore_depth > 0:
            return

        if lower == "a" and self._current_href is not None:
            link_text = re.sub(r"\s+", " ", " ".join(self._link_chunks)).strip()
            if self._pending_links_stack:
                self._pending_links_stack[-1].append((self._current_href, link_text))
            else:
                self.raw_links.append((self._current_href, link_text, link_text))
            self._current_href = None
            self._link_chunks = []

        if lower in self._BLOCK_TAGS and self._block_stack:
            completed = self._block_stack.pop()
            pending = self._pending_links_stack.pop() if self._pending_links_stack else []
            block_text = re.sub(r"\s+", " ", " ".join(completed)).strip()
            for href, link_text in pending:
                self.raw_links.append((href, link_text, block_text))
            if self._block_stack and completed:
                self._block_stack[-1].extend(completed)

    def handle_data(self, data: str) -> None:
        if self._ignore_depth > 0 or not data:
            return
        if self._block_stack:
            self._block_stack[-1].append(data)
        if self._current_href is not None:
            self._link_chunks.append(data)


def _extract_numero(text: str, href: str) -> str:
    """Extrae el número de documento desde el texto o desde la URL."""
    for pattern in (_NUMERO_RE, _GENERIC_NUM_RE):
        match = pattern.search(text)
        if match:
            return match.group(1)
    href_match = re.search(r"(?:circu|reso|ofic)[a-z_-]*?(\d+)", href, re.IGNORECASE)
    if href_match:
        return href_match.group(1)
    return ""


def _extract_year(text: str, href: str) -> int | None:
    """Extrae el año del documento desde el texto o desde la ruta URL."""
    for source in (text, href):
        matches = _YEAR_RE.findall(source)
        if matches:
            return int(matches[-1])
    return None


def _resolve_sii_url(href: str, base_url: str = SII_BASE_URL) -> str:
    """Resuelve URLs relativas contra el dominio oficial del SII."""
    if href.startswith(("http://", "https://")):
        return href
    return urllib.parse.urljoin(base_url, href)


def parse_sii_catalog_html(
    html: str,
    tipo: str = "circular",
    base_url: str = SII_BASE_URL,
) -> list[dict]:
    """Parsea HTML de un catálogo SII y retorna registros de Circulares, Resoluciones u Oficios."""
    normalized_tipo = (tipo or "circular").strip().lower()
    parser = _SIICatalogParser()
    parser.feed(html or "")
    parser.close()

    entries: list[dict] = []
    seen: set[tuple[str, str]] = set()

    for href, link_text, block_text in parser.raw_links:
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue

        combined_text = block_text if len(block_text) > len(link_text) else link_text
        numero = _extract_numero(combined_text, href)
        is_doc_href = bool(_DOC_HREF_RE.search(href))

        if not numero and not is_doc_href:
            continue

        resolved_url = _resolve_sii_url(href, base_url=base_url)
        dedup_key = (resolved_url, numero)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        year = _extract_year(combined_text, href)
        title = link_text or combined_text
        summary = combined_text or link_text

        entry = SIICatalogEntry(
            tipo=normalized_tipo,
            numero=numero,
            year=year,
            title=title,
            summary=summary,
            url=resolved_url,
        )
        entries.append(entry.to_dict())

    return entries


def fetch_sii_catalog(url: str, tipo: str = "circular", timeout: int = 20) -> list[dict]:
    """Descarga y parsea una página índice de catálogo normativo del SII."""
    if not url or not url.startswith(("http://", "https://")):
        raise ValueError(f"URL SII inválida: {url!r}")

    req = urllib.request.Request(url, headers={"User-Agent": DEFAULT_USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw_bytes = response.read()

    try:
        html = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        html = raw_bytes.decode("latin-1", errors="replace")

    return parse_sii_catalog_html(html=html, tipo=tipo, base_url=url)
