import numpy as np
from app.geo import fit_plane,trend,mean_orientation,projected_epsg
def test_plane():
    t=np.tan(np.radians(30)); r=fit_plane([(0,0,0),(100,0,-100*t),(0,100,0),(100,100,-100*t)])
    assert abs(r['dip']-30)<.01 and abs(r['dip_dir']-90)<.01 and abs(r['strike'])<.01 and r['rms_m']<1e-6
def test_trend():
    en=[(x,y) for x in range(0,50,10) for y in (0,10)]
    result=trend(en,[x/10 for x,_ in en])
    assert abs(result['bearing']-90)<1
    assert len(result['predicted_values'])==len(en)
    assert len(result['residuals'])==len(en) and len(result['inlier_mask'])==len(en)
    assert len(result['trend_surface']['values'])==25 and len(result['trend_surface']['values'][0])==25
    assert np.isfinite(result['trend_surface']['values']).all()
    assert not trend(en[:3],[1,2,3])['ok']
def test_trend_rejects_nearly_collinear_points():
    points=[(i*100.0,i*100.0+1e-4*i*i) for i in range(4)]
    result=trend(points,[1,2,3,4])
    assert not result['ok'] and 'mstari mmoja' in result['msg']
def test_mean_orientation():
    r=mean_orientation([(10,40),(10,40)]); assert abs(r['strike']-10)<.01 and abs(r['dip']-40)<.01
def test_epsg(): assert projected_epsg(32.9,-3,'auto')==32736 and projected_epsg(32.9,-3,'arc1960')==21036 and projected_epsg(0,0,'EPSG:32737')==32737


def test_trend_robustly_excludes_extreme_nugget():
    en=[(x,y) for x in range(0,50,10) for y in (0,10)]
    grades=[x/10 for x,y in en]
    grades[-1]=10000.0
    r=trend(en,grades)
    assert r['ok'] and r['outliers_excluded']>=1
    assert abs(r['bearing']-90)<12
