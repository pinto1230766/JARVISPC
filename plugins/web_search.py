"""Plugin Jarvis : recherche web (DuckDuckGo HTML par conteneur) et lecture sécurisée anti-SSRF (stdlib)."""

import html
from html.parser import HTMLParser
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any
import httpx

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
MAX_FETCH_BYTES = 2 * 1024 * 1024  # 2 Mo max
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")

_ALLOWED_CONTENT_TYPE_PREFIXES = ("text/",)
_ALLOWED_CONTENT_TYPES = {
    "application/json",
    "application/xml",
    "application/xhtml+xml",
    "application/ld+json",
    "application/rss+xml",
    "application/atom+xml",
}

_CAPTCHA_MARKERS = (
    "anomaly-modal",
    "bots use duckduckgo",
    "please complete the following challenge",
    "g-recaptcha",
    "h-captcha",
    "cf-turnstile",
    "verify you are human",
    "unusual traffic",
)


def _strip_html(raw_html: str) -> str:
    no_script = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", no_script)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if (
        ip_obj.is_loopback
        or ip_obj.is_private
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_NET:
        return True
    if isinstance(ip_obj, ipaddress.IPv6Address):
        mapped = getattr(ip_obj, "ipv4_mapped", None)
        if mapped is not None and _is_forbidden_ip(mapped):
            return True
    return False


