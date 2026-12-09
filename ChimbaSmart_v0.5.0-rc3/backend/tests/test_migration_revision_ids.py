import ast
from pathlib import Path


def test_alembic_revision_ids_fit_postgresql_version_column():
    directory = Path(__file__).resolve().parents[1] / "migrations" / "versions"
    revisions = {}
    parents = {}

    for path in sorted(directory.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        values = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in {
                        "revision", "down_revision"
                    }:
                        values[target.id] = ast.literal_eval(node.value)

        revision = values.get("revision")
        if revision is None:
            continue

        assert isinstance(revision, str), path.name
        assert len(revision) <= 32, (
            f"{path.name}: revision ID exceeds PostgreSQL VARCHAR(32): {revision}"
        )
        assert revision not in revisions, f"Duplicate revision: {revision}"

        revisions[revision] = path.name
        parents[revision] = values.get("down_revision")

    for revision, parent in parents.items():
        if parent is None:
            continue

        ancestors = (parent,) if isinstance(parent, str) else tuple(parent)

        for ancestor in ancestors:
            assert ancestor in revisions, (
                f"{revision} references missing parent {ancestor}"
            )
