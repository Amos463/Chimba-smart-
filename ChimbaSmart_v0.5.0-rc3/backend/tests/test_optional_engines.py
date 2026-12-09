import json
import pytest
from app.engines import ENGINES

def test_pykrige_adapter_runs_when_dependency_is_installed():
    pytest.importorskip("pykrige")
    ds={
      "samples":[
        {"sample_id":f"S{i}","kind":"rock_chip","e":float(i%3)*100.0,"n":float(i//3)*100.0,
         "grade":float(i+1),"assay_unit":"g/t"} for i in range(6)
      ],
      "crs":"EPSG:32736","input_hash":"test-input-hash",
      "collars":[],"surveys":[],"intervals":[],"orientations":[]
    }
    engine=ENGINES["pykrige"]
    assert engine.validate(ds)==[]
    result=engine.run(ds,{"grid_size":5,"variogram_model":"spherical"})
    assert result["method"]=="ordinary_kriging"
    assert len(result["values"])==5 and len(result["variance"])==5

def test_gempy_adapter_runs_builtin_synthetic_model():
    pytest.importorskip("gempy")
    engine=ENGINES["gempy"]
    ds={
      "crs":"EPSG:32736","input_hash":"gempy-test-input",
      "orientations":[{"e":50,"n":50,"strike_deg":0,"dip_deg":45}],
    }
    params={
      "contacts":[{"x":20,"y":50,"z":-20},{"x":50,"y":50,"z":-20},{"x":80,"y":50,"z":-20}],
      "extent":[0,100,0,100,-100,0],"resolution":[10,10,10],"surface_name":"ContactA",
    }
    ds["_contacts"]=params["contacts"]; ds["_gempy_extent"]=params["extent"]
    assert engine.validate(ds)==[]
    result=engine.run(ds,params)
    assert result["method"]=="gempy_implicit_3d_surfaces"
    assert result["surface_mesh_count"] >= 1
    assert len(result["surface_meshes"][0]["vertices"]) >= 3
    assert result["input_hash"]=="gempy-test-input"

def test_loopstructural_adapter_runs_claudius_synthetic():
    pytest.importorskip("LoopStructural")
    from LoopStructural.datasets import load_claudius
    data,bb=load_claudius()
    engine=ENGINES["loopstructural"]
    constraints=[
      {"x":float(bb[0,0]),"y":float(bb[0,1]),"z":float(bb[0,2]),"nx":0,"ny":0,"nz":1},
      {"x":float(bb[1,0]),"y":float(bb[1,1]),"z":float(bb[1,2]),"nx":0,"ny":0,"nz":1},
      {"x":float(data.iloc[len(data)//2]["X"]),"y":float(data.iloc[len(data)//2]["Y"]),"z":float(data.iloc[len(data)//2]["Z"]),"nx":0,"ny":0,"nz":1},
    ]
    ds={"crs":"EPSG:28350","input_hash":"loop-test-input","orientations":[],"_loop_constraints":constraints,"_loop_extent":[bb[0].tolist(),bb[1].tolist()]}
    assert engine.validate(ds)==[]
    result=engine.run(ds,{"constraints":constraints,"extent":[bb[0].tolist(),bb[1].tolist()],"grid_size":5,"nelements":500})
    assert result["finite_value_count"]>0
    assert len(result["values"])==5
    assert len(result["x"])==len(result["y"])==len(result["z"])==5
    assert result["no_data_value_count"]==len(result["values"])*5*5-result["finite_value_count"]
    json.dumps(result,allow_nan=False)

def test_loopstructural_extracts_geological_contact_isosurface():
    pytest.importorskip("LoopStructural")
    engine=ENGINES["loopstructural"]
    constraints=[
      {"x":0.0,"y":0.0,"z":0.0,"val":490.0},
      {"x":0.0,"y":10.0,"z":0.0,"val":490.0},
      {"x":0.0,"y":20.0,"z":0.0,"val":490.0},
      {"x":10.0,"y":0.0,"z":0.0,"val":510.0},
      {"x":10.0,"y":10.0,"z":0.0,"val":510.0},
      {"x":10.0,"y":20.0,"z":0.0,"val":510.0},
      {"x":5.0,"y":10.0,"z":0.0,"nx":1.0,"ny":0.0,"nz":0.0},
    ]
    extent=[[-5.0,-5.0,-5.0],[15.0,25.0,5.0]]
    ds={
      "crs":"EPSG:32736","input_hash":"loop-contact-surface-test","orientations":[],
      "_loop_constraints":constraints,"_loop_extent":extent,
    }
    result=engine.run(ds,{"constraints":constraints,"extent":extent,"grid_size":10,"nelements":500})
    assert result["surface_mesh_count"]>0
    assert result["surface_meshes"][0]["isovalue"]==490.0
    assert len(result["surface_meshes"][0]["vertices"])>=3

def test_pygimli_adapter_runs_ert_synthetic():
    pytest.importorskip("pygimli")
    engine=ENGINES["pygimli"]
    electrodes=[[-2,0,0],[-1,0,0],[0,0,0],[1,0,0],[2,0,0]]
    measurements=[
      {"a":0,"b":1,"m":3,"n":2},
      {"a":0,"b":1,"m":2,"n":3},
      {"a":3,"b":2,"m":1,"n":0},
    ]
    ds={"crs":"EPSG:32736","input_hash":"pygimli-test-input","orientations":[],"_geophysics_electrodes":electrodes,"_geophysics_measurements":measurements}
    assert engine.validate(ds)==[]
    result=engine.run(ds,{"electrodes":electrodes,"measurements":measurements})
    assert len(result["rhoa"])==3
    assert all(v>0 for v in result["rhoa"])


def test_pygimli_measured_rhoa_inversion_runs():
    pytest.importorskip("pygimli")
    engine=ENGINES["pygimli"]
    electrodes=[[411000+5*i,9657000,500] for i in range(5)]
    measurements=[
      {"a":0,"b":1,"m":3,"n":2,"rhoa":100.0,"quality":"good"},
      {"a":0,"b":1,"m":2,"n":3,"rhoa":100.0,"quality":"good"},
      {"a":3,"b":2,"m":1,"n":0,"rhoa":100.0,"quality":"good"},
    ]
    ds={"crs":"EPSG:32736","input_hash":"pygimli-inversion-test","orientations":[]}
    result=engine.run(ds,{
      "analysis_type":"inversion","electrodes":electrodes,"measurements":measurements,
      "relative_error":0.03,"lambda":20,"max_iterations":3,
    })
    assert result["method"]=="pygimli_ert_measured_data_inversion"
    assert result["inversion_supported"] is True
    assert len(result["model_resistivity_ohm_m"])>0
    assert result["mesh_cell_count"]>0
    assert result["electrode_positions"]==electrodes
    assert result["electrode_profile_positions"]==[[0,0],[5,0],[10,0],[15,0],[20,0]]
    assert len(result["mesh_cell_centres_projected"])==result["mesh_cell_count"]
    assert all("synthetic forward simulation" not in warning.lower() for warning in result["warnings"])

def test_pygimli_rejects_non_linear_electrodes_for_2d_inversion():
    pytest.importorskip("pygimli")
    engine=ENGINES["pygimli"]
    ds={
      "_ert_analysis_type":"inversion","crs":"EPSG:32736",
      "_geophysics_electrodes":[[0,0,0],[5,0,0],[10,1,0],[15,0,0]],
      "_geophysics_measurements":[{"a":0,"b":1,"m":3,"n":2,"rhoa":100.0,"quality":"good"}],
      "ert_survey_metadata":{"array_type":"Wenner","electrode_spacing_m":5.0,"datum":"MSL"},
    }
    assert any("straight profile" in error for error in engine.validate(ds))
