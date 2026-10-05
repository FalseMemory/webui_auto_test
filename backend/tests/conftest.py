"""测试库隔离：必须在导入 app 之前设置环境变量，避免污染演示库 app_run.db。"""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_DB = os.path.join(os.path.dirname(__file__), "test_vrt.db").replace("\\", "/")
TEST_STORAGE = os.path.join(os.path.dirname(__file__), "test_storage")

os.environ["SQLITE_DB_PATH"] = TEST_DB
os.environ["STORAGE_DIR"] = TEST_STORAGE

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import reset_db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _reset_db():
    """会话开始时重建测试库并写入种子数据（确定性的演示数据集）。

    这里不再 os.remove(TEST_DB)：reset_db() 内部的 drop_all + create_all + seed
    已经能保证 schema 与数据完全全新，删文件只是回收磁盘空间。
    去掉它既避免了「文件被占用删不掉」，也避开了部分环境对批量删除的保护策略
    （会在 os.remove 上抛 SystemExit，导致整个测试会话 122 个用例全部 error）。
    """
    reset_db()
    yield


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["accessToken"]


@pytest.fixture(scope="session")
def eng(client):
    """测试工程师 li_test。"""
    return _login(client, "li_test", "test123")


@pytest.fixture(scope="session")
def dev(client):
    """前端开发 zhang_dev。"""
    return _login(client, "zhang_dev", "dev123")


@pytest.fixture(scope="session")
def lead(client):
    """测试 Lead zhao_lead。"""
    return _login(client, "zhao_lead", "lead123")


@pytest.fixture
def H(eng):
    return {"Authorization": f"Bearer {eng}"}


@pytest.fixture
def HD(dev):
    return {"Authorization": f"Bearer {dev}"}


@pytest.fixture
def HL(lead):
    return {"Authorization": f"Bearer {lead}"}
