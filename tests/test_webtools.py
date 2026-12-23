"""Offline tests for the constrained web layer (mock DNS + mock transport)."""
import asyncio, importlib.util, socket, sys
from pathlib import Path
import httpx, pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'model-gateway'))
spec = importlib.util.spec_from_file_location('webtools_t', ROOT / 'model-gateway/webtools.py')
w = importlib.util.module_from_spec(spec); spec.loader.exec_module(w)

def dns(*ips):
    def r(host, port, type=None):
        return [(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, port)) for ip in ips]
    return r

PUBLIC = dns('93.184.216.34')

@pytest.mark.parametrize('url', ['http://localhost/', 'http://127.0.0.1/', 'http://10.0.0.5/', 'http://192.168.1.99/',
    'http://169.254.169.254/latest/meta-data', 'http://100.93.56.9/', 'http://[::1]/', 'http://[fc00::1]/', 'http://[::ffff:127.0.0.1]/',
    'https://user:pw@example.com/', 'http://example.com:8888/', 'file:///etc/passwd', 'ftp://example.com/',
    'https://example-machine.tailnet.ts.net:8446/', 'http://spring-service/', 'http://host.docker.internal/', 'http://0.0.0.0/', 'gopher://x.com/'])
def test_check_url_blocks(url):
    with pytest.raises(w.WebError):
        w.check_url(url)
        w.resolve_public(w.check_url(url)[1], 80, PUBLIC)

@pytest.mark.parametrize('ips', [('127.0.0.1',), ('10.1.2.3',), ('100.64.0.1',), ('93.184.216.34', '192.168.0.1'), ('fe80::1',), ('::ffff:10.0.0.1',)])
def test_dns_to_private_blocked(ips):
    with pytest.raises(w.WebError):
        w.resolve_public('example.com', 443, dns(*ips))

def run(coro): return asyncio.run(coro)

def test_pinned_ip_host_header_and_sni():
    seen = {}
    def handler(req):
        seen['host'] = req.url.host; seen['hdr'] = req.headers['host']; seen['sni'] = req.extensions.get('sni_hostname')
        return httpx.Response(200, headers={'content-type': 'text/html'}, content=b'<title>T</title><p>Merhaba</p><script>evil()</script>')
    page = run(w.read_page('https://example.com/a', resolver=PUBLIC, transport=httpx.MockTransport(handler)))
    assert seen == {'host': '93.184.216.34', 'hdr': 'example.com', 'sni': 'example.com'}
    assert page['title'] == 'T' and 'Merhaba' in page['text'] and 'evil' not in page['text'] and page['url'] == 'https://example.com/a'

def test_redirect_to_private_blocked_and_limit():
    t = httpx.MockTransport(lambda req: httpx.Response(302, headers={'location': 'http://127.0.0.1:7072/spring/threads'}))
    with pytest.raises(w.WebError): run(w.safe_get('https://example.com/', resolver=PUBLIC, transport=t))
    loop = httpx.MockTransport(lambda req: httpx.Response(302, headers={'location': '/again'}))
    with pytest.raises(w.WebError, match='yönlendirme'): run(w.safe_get('https://example.com/', resolver=PUBLIC, transport=loop))

def test_redirect_to_host_resolving_private_blocked():
    def resolver(host, port, type=None):
        return dns('10.0.0.9')(host, port) if host == 'evil.example' else PUBLIC(host, port)
    t = httpx.MockTransport(lambda req: httpx.Response(301, headers={'location': 'https://evil.example/'}))
    with pytest.raises(w.WebError): run(w.safe_get('https://example.com/', resolver=resolver, transport=t))

def test_content_type_and_size_limits():
    img = httpx.MockTransport(lambda req: httpx.Response(200, headers={'content-type': 'application/octet-stream'}, content=b'x'))
    with pytest.raises(w.WebError): run(w.safe_get('https://example.com/', resolver=PUBLIC, transport=img))
    big = httpx.MockTransport(lambda req: httpx.Response(200, headers={'content-type': 'text/plain'}, content=b'a' * (w.MAX_BYTES + 10)))
    with pytest.raises(w.WebError): run(w.safe_get('https://example.com/', resolver=PUBLIC, transport=big))

def test_parse_commands_and_domain_filter():
    assert w.parse_command('merhaba') is None
    c = w.parse_command('/web iklim raporu site:.gov')
    assert c == {'kind': 'search', 'query': 'iklim raporu', 'domain': 'gov'}
    assert w.parse_command('/oku https://example.com özetle') == {'kind': 'read', 'url': 'https://example.com', 'question': 'özetle'}
    async def fake(q, n, *a): return [{'title': 'a', 'url': 'https://www.nasa.gov/x', 'snippet': ''}, {'title': 'b', 'url': 'https://notgov.com/', 'snippet': ''},
                                      {'title': 'c', 'url': 'https://evilgov/', 'snippet': ''}, {'title': 'd', 'url': 'http://127.0.0.1/', 'snippet': ''}]
    orig = (w.src_duckduckgo, w.src_wikipedia, w.src_github)
    w.src_duckduckgo = fake; w.src_wikipedia = fake
    async def boom(q, n): raise w.WebError('HTTP 403')
    w.src_github = boom
    try:
        res, status = run(w.research('x', domain_suffix='gov'))
    finally:
        w.src_duckduckgo, w.src_wikipedia, w.src_github = orig
    assert [r['url'] for r in res] == ['https://www.nasa.gov/x']  # deduped across sources, filtered, private dropped
    assert status['github'].startswith('hata')