def _validate_url_ssrf(url: str) -> tuple[bool, str]:
    """Valide schéma, port, résolution DNS et bloque toute IP privée/loopback/link-local/multicast/réservée."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception as exc:
        return False, f"URL invalide : {exc}"

    if parsed.scheme not in ("http", "https"):
        return False, "L'URL doit commencer par http:// ou https://."
    hostname = (parsed.hostname or "").strip()
    if not hostname:
        return False, "Nom d'hôte manquant dans l'URL."
    if parsed.username or parsed.password:
        return False, "Les identifiants intégrés dans l'URL sont interdits."
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return False, "Port invalide dans l'URL."

    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        return False, f"Résolution DNS impossible pour '{hostname}' : {exc}"
    except Exception as exc:
        return False, f"Erreur DNS pour '{hostname}' : {exc}"

    if not addr_infos:
        return False, f"Aucune adresse IP résolue pour '{hostname}'."

    for info in addr_infos:
        ip_str = str(info[4][0]).split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            return False, f"Adresse IP résolue invalide : {ip_str}"
        if _is_forbidden_ip(ip_obj):
            return False, f"Accès SSRF bloqué : l'hôte '{hostname}' résout vers une IP non publique ({ip_obj})."

    return True, ""


def _resolve_public_addresses(url: str) -> tuple[list[tuple[int, str]], str]:
    """Retourne les adresses déjà contrôlées, utilisées telles quelles à la connexion."""
    ok, err = _validate_url_ssrf(url)
    if not ok:
        return [], err
    parsed = urllib.parse.urlparse(url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
    except Exception as exc:
        return [], f"Résolution DNS impossible : {exc}"
    result: list[tuple[int, str]] = []
    for family, _type, _proto, _canon, sockaddr in infos:
        address = str(sockaddr[0]).split("%", 1)[0]
        ip_obj = ipaddress.ip_address(address)
        if _is_forbidden_ip(ip_obj):
            return [], f"Accès SSRF bloqué : adresse non publique ({ip_obj})."
        pair = (family, address)
        if pair not in result:
            result.append(pair)
    return result, ""


class _PinnedAddressBackend:
    """Backend httpcore qui connecte uniquement aux IP validées pour cet hôte."""

    def __init__(self, origin_host: str, addresses: list[tuple[int, str]]) -> None:
        self.origin_host = origin_host
        self.addresses = addresses
        self._next = 0

    def connect_tcp(self, host: str, port: int, timeout: Any = None, local_address: Any = None, socket_options: Any = None):
        if host != self.origin_host or not self.addresses:
            raise OSError("Hôte inattendu ou adresse validée absente.")
        family, address = self.addresses[self._next % len(self.addresses)]
        self._next += 1
        sock = socket.socket(family, socket.SOCK_STREAM)
        if timeout is not None:
            sock.settimeout(timeout)
        if socket_options:
            for level, optname, value in socket_options:
                sock.setsockopt(level, optname, value)
        try:
            sock.connect((address, port))
            return sock
        except Exception:
            sock.close()
            raise


def _fetch_pinned(url: str, headers: dict[str, str], timeout: float, limit: int) -> tuple[int, str, bytes]:
    parsed = urllib.parse.urlparse(url)
    addresses, err = _resolve_public_addresses(url)
    if not addresses:
        raise ValueError(err or "Hôte public sans adresses utilisables.")
    transport = httpx.HTTPTransport(verify=True, retries=0, trust_env=False,
                                    socket_options=None)
    # httpx transporte le nom d'hôte original pour Host et TLS ; seul le socket
    # TCP est redirigé vers l'adresse IP qui vient d'être validée.
    transport._pool._network_backend = _PinnedAddressBackend(parsed.hostname or "", addresses)
    with httpx.Client(transport=transport, follow_redirects=False, trust_env=False, timeout=timeout) as client:
        with client.stream("GET", url, headers=headers) as response:
            if response.is_redirect:
                location = response.headers.get("location", "")
                next_url = urllib.parse.urljoin(url, location)
                raise _SafeRedirect(next_url)
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > limit:
                    break
            return response.status_code, str(response.headers.get("content-type", "")), bytes(body[:limit])


class _SafeRedirect(Exception):
    def __init__(self, url: str) -> None:
        self.url = url


def _safe_get(url: str, headers: dict[str, str], timeout: float, limit: int, max_redirects: int = 5):
    current = url
    for _ in range(max_redirects + 1):
        try:
            return _fetch_pinned(current, headers, timeout, limit)
        except _SafeRedirect as redirect:
            current = redirect.url
    raise ValueError("Trop de redirections HTTP.")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Vérifie chaque redirection HTTP contre les règles SSRF avant de la suivre."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        ok, err = _validate_url_ssrf(newurl)
        if not ok:
            raise urllib.error.URLError(err)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _is_allowed_content_type(content_type: str) -> bool:
    ctype = (content_type or "").split(";", 1)[0].strip().lower()
    if not ctype:
        return True
    if ctype.startswith(_ALLOWED_CONTENT_TYPE_PREFIXES):
        return True
    if ctype in _ALLOWED_CONTENT_TYPES:
        return True
    if ctype.startswith("application/") and (ctype.endswith("+json") or ctype.endswith("+xml")):
        return True
    return False


def _clean_ddg_href(href: str) -> str:
    m_uddg = re.search(r"[?&]uddg=([^&]+)", href)
    if m_uddg:
        return urllib.parse.unquote(m_uddg.group(1))
    if href.startswith("//"):
        return "https:" + href
    return href


class _DuckDuckGoHTMLParser(HTMLParser):
    """Parse les résultats DuckDuckGo HTML conteneur par conteneur (zéro décalage lien/snippet)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict[str, str]] = []
        self._in_result = False
        self._result_depth = 0
        self._cur: dict[str, str] | None = None
        self._capture_target: str | None = None
        self._capture_depth = 0
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: (v or "") for k, v in attrs}
        classes = set(attr_map.get("class", "").split())

        if tag == "div" and not self._in_result:
            if "result" in classes and "result--ad" not in classes and "results" not in classes:
                self._in_result = True
                self._result_depth = 1
                self._cur = {"title": "", "url": "", "snippet": ""}
                return

        if not self._in_result or self._cur is None:
            return

        if tag == "div":
            self._result_depth += 1

        if self._capture_target is not None:
            self._capture_depth += 1
            return

        if tag == "a" and "result__a" in classes and not self._cur["url"]:
            self._cur["url"] = _clean_ddg_href(attr_map.get("href", "").strip())
            self._capture_target = "title"
            self._capture_depth = 1
            self._buf = []
        elif "result__snippet" in classes and not self._cur["snippet"]:
            self._capture_target = "snippet"
            self._capture_depth = 1
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._capture_target is not None:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if not self._in_result or self._cur is None:
            return

        if self._capture_target is not None:
            self._capture_depth -= 1
            if self._capture_depth <= 0:
                text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
                self._cur[self._capture_target] = text
                self._capture_target = None
                self._capture_depth = 0
                self._buf = []

        if tag == "div":
            self._result_depth -= 1
            if self._result_depth <= 0:
                if self._cur["title"] or self._cur["url"]:
                    self.results.append(self._cur)
                self._in_result = False
                self._result_depth = 0
                self._cur = None


def _detect_ddg_captcha(status_code: int, body: str) -> bool:
    if status_code in (202, 403, 429, 503):
        return True
    low = (body or "").lower()
    return any(marker in low for marker in _CAPTCHA_MARKERS)


