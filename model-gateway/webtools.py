"""Constrained public-web research for Spring (manual /web and /oku commands).

Security model:
* Only http/https, no credentials in URLs, default ports only (80/443).
* Every DNS answer is checked; any non-public address (loopback, private, link-local,
  CGNAT/Tailscale 100.64/10, multicast, reserved, metadata, IPv6 ULA/link-local,
  IPv4-mapped) rejects the whole host. The connection is pinned to the vetted IP
  (TLS SNI + certificate check still use the hostname), so DNS cannot be re-resolved
  between check and connect.
* Redirects are followed manually (max 3), each hop re-validated.
* Byte/time/content-type limits; no cookies, no auth, no JavaScript execution.
* Fetched text is untrusted data. It is only shown to the model as quoted context.
"""
import asyncio, html, ipaddress, json, re, socket, time
from urllib.parse import urlsplit, urlunsplit, quote, urlencode
import httpx

UA = 'SpringAI-SiteFactory/2.5 (local single-user research; +https://github.com/)'
MAX_BYTES = 1_500_000
MAX_TEXT = 8000
TIMEOUT = 12
MAX_REDIRECTS = 3
TEXT_TYPES = ('text/html', 'text/plain', 'application/xhtml+xml', 'application/json')
_CGNAT = ipaddress.ip_network('100.64.0.0/10')
_last_call: dict = {}
MIN_INTERVAL = {'api.github.com': 6.5, 'api.duckduckgo.com': 1.0, 'wikipedia': 0.5}


class WebError(Exception):
    pass


def ip_is_public(ip):
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.version == 4 and ip in _CGNAT:
        return False
    return ip.is_global and not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                                 or ip.is_reserved or ip.is_unspecified)


def check_url(url):
    if not isinstance(url, str) or len(url) > 2048:
        raise WebError('URL geçersiz veya çok uzun')
    p = urlsplit(url.strip())
    if p.scheme not in ('http', 'https'):
        raise WebError('Yalnız http/https adreslerine izin var')
    if p.username or p.password or '@' in p.netloc:
        raise WebError('URL içinde kullanıcı adı/şifre olamaz')
    host = (p.hostname or '').rstrip('.').lower()
    if not host or host == 'localhost' or host.endswith(('.localhost', '.local', '.internal', '.ts.net', '.lan', '.home.arpa')) or '.' not in host:
        raise WebError('Bu host engellendi')
    try:
        port = p.port
    except ValueError:
        raise WebError('Port geçersiz')
    if port not in (None, 80, 443):
        raise WebError('Yalnız standart portlar (80/443)')
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None and not ip_is_public(literal):
        raise WebError('Özel/yerel IP adresi engellendi')
    return p, host


def resolve_public(host, port, resolver=socket.getaddrinfo):
    try:
        infos = resolver(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise WebError('DNS çözümlenemedi')
    addrs = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split('%')[0])
        if not ip_is_public(ip):
            raise WebError('Host yerel/özel bir adrese çözülüyor; engellendi')
        addrs.append(ip)
    if not addrs:
        raise WebError('DNS cevabı boş')
    return addrs[0]


async def _throttle(host):
    key = 'wikipedia' if host.endswith('wikipedia.org') else host
    gap = MIN_INTERVAL.get(key)
    if gap:
        wait = _last_call.get(key, 0) + gap - time.monotonic()
        if wait > 0:
            await asyncio.sleep(min(wait, gap))
        _last_call[key] = time.monotonic()


async def safe_get(url, accept='text/html,application/json;q=0.9,*/*;q=0.1', types=TEXT_TYPES,
                   max_bytes=MAX_BYTES, resolver=socket.getaddrinfo, transport=None):
    """Return (final_url, content_type, bytes)."""
    for hop in range(MAX_REDIRECTS + 1):
        p, host = check_url(url)
        port = p.port or (443 if p.scheme == 'https' else 80)
        ip = await asyncio.to_thread(resolve_public, host, port, resolver)
        await _throttle(host)
        ip_host = f'[{ip}]' if ip.version == 6 else str(ip)
        pinned = urlunsplit((p.scheme, f'{ip_host}:{port}', p.path or '/', p.query, ''))
        headers = {'Host': host if p.port in (None, 80, 443) else f'{host}:{p.port}', 'User-Agent': UA,
                   'Accept': accept, 'Accept-Encoding': 'gzip, deflate'}
        ext = {'sni_hostname': host} if p.scheme == 'https' else {}
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False, transport=transport,
                                     trust_env=False, cookies=None) as client:
            req = client.build_request('GET', pinned, headers=headers, extensions=ext)
            r = await client.send(req, stream=True)
            try:
                if r.status_code in (301, 302, 303, 307, 308):
                    loc = r.headers.get('location')
                    if not loc:
                        raise WebError('Yönlendirme adresi yok')
                    url = str(httpx.URL(urlunsplit((p.scheme, p.netloc, p.path or '/', p.query, ''))).join(loc))
                    continue
                if r.status_code >= 400:
                    raise WebError(f'HTTP {r.status_code}')
                ctype = r.headers.get('content-type', '').split(';')[0].strip().lower()
                if not any(ctype == t for t in types):
                    raise WebError(f'İçerik türü desteklenmiyor: {ctype or "bilinmiyor"}')
                declared = r.headers.get('content-length')
                if declared and declared.isdigit() and int(declared) > max_bytes:
                    raise WebError('İçerik çok büyük')
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf += chunk
                    if len(buf) > max_bytes:
                        raise WebError('İçerik çok büyük')
                return urlunsplit((p.scheme, p.netloc, p.path, p.query, '')), ctype, bytes(buf)
            finally:
                await r.aclose()
    raise WebError('Çok fazla yönlendirme')


