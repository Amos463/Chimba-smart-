import pytest
from pydantic import ValidationError
from app.typed import CollarIn, SurveyIn, IntervalIn, AssayIn, SampleIn

@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_collar_rejects_non_finite_coordinates_depth_and_elevation(value):
    base = dict(hole_id="DD1", kind="hole", lat=-3.0, lon=35.0, elevation_m=1200.0, depth_m=100.0)
    for field in ("lat", "lon", "elevation_m", "depth_m"):
        candidate = dict(base); candidate[field] = value
        with pytest.raises(ValidationError): CollarIn.model_validate(candidate)

@pytest.mark.parametrize("value", [float("inf"), float("nan"), -1.0])
def test_interval_rejects_invalid_assay_values(value):
    with pytest.raises(ValidationError):
        IntervalIn.model_validate(dict(hole_id="DD1", from_m=0, to_m=1, kind="assay", value_num=value))

@pytest.mark.parametrize("value", [float("inf"), float("nan")])
def test_survey_rejects_non_finite_values(value):
    with pytest.raises(ValidationError):
        SurveyIn.model_validate(dict(hole_id="DD1", depth_m=value, azimuth_deg=0, dip_deg=60))

@pytest.mark.parametrize("value", [float("inf"), float("nan")])
def test_assay_api_rejects_non_finite_grade(value):
    with pytest.raises(ValidationError):
        AssayIn.model_validate(dict(sample_id="S1", value_num=value))
