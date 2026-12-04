"""The current CAFE fixture must keep its reproducible manufacturing projection."""
from app.workbench.demo import cafe_candidate
from app.workbench.engine import build_package
from app.workbench.models import Project


def test_cafe_package_budget_and_limits_remain_reproducible():
    base = Project(name='CAFE CHAIR', references=[dict(id='source',kind='note',name='案例',text='预置案例，不是参考识别。')])
    data = {**base.model_dump(mode='json'), **cafe_candidate(base)['patch']}
    data['scale']['confirmed'] = True
    for joint in data['joints']:
        joint['confirmed'] = True
    data.update(confirmed_revision=1, acknowledged_limits=True)
    package = build_package(Project.model_validate(data))
    assert package['status'] == 'ready'
    assert package['budget']['status'] == 'complete'
    assert package['budget']['total'] == 968.8
    assert package['material_plan']['sheet_total'] == 1
    assert len(data['parts']) == 6
    assert any(c['code'] == 'structural_coverage' for c in package['checks'])
