import os
import warnings

import pytest

warnings.filterwarnings("ignore", category=FutureWarning)


@pytest.fixture(scope="session", autouse=True)
def _env(tmp_path_factory):
    root = tmp_path_factory.mktemp("shotrecall")
    os.environ["SHOTRECALL_DATABASE_URL"] = f"sqlite:///{root / 'test.db'}"
    os.environ["SHOTRECALL_STORAGE_DIR"] = str(root / "storage")
    os.environ["SHOTRECALL_JOBS_INLINE"] = "true"
    os.environ["SHOTRECALL_SECRET_KEY"] = "test-secret"
    yield


@pytest.fixture(scope="session")
def client(_env):
    from fastapi.testclient import TestClient

    from shotrecall_api.main import app
    from shotrecall_api.seed import seed

    seed()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def demo(client):
    """Signs in fresh each test: other tests may re-seed the demo account."""
    r = client.post("/auth/demo")
    assert r.status_code == 200
    body = r.json()
    return {"headers": {"Authorization": f"Bearer {body['token']}"}, "featured": body["featured_clip_id"]}
