"""Offline smoke tests: pytest -q tests/test_backend.py"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import pytest
from fastapi.testclient import TestClient
ROOT=Path(__file__).resolve().parents[1]


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod


def test_spring_crud_search_sse(monkeypatch,tmp_path):
    monkeypatch.setenv('DATABASE_PATH',str(tmp_path/'spring.sqlite3'))
    monkeypatch.setenv('SPRING_KEY','test-spring')
    monkeypatch.setenv('INTERNAL_KEY','test-internal')
    s=load('spring_under_test','spring-service/app.py')
    monkeypatch.setattr(s,'dispatch',lambda *_:None)
    c=TestClient(s.app);h={'X-Spring-Key':'test-spring'};inner={'X-Internal-Key':'test-internal'}
    assert c.get('/health').status_code==200
    assert c.get('/spring/threads').status_code==401
    p=c.post('/spring/projects',json={'name':'Demo','slug':'demo'},headers=h)
    assert p.status_code==201,p.text
    assert c.post('/spring/projects',json={'name':'Invalid','slug':'..'},headers=h).status_code==422
    t=c.post('/spring/threads',json={'projectId':p.json()['id']},headers=h).json()
    sent=c.post(f"/spring/threads/{t['id']}/messages",json={'content':'Merhaba dünya','applyConfirmed':False},headers=h)
    assert sent.status_code==200,sent.text
    mid=sent.json()['messageId']
    assert c.post(f'/internal/messages/{mid}/complete',json={'content':'Cevap!','engineUsed':'none','toolCalls':[]},headers=inner).status_code==200
    m=c.get(f"/spring/threads/{t['id']}/messages",headers=h).json()['items']
    assert len(m)==2 and m[-1]['content']=='Cevap!'
    assert c.get('/spring/search?q=merhaba',headers=h).json()[0]['role']=='user'
    assert c.get('/spring/search?q=%25',headers=h).json()==[]
    sse=c.get(f"/spring/threads/{t['id']}/messages/{mid}/stream",headers=h)
    assert 'event: message' in sse.text and 'Cevap!' in sse.text
    assert c.get(f"/spring/threads/{t['id']}/export?format=md",headers=h).status_code==200
    assert c.patch(f"/spring/threads/{t['id']}",json={'title':'Elle yazılan'},headers=h).json()['titleSource']=='manual'
    assert c.delete(f"/spring/threads/{t['id']}",headers=h).status_code==200
    assert c.get('/spring/search?q=merhaba',headers=h).json()==[]


def test_filesystem_traversal_and_file_write(monkeypatch,tmp_path):
    monkeypatch.setenv('SITE_ROOT',str(tmp_path/'sites'))
    monkeypatch.setenv('TOOLS_TOKEN','test-token')
    m=load('tools_under_test','tools/app.py')
    with pytest.raises(Exception):m.scoped('..')
    with pytest.raises(Exception):m.scoped('demo','../../oops')
    with pytest.raises(Exception):m.scoped('demo','/etc/passwd')
    with pytest.raises(Exception):m.scoped('../etc')
    result=asyncio.run(m.write_files({'projectName':'demo','files':[{'path':'index.html','content':'<h1>Test</h1>'}]}))
    assert result['count']==1
    assert (tmp_path/'sites/demo/index.html').read_text()=='<h1>Test</h1>'
    outside=tmp_path/'outside';outside.mkdir()
    (tmp_path/'sites/demo/link').symlink_to(outside,target_is_directory=True)
    with pytest.raises(Exception):m.scoped('demo','link/evil.txt')
    c=TestClient(m.app)
    assert c.get('/manifests').status_code==401
    assert len(c.get('/manifests',headers={'Authorization':'Bearer test-token'}).json())==5
    assert c.get('/preview/demo/index.html').status_code==200
    assert c.get('/preview/demo/../../outside').status_code in (400,404)


def test_gateway_demo_and_validation(monkeypatch):
    m=load('gateway_under_test','model-gateway/app.py')
    files=m.demo_site('Bir butik kafe sitesi oluştur',{'name':'Cafe Test'})
    assert {x['path'] for x in files}=={'index.html','styles.css','script.js'}
    assert 'Cafe Test' in files[0]['content']
    assert '<script>' not in m.demo_site('<script>bad</script>',{'name':'Demo'})[0]['content']
    assert len(m.validated_files(json.dumps({'files':files})))==3
    with pytest.raises(ValueError):m.validated_files('{"files":[{"path":"../../etc/passwd","content":"no"}]}')


def test_workflow_and_tokens_json():
    wf=json.loads((ROOT/'workflows/spring-message.json').read_text())
    assert len(wf['nodes'])==5
    assert wf['nodes'][0]['parameters']['path']=='spring-message'
    assert wf['nodes'][2]['type']=='n8n-nodes-base.httpRequest'
    assert 'Tool Router HTTP Request' in wf['connections']
    tokens=json.loads((ROOT/'tokens/tokens.json').read_text())
    assert '$extensions' in tokens and 'modes' in tokens['$extensions']
