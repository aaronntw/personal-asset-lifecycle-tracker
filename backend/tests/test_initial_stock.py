import pytest
from fastapi import HTTPException
from backend.tests.test_api import post


def test_initial_quantity_creates_stock_movement_and_can_be_consumed(client):
    stock = post(client,'/inventory',{'name':'Cleaning liquid','unit':'L','initial_quantity':2.5})
    assert stock['quantity'] == 2.5
    state = client.get('/api/state').json()
    assert len(state['stock_moves']) == 1
    move = state['stock_moves'][0]
    assert move['inventory_id'] == stock['id'] and move['delta'] == 2.5
    assert move['note'] == 'Initial stock' and move['cost'] == 0
    post(client,f"/inventory/{stock['id']}/adjust",{'delta':-0.5,'note':'Used'})
    state = client.get('/api/state').json()
    assert state['inventory'][0]['quantity'] == 2
    assert sum(m['delta'] for m in state['stock_moves']) == 2


@pytest.mark.parametrize('payload',[{}, {'initial_quantity':0}])
def test_zero_or_omitted_initial_quantity_keeps_legacy_zero_stock(client,payload):
    item = post(client,'/inventory',{'name':'Spare',**payload})
    assert item['quantity'] == 0
    assert client.get('/api/state').json()['stock_moves'] == []


@pytest.mark.parametrize('value',[-1,'NaN','Infinity','invalid'])
def test_invalid_initial_quantities_leave_no_item_or_stock_movement(client,value):
    assert client.post('/api/inventory',json={'name':'Spare','initial_quantity':value}).status_code == 422
    state = client.get('/api/state').json()
    assert state['inventory'] == [] and state['stock_moves'] == []


def test_initial_stock_failure_rolls_back_item(client,monkeypatch):
    def fail(*args,**kwargs):
        raise HTTPException(409,'Simulated stock failure')
    monkeypatch.setattr('backend.app.main.stock_move',fail)
    assert client.post('/api/inventory',json={'name':'Spare','initial_quantity':2}).status_code == 409
    state = client.get('/api/state').json()
    assert state['inventory'] == [] and state['stock_moves'] == []
