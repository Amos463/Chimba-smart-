"""Add reversible geological project, density, structure and ERT tables."""
from alembic import op
import sqlalchemy as sa

revision = '0012_geological_data_extension'
down_revision = '0011_collar_elevation_source'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('projects', sa.Column('mine_site_name', sa.String(length=200), nullable=True))
    op.add_column('projects', sa.Column('country', sa.String(length=100), nullable=True))
    op.add_column('projects', sa.Column('location_name', sa.String(length=200), nullable=True))
    op.add_column('projects', sa.Column('coordinate_units', sa.String(length=20), nullable=False, server_default='metres'))
    op.add_column('projects', sa.Column('elevation_datum', sa.String(length=100), nullable=False, server_default='unknown'))
    op.add_column('projects', sa.Column('boundaries_json', sa.Text(), nullable=True))
    op.add_column('projects', sa.Column('geological_metadata_json', sa.Text(), nullable=True))

    op.create_table(
        'density_measurements',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('record_uuid', sa.String(length=36), nullable=False, unique=True),
        sa.Column('sample_id', sa.String(length=80), nullable=True),
        sa.Column('hole_id', sa.String(length=40), nullable=True),
        sa.Column('lat', sa.Float(), nullable=True),
        sa.Column('lon', sa.Float(), nullable=True),
        sa.Column('depth_m', sa.Float(), nullable=True),
        sa.Column('density_t_m3', sa.Float(), nullable=False),
        sa.Column('specific_gravity', sa.Float(), nullable=True),
        sa.Column('method', sa.String(length=80), nullable=False),
        sa.Column('domain', sa.String(length=200), nullable=True),
        sa.Column('quality', sa.String(length=30), nullable=False, server_default='unknown'),
        sa.Column('provenance', sa.String(length=200), nullable=True),
    )
    op.create_index('ix_density_measurements_project_id', 'density_measurements', ['project_id'])
    op.create_index('ix_density_measurements_sample_id', 'density_measurements', ['sample_id'])
    op.create_index('ix_density_measurements_hole_id', 'density_measurements', ['hole_id'])

    op.create_table(
        'geological_structures',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('record_uuid', sa.String(length=36), nullable=False, unique=True),
        sa.Column('kind', sa.String(length=40), nullable=False),
        sa.Column('lat', sa.Float(), nullable=False),
        sa.Column('lon', sa.Float(), nullable=False),
        sa.Column('elevation_m', sa.Float(), nullable=True),
        sa.Column('strike_deg', sa.Float(), nullable=True),
        sa.Column('dip_deg', sa.Float(), nullable=True),
        sa.Column('dip_direction_deg', sa.Float(), nullable=True),
        sa.Column('confidence', sa.String(length=30), nullable=False, server_default='unknown'),
        sa.Column('domain', sa.String(length=200), nullable=True),
        sa.Column('provenance', sa.String(length=200), nullable=True),
        sa.Column('measurement_note', sa.Text(), nullable=True),
    )
    op.create_index('ix_geological_structures_project_id', 'geological_structures', ['project_id'])
    op.create_index('ix_geological_structures_project_kind', 'geological_structures', ['project_id', 'kind'])

    op.create_table(
        'geophysical_surveys',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('record_uuid', sa.String(length=36), nullable=False, unique=True),
        sa.Column('survey_id', sa.String(length=80), nullable=False),
        sa.Column('method', sa.String(length=40), nullable=False, server_default='ERT'),
        sa.Column('array_type', sa.String(length=80), nullable=True),
        sa.Column('electrode_spacing_m', sa.Float(), nullable=True),
        sa.Column('lat', sa.Float(), nullable=True),
        sa.Column('lon', sa.Float(), nullable=True),
        sa.Column('datum', sa.String(length=100), nullable=True),
        sa.Column('field_metadata_json', sa.Text(), nullable=True),
    )
    op.create_index('ix_geophysical_surveys_project_id', 'geophysical_surveys', ['project_id'])
    op.create_index('ix_geophysical_survey_project', 'geophysical_surveys', ['project_id', 'survey_id'])

    op.create_table(
        'ert_measurements',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('record_uuid', sa.String(length=36), nullable=False, unique=True),
        sa.Column('survey_id', sa.String(length=80), nullable=False),
        sa.Column('sequence', sa.Integer(), nullable=True),
        sa.Column('a_index', sa.Integer(), nullable=True),
        sa.Column('b_index', sa.Integer(), nullable=True),
        sa.Column('m_index', sa.Integer(), nullable=True),
        sa.Column('n_index', sa.Integer(), nullable=True),
        sa.Column('electrode_a', sa.String(length=80), nullable=True),
        sa.Column('electrode_b', sa.String(length=80), nullable=True),
        sa.Column('electrode_m', sa.String(length=80), nullable=True),
        sa.Column('electrode_n', sa.String(length=80), nullable=True),
        sa.Column('current_a', sa.Float(), nullable=True),
        sa.Column('voltage_v', sa.Float(), nullable=True),
        sa.Column('apparent_resistivity_ohm_m', sa.Float(), nullable=True),
        sa.Column('quality', sa.String(length=30), nullable=False, server_default='unknown'),
    )
    op.create_index('ix_ert_measurements_project_id', 'ert_measurements', ['project_id'])
    op.create_index('ix_ert_project_survey', 'ert_measurements', ['project_id', 'survey_id'])
    op.create_index('ix_ert_measurements_survey_id', 'ert_measurements', ['survey_id'])

    op.create_table(
        'ert_electrodes',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('project_id', sa.String(length=36), nullable=False),
        sa.Column('record_uuid', sa.String(length=36), nullable=False, unique=True),
        sa.Column('survey_id', sa.String(length=80), nullable=False),
        sa.Column('electrode_index', sa.Integer(), nullable=False),
        sa.Column('electrode_id', sa.String(length=80), nullable=True),
        sa.Column('easting', sa.Float(), nullable=False),
        sa.Column('northing', sa.Float(), nullable=False),
        sa.Column('elevation_m', sa.Float(), nullable=True),
        sa.Column('quality', sa.String(length=30), nullable=False, server_default='unknown'),
    )
    op.create_index('ix_ert_electrodes_project_id', 'ert_electrodes', ['project_id'])
    op.create_index('ix_ert_electrodes_project_survey', 'ert_electrodes', ['project_id', 'survey_id'])
    op.create_index('ix_ert_electrodes_survey_id', 'ert_electrodes', ['survey_id'])