def _web_search(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    try:
        max_results = max(1, min(int(args.get("max_results", 5)), 10))
    except (ValueError, TypeError):
        max_results = 5
    if not query:
        return {"ok": False, "error": "Paramètre 'query' requis."}

    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(query)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            status_code = getattr(resp, "status", 200) or 200
            page = resp.read(MAX_FETCH_BYTES).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read(65536).decode("utf-8", errors="replace") if exc.fp else ""
        if _detect_ddg_captcha(exc.code, body):
            return {
                "ok": False,
                "captcha_detected": True,
                "error": f"Recherche bloquée par un contrôle anti-bot / CAPTCHA DuckDuckGo (HTTP {exc.code}).",
            }
        return {"ok": False, "error": f"Recherche web impossible (HTTP {exc.code}) : {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "error": f"Recherche web impossible : {exc}"}

    if _detect_ddg_captcha(status_code, page):
        return {
            "ok": False,
            "captcha_detected": True,
            "error": "Recherche bloquée par un contrôle anti-bot / CAPTCHA DuckDuckGo.",
        }

    parser = _DuckDuckGoHTMLParser()
    parser.feed(page)
    parser.close()

    results = parser.results[:max_results]
    return {"ok": True, "query": query, "count": len(results), "results": results}


def _fetch_url(args: dict[str, Any]) -> dict[str, Any]:
    url = str(args.get("url", "")).strip()
    try:
        max_chars = max(100, min(int(args.get("max_chars", 5000)), 12000))
    except (ValueError, TypeError):
        max_chars = 5000

    ok_ssrf, err_ssrf = _validate_url_ssrf(url)
    if not ok_ssrf:
        return {"ok": False, "error": err_ssrf}

    try:
        _status, ctype, raw_bytes = _safe_get(url, {"User-Agent": USER_AGENT}, 15, MAX_FETCH_BYTES + 1)
        if not _is_allowed_content_type(ctype):
            return {"ok": False, "error": f"Content-Type non supporté ({ctype}). Seuls texte/html/json/xml sont acceptés."}
        byte_truncated = len(raw_bytes) > MAX_FETCH_BYTES
        raw = raw_bytes[:MAX_FETCH_BYTES].decode("utf-8", errors="replace")
    except Exception as exc:
        return {"ok": False, "error": f"Téléchargement impossible : {exc}"}

    clean = _strip_html(raw)
    return {
        "ok": True,
        "url": url,
        "content_type": ctype,
        "byte_truncated": byte_truncated,
        "truncated": byte_truncated or len(clean) > max_chars,
        "content": clean[:max_chars],
    }


_RSS_FEEDS: dict[str, tuple[str, str]] = {
    "general": ("Franceinfo - À la une", "https://www.francetvinfo.fr/titres.rss"),
    "france": ("Franceinfo - À la une", "https://www.francetvinfo.fr/titres.rss"),
    "lemonde": ("Le Monde - À la une", "https://www.lemonde.fr/rss/une.xml"),
    "monde": ("Le Monde - International", "https://www.lemonde.fr/international/rss_full.xml"),
    "tech": ("Franceinfo - Tech & Internet", "https://www.francetvinfo.fr/internet.rss"),
    "sport": ("Franceinfo - Sports", "https://www.francetvinfo.fr/sports.rss"),
}


def _normalize_news_topic(raw_topic: str) -> str:
    t = re.sub(r"\s+", " ", (raw_topic or "").strip().lower())
    t = (
        t.replace("é", "e")
        .replace("è", "e")
        .replace("ê", "e")
        .replace("à", "a")
        .replace("û", "u")
    )
    if not t or t in {"general", "generale", "news", "actu", "actus", "actualite", "actualites", "une", "aujourd'hui", "aujourdhui"}:
        return "general"
    if t in {"france", "fr", "national"}:
        return "france"
    if "lemonde" in t or "le monde" in t:
        return "lemonde"
    if any(k in t for k in ("monde", "international", "etranger", "world")):
        return "monde"
    if any(k in t for k in ("tech", "internet", "numerique", "ia", "informatique")):
        return "tech"
    if any(k in t for k in ("sport", "foot", "rugby", "f1", "tennis")):
        return "sport"
    return "general"


def _parse_rss_items(xml_text: str, limit: int) -> list[dict[str, str]]:
    if re.search(r"<!(?:DOCTYPE|ENTITY)\b", xml_text[:4096], flags=re.IGNORECASE):
        raise ValueError("Déclaration DTD/ENTITY XML non autorisée dans le flux RSS.")
    root = ET.fromstring(xml_text)

    items: list[dict[str, str]] = []
    # Support RSS 2.0 (<channel><item>) et Atom (<entry>)
    rss_nodes = root.findall(".//item")
    if rss_nodes:
        for node in rss_nodes[:limit]:
            title = _strip_html(node.findtext("title") or "")
            desc = _strip_html(node.findtext("description") or "")
            pub = (node.findtext("pubDate") or "").strip()
            link = (node.findtext("link") or "").strip()
            if title:
                items.append(
                    {
                        "title": title,
                        "summary": desc[:320],
                        "published": pub,
                        "link": link,
                    }
                )
        return items

    atom_ns = {"atom": "http://www.w3.org/2005/Atom"}
    atom_nodes = root.findall(".//atom:entry", atom_ns) or root.findall(".//entry")
    for node in atom_nodes[:limit]:
        title_el = node.find("atom:title", atom_ns) or node.find("title")
        sum_el = node.find("atom:summary", atom_ns) or node.find("summary") or node.find("atom:content", atom_ns) or node.find("content")
        pub_el = node.find("atom:updated", atom_ns) or node.find("updated") or node.find("atom:published", atom_ns) or node.find("published")
        link_el = node.find("atom:link", atom_ns) or node.find("link")
        title = _strip_html(title_el.text if title_el is not None and title_el.text else "")
        summary = _strip_html(sum_el.text if sum_el is not None and sum_el.text else "")
        pub = (pub_el.text.strip() if pub_el is not None and pub_el.text else "")
        link = (link_el.attrib.get("href", "").strip() if link_el is not None else "")
        if title:
            items.append(
                {
                    "title": title,
                    "summary": summary[:320],
                    "published": pub,
                    "link": link,
                }
            )
    return items


def _get_news(args: dict[str, Any]) -> dict[str, Any]:
    topic_key = _normalize_news_topic(str(args.get("topic") or "general"))
    source_name, feed_url = _RSS_FEEDS[topic_key]
    raw_limit = args.get("limit", args.get("max_results", 6))
    try:
        limit = max(1, min(int(raw_limit), 15))
    except (ValueError, TypeError):
        limit = 6

    ok_ssrf, err_ssrf = _validate_url_ssrf(feed_url)
    if not ok_ssrf:
        return {"ok": False, "error": err_ssrf}

    try:
        _status, ctype, raw_bytes = _safe_get(
            feed_url,
            {
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.8",
            }, 12, MAX_FETCH_BYTES,
        )
        if ctype and not _is_allowed_content_type(ctype):
            return {"ok": False, "error": f"Type de flux RSS non supporté ({ctype})."}
        raw_xml = raw_bytes.decode("utf-8", errors="replace")
    except Exception as exc:
        return {"ok": False, "topic": topic_key, "source": source_name, "error": f"Impossible de lire le flux RSS : {exc}"}

    try:
        items = _parse_rss_items(raw_xml, limit=limit)
    except Exception as exc:
        return {"ok": False, "topic": topic_key, "source": source_name, "error": f"Flux RSS invalide : {exc}"}

    return {
        "ok": True,
        "topic": topic_key,
        "source": source_name,
        "feed_url": feed_url,
        "count": len(items),
        "items": items,
    }


TOOLS = [
    {
        "name": "web_search",
        "description": "Effectue une recherche sur Internet (DuckDuckGo) pour trouver des informations récentes ou externes au PC.",
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Requête de recherche web."},
                "max_results": {"type": "integer", "description": "Nombre de résultats (défaut 5)."},
            },
            "required": ["query"],
        },
        "execute": _web_search,
    },
    {
        "name": "fetch_url",
        "description": "Télécharge une page web publique (protection anti-SSRF, max 2 Mo, texte/html/json/xml) et retourne son contenu propre.",
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL publique complète (https://...)."},
                "max_chars": {"type": "integer", "description": "Nombre max de caractères (défaut 5000)."},
            },
            "required": ["url"],
        },
        "execute": _fetch_url,
    },
    {
        "name": "get_news",
        "description": (
            "Lit les derniers titres et résumés d'actualité en temps réel via les flux RSS officiels "
            "(Franceinfo / Le Monde). À utiliser en priorité quand Francis demande les news, les infos ou l'actualité du jour."
        ),
        "requires_web": True,
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "description": "Catégorie souhaitée : 'general' (ou 'france'), 'lemonde', 'monde', 'tech', 'sport'.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Nombre de titres à retourner (défaut 6, max 15).",
                },
            },
            "required": [],
        },
        "execute": _get_news,
    },
]

