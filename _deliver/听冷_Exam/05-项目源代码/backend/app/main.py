import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from .config import settings
from .db import Base, engine
from .routers import analytics, auth, defects, diffs, ops, pages, recorder, runs
from .seed import seed

app = FastAPI(title=settings.APP_NAME, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME}


app.include_router(auth.router)
# 用例/页面同一套资源，双路径挂载：/api/cases（前端主用）与 /api/pages（兼容）
app.include_router(pages.router, prefix="/api/cases")
app.include_router(pages.router, prefix="/api/pages")
app.include_router(runs.router)
app.include_router(ops.router)
app.include_router(recorder.router)
app.include_router(diffs.router)
app.include_router(defects.router)
app.include_router(analytics.router)


def _migrate_add_columns() -> None:
    """非破坏性漂移自愈：缺列时在线补列（含外键列），不删数据；并对已存在表补建索引。"""
    inspector = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if not inspector.has_table(table.name):
            continue
        existing = {col["name"] for col in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            col_type = column.type.compile(engine.dialect)
            sql = f"ALTER TABLE {table.name} ADD COLUMN {column.name} {col_type}"
            with engine.begin() as conn:
                conn.execute(text(sql))
        # 补建索引（大数据量查询性能保障）
        for idx in table.indexes:
            cols = ", ".join(c.name for c in idx.columns)
            with engine.begin() as conn:
                conn.execute(
                    text(f"CREATE INDEX IF NOT EXISTS {idx.name} ON {table.name} ({cols})")
                )


def _repair_null_fields() -> None:
    """回填历史数据在补列后为 NULL 的字段（幂等）。"""
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE pages SET priority = 'P1' WHERE priority IS NULL OR priority = ''")
        )
        # 用例的"最近执行结果"回填：取该用例最近一次执行（兼容老版本无该字段）
        conn.execute(
            text(
                "UPDATE pages SET "
                " last_run_status = (SELECT r.status FROM test_runs r WHERE r.page_id = pages.id ORDER BY r.id DESC LIMIT 1),"
                " last_run_at = (SELECT r.finished_at FROM test_runs r WHERE r.page_id = pages.id ORDER BY r.id DESC LIMIT 1),"
                " last_diff_rate = (SELECT r.diff_rate FROM test_runs r WHERE r.page_id = pages.id ORDER BY r.id DESC LIMIT 1)"
                " WHERE last_run_status IS NULL"
            )
        )


def _migrate_storage_dirs() -> None:
    """用例编号 PG-xxx → TC-xxx 后，同步重命名 storage 下的截图目录（幂等）。

    目录名与 page.code 不一致会导致"最新截图"查不到文件（对比三栏空白）。
    映射规则：取目录名中的编号后缀（PG-001 / PG001 / pg_001 → 001），
    找到 code 后缀相同的用例（TC-001）并重命名；找不到则保留原样。
    """
    import re as _re
    import shutil

    from .config import settings

    root = settings.STORAGE_DIR
    if not os.path.isdir(root):
        return
    with engine.begin() as conn:
        rows = conn.execute(text("SELECT code FROM pages")).fetchall()
    codes = [r[0] for r in rows]

    def suffix(code: str) -> str:
        m = _re.search(r"(\d+)\s*$", code)
        return m.group(1) if m else ""

    by_suffix: dict[str, str] = {}
    for c in codes:
        s = suffix(c)
        if s and s not in by_suffix:
            by_suffix[s] = c

    for name in list(os.listdir(root)):
        path = os.path.join(root, name)
        if not os.path.isdir(path) or name in codes:
            continue
        target = by_suffix.get(suffix(name))
        if not target or target == name:
            continue
        dest = os.path.join(root, target)
        if os.path.exists(dest):
            # 目标已存在：把旧目录内容合并进去后移除旧目录
            for sub in os.listdir(path):
                src_file = os.path.join(path, sub)
                dst_file = os.path.join(dest, sub)
                if os.path.isdir(src_file):
                    shutil.copytree(src_file, dst_file, dirs_exist_ok=True)
                elif not os.path.exists(dst_file):
                    shutil.copy2(src_file, dst_file)
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.rename(path, dest)
        print(f"[migrate] storage 目录 {name} -> {target}")


def _migrate_case_codes() -> None:
    """一次性把历史页面编号 PG-xxx 迁移为用例编号 TC-xxx（幂等）。"""
    from datetime import datetime

    with engine.begin() as conn:
        rows = conn.execute(text("SELECT id, code FROM pages WHERE code LIKE 'PG-%'")).fetchall()
        for rid, code in rows:
            new_code = "TC-" + code.split("-", 1)[1]
            exists = conn.execute(
                text("SELECT 1 FROM pages WHERE code = :c AND id <> :i"), {"c": new_code, "i": rid}
            ).first()
            if exists:
                continue
            conn.execute(
                text("UPDATE pages SET code = :c, updated_at = :t WHERE id = :i"),
                {"c": new_code, "i": rid, "t": datetime.now().strftime("%Y-%m-%d %H:%M")},
            )


@app.on_event("startup")
def on_startup():
    # 建表 + 按需种子（已有数据则跳过）；删除 app_run.db 可重置为演示数据
    Base.metadata.create_all(bind=engine)
    _migrate_add_columns()
    _repair_null_fields()
    _migrate_case_codes()
    _migrate_storage_dirs()
    seed()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