def downgrade():
    op.drop_index('ix_ert_electrodes_survey_id', table_name='ert_electrodes')
    op.drop_index('ix_ert_electrodes_project_survey', table_name='ert_electrodes')
    op.drop_index('ix_ert_electrodes_project_id', table_name='ert_electrodes')
    op.drop_table('ert_electrodes')
    op.drop_index('ix_ert_measurements_survey_id', table_name='ert_measurements')
    op.drop_index('ix_ert_project_survey', table_name='ert_measurements')
    op.drop_index('ix_ert_measurements_project_id', table_name='ert_measurements')
    op.drop_table('ert_measurements')
    op.drop_index('ix_geophysical_survey_project', table_name='geophysical_surveys')
    op.drop_index('ix_geophysical_surveys_project_id', table_name='geophysical_surveys')
    op.drop_table('geophysical_surveys')
    op.drop_index('ix_geological_structures_project_kind', table_name='geological_structures')
    op.drop_index('ix_geological_structures_project_id', table_name='geological_structures')
    op.drop_table('geological_structures')
    op.drop_index('ix_density_measurements_hole_id', table_name='density_measurements')
    op.drop_index('ix_density_measurements_sample_id', table_name='density_measurements')
    op.drop_index('ix_density_measurements_project_id', table_name='density_measurements')
    op.drop_table('density_measurements')
    op.drop_column('projects', 'geological_metadata_json')
    op.drop_column('projects', 'boundaries_json')
    op.drop_column('projects', 'elevation_datum')
    op.drop_column('projects', 'coordinate_units')
    op.drop_column('projects', 'location_name')
    op.drop_column('projects', 'country')
    op.drop_column('projects', 'mine_site_name')