def html_to_text(raw):
    s = re.sub(r'(?is)<(script|style|noscript|svg|template|iframe)[^>]*>.*?</\1>', ' ', raw)
    title = re.search(r'(?is)<title[^>]*>(.*?)</title>', s)
    s = re.sub(r'(?is)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|article)>', '\n', s)
    s = re.sub(r'(?s)<[^>]+>', ' ', s)
    s = html.unescape(s)
    s = re.sub(r'[ \t\r\f\v]+', ' ', s)
    s = re.sub(r'\n\s*\n+', '\n', s).strip()
    return (html.unescape(title.group(1)).strip()[:200] if title else ''), s


async def read_page(url, **kw):
    final, ctype, body = await safe_get(url, **kw)
    text = body.decode('utf-8', errors='replace')
    title, plain = html_to_text(text) if 'html' in ctype else ('', text)
    return {'url': final, 'title': title, 'text': plain[:MAX_TEXT], 'truncated': len(plain) > MAX_TEXT}


# ---- sources (documented public APIs, no keys) ----
async def _json(url):
    _, _, body = await safe_get(url, accept='application/json', types=('application/json', 'application/x-javascript', 'text/javascript'))
    return json.loads(body.decode('utf-8', errors='replace'))


async def src_duckduckgo(q, n):
    # DuckDuckGo Instant Answer API: topic summaries/related topics only, NOT full web search.
    js = await _json('https://api.duckduckgo.com/?' + urlencode({'q': q, 'format': 'json', 'no_html': 1, 'skip_disambig': 1, 't': 'spring-ai-sitefactory'}))
    out = []
    if js.get('AbstractURL') and js.get('AbstractText'):
        out.append({'title': js.get('Heading') or q, 'url': js['AbstractURL'], 'snippet': js['AbstractText'][:400]})
    if js.get('OfficialWebsite'):
        out.append({'title': (js.get('Heading') or q) + ' (resmî site)', 'url': js['OfficialWebsite'], 'snippet': ''})
    for r in js.get('Results') or []:
        if r.get('FirstURL'):
            out.append({'title': re.sub('<[^>]+>', '', r.get('Text', ''))[:160], 'url': r['FirstURL'], 'snippet': r.get('Text', '')[:300]})
    for r in js.get('RelatedTopics') or []:
        for t in (r.get('Topics') or [r]):
            if t.get('FirstURL'):
                out.append({'title': t.get('Text', '')[:160], 'url': t['FirstURL'], 'snippet': t.get('Text', '')[:300]})
    return out[:n]


async def src_wikipedia(q, n, lang):
    js = await _json(f'https://{lang}.wikipedia.org/w/api.php?' + urlencode({'action': 'query', 'list': 'search', 'srsearch': q, 'format': 'json', 'srlimit': n, 'utf8': 1}))
    return [{'title': r['title'], 'url': f'https://{lang}.wikipedia.org/wiki/' + quote(r['title'].replace(' ', '_')),
             'snippet': html.unescape(re.sub('<[^>]+>', '', r.get('snippet', '')))[:300]} for r in js.get('query', {}).get('search', [])]


async def src_github(q, n):
    # GitHub REST search, unauthenticated (documented limit: 10 requests/minute).
    js = await _json('https://api.github.com/search/repositories?' + urlencode({'q': q, 'per_page': n, 'sort': 'stars'}))
    return [{'title': r['full_name'] + (f" ★{r.get('stargazers_count')}" if r.get('stargazers_count') is not None else ''),
             'url': r['html_url'], 'snippet': (r.get('description') or '')[:300],
             'license': (r.get('license') or {}).get('spdx_id')} for r in js.get('items', [])]


SOURCES = {'duckduckgo': 'DuckDuckGo Instant Answer (tam web araması değil)', 'wikipedia-tr': 'Wikipedia (tr)',
           'wikipedia-en': 'Wikipedia (en)', 'github': 'GitHub depo araması (kimliksiz)'}


async def research(query, per_source=4, domain_suffix=None):
    tasks = {'duckduckgo': src_duckduckgo(query, per_source), 'wikipedia-tr': src_wikipedia(query, per_source, 'tr'),
             'wikipedia-en': src_wikipedia(query, per_source, 'en'), 'github': src_github(query, per_source)}
    results, status, seen = [], {}, set()
    done = await asyncio.gather(*tasks.values(), return_exceptions=True)
    for name, res in zip(tasks, done):
        if isinstance(res, Exception):
            status[name] = f'hata: {str(res)[:120]}'
            continue
        kept = 0
        for r in res:
            try:
                check_url(r['url'])
            except WebError:
                continue
            host = (urlsplit(r['url']).hostname or '').lower()
            d = (domain_suffix or '').strip('.').lower()
            if d and not (host == d or host.endswith('.' + d)):
                continue
            key = r['url'].rstrip('/').lower()
            if key in seen:
                continue
            seen.add(key); r['source'] = name; results.append(r); kept += 1
        status[name] = f'{kept} sonuç'
    return results[:16], status


COMMAND_RE = re.compile(r'^\s*/(web|ara|oku|read)\s+(.+)$', re.S | re.I)


def parse_command(text):
    m = COMMAND_RE.match(text or '')
    if not m:
        return None
    verb, rest = m.group(1).lower(), m.group(2).strip()
    if verb in ('oku', 'read'):
        url, _, question = rest.partition(' ')
        return {'kind': 'read', 'url': url.strip(), 'question': question.strip()}
    domain = None
    dm = re.search(r'(?:^|\s)site:(\.?[a-z0-9.-]+)', rest, re.I)
    if dm:
        domain = dm.group(1).lower().strip('.')
        rest = (rest[:dm.start()] + rest[dm.end():]).strip()
    return {'kind': 'search', 'query': rest[:300], 'domain': domain}
