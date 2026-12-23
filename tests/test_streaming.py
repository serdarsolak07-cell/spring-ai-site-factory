"""Deterministic streaming regression tests (mocked model; no network, no real models)."""
import asyncio, importlib.util, json, threading, time
from pathlib import Path
import httpx, pytest
from fastapi.testclient import TestClient
ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

@pytest.fixture
def spring(monkeypatch, tmp_path):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 's.sqlite3'))
    monkeypatch.setenv('SPRING_KEY', 'k'); monkeypatch.setenv('INTERNAL_KEY', 'i')
    s = load('spring_stream_test', 'spring-service/app.py')
    monkeypatch.setattr(s, 'dispatch', lambda *_: None)
    c = TestClient(s.app); h = {'X-Spring-Key': 'k'}; inner = {'X-Internal-Key': 'i'}
    t = c.post('/spring/threads', json={}, headers=h).json()
    mid = c.post(f"/spring/threads/{t['id']}/messages", json={'content': 'Merhaba'}, headers=h).json()['messageId']
    return s, c, h, inner, t['id'], mid

def sse_events(text):
    out = []
    for block in text.split('\n\n'):
        ev = None; data = None
        for line in block.split('\n'):
            if line.startswith('event: '): ev = line[7:]
            elif line.startswith('data: '): data = json.loads(line[6:])
        if ev: out.append((ev, data))
    return out

def test_delta_auth_order_duplicate_and_complete(spring):
    s, c, h, inner, tid, mid = spring
    assert c.post(f'/internal/messages/{mid}/delta', json={'seq': 0, 'text': 'x'}).status_code == 401
    assert c.post(f'/internal/messages/{mid}/delta', json={'seq': 0, 'text': 'x'}, headers={'X-Internal-Key': 'bad'}).status_code == 401
    assert c.post(f'/internal/messages/{mid}/delta', json={'seq': 1, 'text': 'x'}, headers=inner).status_code == 409
    assert c.post(f'/internal/messages/{mid}/delta', json={'seq': 0, 'text': 'Selam '}, headers=inner).json()['active'] is True
    assert c.post(f'/internal/messages/{mid}/delta', json={'seq': 0, 'text': 'Selam '}, headers=inner).json().get('duplicate') is True
    assert c.post(f'/internal/messages/{mid}/delta', json={'seq': 1, 'text': 'dünya 🌍'}, headers=inner).status_code == 200
    m = c.get(f'/spring/threads/{tid}/messages', headers=h).json()['items'][-1]
    assert m['status'] == 'streaming' and m['content'] == 'Selam dünya 🌍'
    c.post(f'/internal/messages/{mid}/complete', json={'content': 'Selam dünya 🌍!', 'engineUsed': 'local', 'toolCalls': []}, headers=inner)
    m = c.get(f'/spring/threads/{tid}/messages', headers=h).json()['items'][-1]
    assert m['status'] == 'done' and m['content'] == 'Selam dünya 🌍!'
    late = c.post(f'/internal/messages/{mid}/delta', json={'seq': 2, 'text': 'geç'}, headers=inner).json()
    assert late['active'] is False
    assert c.get(f'/spring/threads/{tid}/messages', headers=h).json()['items'][-1]['content'] == 'Selam dünya 🌍!'

def test_abort_suppresses_late_deltas_and_complete(spring):
    s, c, h, inner, tid, mid = spring
    c.post(f'/internal/messages/{mid}/delta', json={'seq': 0, 'text': 'Kısmi'}, headers=inner)
    c.post(f'/spring/threads/{tid}/messages/{mid}/abort', json={}, headers=h)
    assert c.post(f'/internal/messages/{mid}/delta', json={'seq': 1, 'text': ' geç'}, headers=inner).json()['active'] is False
    assert c.post(f'/internal/messages/{mid}/complete', json={'content': 'son', 'engineUsed': 'local', 'toolCalls': []}, headers=inner).json()['ignored'] is True
    m = c.get(f'/spring/threads/{tid}/messages', headers=h).json()['items'][-1]
    assert m['status'] == 'aborted' and 'geç' not in m['content']

