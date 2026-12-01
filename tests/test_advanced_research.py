import numpy as np
import pandas as pd
from src.advanced_research import blocks, path, risk, simulate, lifecycle, example, factors, optimize
from src.factor_inputs import asof

def test_joint_blocks():
    x=blocks(8,24,360,np.random.default_rng(1),12)
    assert x.shape==(8,24)
    assert np.all((x[:,1:12]-x[:,:11])%360==1)

def test_zero_return_and_recovery():
    assert np.allclose(path(np.zeros((24,3)),monthly=1),np.arange(100,125))
    v=np.array([100,120,60,90,120])
    assert risk(v)["mdd"]==-.5
    assert risk(v)["recovery_months_from_peak"]==3

def test_mc_zero_and_determinism():
    kw=dict(n=50,years=2,retire_years=0,inflation=0,fee=0)
    r=np.zeros((36,3))
    a=simulate(r,**kw)
    assert a==simulate(r,**kw)
    assert np.isclose(a["ending_real_assets"]["50"],124,rtol=0,atol=1e-10)
    assert a["milestones"]["200"]["probability"]==0

def test_retirement_failure():
    c=example();c.update(age=59,retire_age=60,end_age=62,inflation=0,monthly_expense=10000)
    a=lifecycle(np.zeros((36,3)),c,n=10)
    assert a["shortfall_probability"]==1

def test_factor_missing_and_filing():
    f=pd.DataFrame(dict(ticker=["X","X"],date=["2018-01-01","2020-01-01"],mos=[21,5],h=[1,1],excess=[.1,-.2]))
    a=factors(f)["rules"]
    assert a["per_le_15"]["status"].startswith("unavailable")
    assert a["mos_ge_20"]["groups"]["through_2018"]["signal"]["n"]==1
    e=pd.Timestamp("2017-12-31")
    raw={"x":pd.DataFrame({"val":[5],"filed":[pd.Timestamp("2018-03-01")]},index=[e])}
    assert np.isnan(asof(raw,"x",e,pd.Timestamp("2018-02-01")))
    assert asof(raw,"x",e,pd.Timestamp("2018-03-02"))==5

def test_optimization_uses_training():
    idx=pd.period_range("2009-01","2012-12",freq="M")
    r=pd.DataFrame(np.random.default_rng(5).normal(.01,.04,(48,3)),index=idx)
    a=optimize(r)
    r.loc["2011-01":]=.001
    b=optimize(r)
    assert a["selected"]["weights"]==b["selected"]["weights"]
