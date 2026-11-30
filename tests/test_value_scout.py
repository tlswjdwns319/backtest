import json
import sys
import pytest
from src import value_scout as S

def test_score():
    row=dict(pe=10,roe=.2,growth=.15,de=50,fcf_yield=.08)
    assert S.score(row)==80
    for k in row:
        assert S.score(dict(row, **{k:None})) is None
    assert S.score(dict(row,fcf_yield=-.1)) is None
    assert S.score(dict(row,pe=-1)) is None

def test_isolated_failure(tmp_path,monkeypatch):
    monkeypatch.setattr(S,"OUT",tmp_path)
    def fail(market):
        assert market=="KR"
        raise RuntimeError("source unavailable")
    monkeypatch.setattr(S,"universe",fail)
    monkeypatch.setattr(sys,"argv",["value_scout","--market","KR"])
    (tmp_path/"US").mkdir()
    us=tmp_path/"US"/"screen.json"
    us.write_text("unchanged")
    with pytest.raises(RuntimeError): S.main()
    report=json.loads((tmp_path/"KR"/"screen.json").read_text())
    assert report["status"]=="failed"
    assert report["shortlist"]==[]
    assert us.read_text()=="unchanged"

def test_low_coverage(tmp_path,monkeypatch):
    monkeypatch.setattr(S,"OUT",tmp_path)
    monkeypatch.setattr(S,"universe",lambda market:([("A","A",market)],"test"))
    monkeypatch.setattr(S,"inspect",lambda item:dict(ticker="A",status="data_error"))
    monkeypatch.setattr(sys,"argv",["value_scout","--market","US"])
    with pytest.raises(RuntimeError): S.main()
    assert json.loads((tmp_path/"US"/"screen.json").read_text())["shortlist"]==[]