def test_sse_streams_deltas_and_reconnect_does_not_duplicate(spring):
    s, c, h, inner, tid, mid = spring
    c.post(f'/internal/messages/{mid}/delta', json={'seq': 0, 'text': 'Bir '}, headers=inner)
    def later():
        time.sleep(0.5); s.delta(mid, s.DeltaIn(seq=1, text='iki ü'))
        time.sleep(0.5); s.complete(mid, s.CompleteIn(content='Bir iki üç', engineUsed='cloud', toolCalls=[]))
    th = threading.Thread(target=later); th.start()
    r = c.get(f'/spring/threads/{tid}/messages/{mid}/stream', headers=h); th.join()
    ev = sse_events(r.text)
    deltas = [d for e, d in ev if e == 'delta']
    assert len(deltas) >= 2 and deltas[0]['offset'] == 0
    rebuilt = ''
    for d in deltas: rebuilt = rebuilt[:d['offset']] + d['text']
    assert rebuilt == 'Bir iki ü'
    assert [d for e, d in ev if e == 'message'][0]['content'] == 'Bir iki üç'
    assert ev[-1][0] == 'done'
    # a reconnect after completion yields only the final message, nothing appended twice
    ev2 = sse_events(c.get(f'/spring/threads/{tid}/messages/{mid}/stream', headers=h).text)
    assert [e for e, _ in ev2 if e == 'delta'] == [] and [d for e, d in ev2 if e == 'message'][0]['content'] == 'Bir iki üç'

# ---------------- gateway ----------------
@pytest.fixture
def gw(monkeypatch):
    monkeypatch.setenv('INTERNAL_KEY', 'i')
    return load('gateway_stream_test', 'model-gateway/app.py')

def sse_bytes(objs):
    raw = ''.join(f'data: {o if isinstance(o, str) else json.dumps(o, ensure_ascii=False)}\n\n' for o in objs).encode()
    # split into tiny chunks, including inside multi-byte UTF-8 characters
    return [raw[i:i + 7] for i in range(0, len(raw), 7)]

def run_stream(gw, chunks, post):
    async def body():
        for ch in chunks: yield ch
    transport = httpx.MockTransport(lambda req: httpx.Response(200, content=body(), headers={'content-type': 'text/event-stream'}))
    async def go():
        sink = gw.DeltaSink('m1', post=post, min_chars=5, max_wait=0)
        async with httpx.AsyncClient(transport=transport) as client:
            res = await gw.stream_model(client, 'http://model/v1/chat/completions', {}, {'stream': True}, sink, 60)
        return res, sink
    return asyncio.run(go())

CHUNKS = [{'choices': [{'delta': {'role': 'assistant'}}]}, {'choices': [{'delta': {'content': ''}}]},
          {'choices': [{'delta': {'reasoning_content': 'GİZLİ düşünce'}}]},
          {'choices': [{'delta': {'content': 'Merhaba, '}}]}, {'choices': [{'delta': {'content': 'çalışıyorum. '}}]},
          {'choices': [{'delta': {'content': 'Şimdi 🌍 ikinci cümle.'}}]}, {'choices': [], 'usage': {'prompt_tokens': 3, 'completion_tokens': 9}}, '[DONE]',
          {'choices': [{'delta': {'content': 'DONE sonrası yok sayılır'}}]}]

def test_gateway_stream_parses_deltas_unicode_and_hides_reasoning(gw):
    posted = []
    async def post(p): posted.append(p); return 200, {'ok': True, 'active': True}
    (text, usage), sink = run_stream(gw, sse_bytes(CHUNKS), post)
    assert text == 'Merhaba, çalışıyorum. Şimdi 🌍 ikinci cümle.'
    assert usage['completion_tokens'] == 9
    assert len(posted) > 1 and [p['seq'] for p in posted] == list(range(len(posted)))
    assert ''.join(p['text'] for p in posted) == text and 'GİZLİ' not in text

def test_gateway_cancel_stops_stream(gw):
    calls = []
    async def post(p): calls.append(p); return 200, {'ok': True, 'active': len(calls) < 2}
    (text, _), sink = run_stream(gw, sse_bytes(CHUNKS), post)
    assert sink.cancelled and len(calls) == 2 and 'ikinci' not in text

def test_gateway_spring_failure_keeps_final_text(gw):
    async def post(p): raise httpx.ConnectError('down')
    (text, _), sink = run_stream(gw, sse_bytes(CHUNKS), post)
    assert sink.live is False and text.endswith('ikinci cümle.')

def test_gateway_error_mid_stream_returns_partial(gw):
    async def post(p): return 200, {'active': True}
    chunks = sse_bytes([{'choices': [{'delta': {'content': 'Yarım cevap'}}]}, {'error': {'message': 'boom'}}])
    with pytest.raises(gw.StreamInterrupted) as e: run_stream(gw, chunks, post)
    assert e.value.partial == 'Yarım cevap' and 'boom' in e.value.reason

def test_gateway_error_before_content_raises_plain(gw):
    async def post(p): return 200, {'active': True}
    with pytest.raises(RuntimeError): run_stream(gw, sse_bytes([{'error': 'nope'}]), post)
