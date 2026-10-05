"""视觉回归测试平台 交付打包：文档 + Allure 报告 + 源码 -> 听冷_视觉回归_Exam.zip

组装目录放在系统临时目录（tempfile.mkdtemp），不再 rmtree 项目内的暂存目录——
批量删除会触发本机 WorkBuddy 的删除保护（阈值 50 次/轮），导致打包无法执行。
zip 以 "w" 模式直接覆盖写入，无需先 os.remove。
"""
import os
import shutil
import tempfile
import zipfile

ROOT = r"C:/Users/Administrator/WorkBuddy/角马"
PROJECT = "视觉回归测试平台"
SRC_PROJECT = os.path.join(ROOT, PROJECT)
DELIVER = os.path.join(SRC_PROJECT, "_deliver")
STAGE = tempfile.mkdtemp(prefix="vrt_exam_")  # 临时组装目录，进程退出后由系统回收
ZIP = os.path.join(ROOT, "听冷_视觉回归_Exam.zip")

os.makedirs(STAGE, exist_ok=True)

# 交付文档
for d in ["01-PRD文档", "02-技术方案", "03-测试报告", "04-AI对话记录"]:
    src = os.path.join(DELIVER, d)
    if os.path.exists(src):
        shutil.copytree(src, os.path.join(STAGE, d), copy_function=shutil.copy2)

# Allure 报告 -> 03-测试报告
allure_src = os.path.join(SRC_PROJECT, "backend", "allure-report")
allure_dst = os.path.join(STAGE, "03-测试报告", "allure-report")
if os.path.exists(allure_dst):
    shutil.rmtree(allure_dst, ignore_errors=True)
if os.path.exists(allure_src):
    shutil.copytree(allure_src, allure_dst, copy_function=shutil.copy2)

# 源代码
src_dst = os.path.join(STAGE, "05-项目源代码")
os.makedirs(src_dst, exist_ok=True)


def ignore_frontend(src, names):
    drop = {"node_modules", "dist", ".vite", "coverage", ".cache"}
    return [n for n in names if n in drop or n.endswith(".log")]


def ignore_backend(src, names):
    drop = {
        ".venv", "__pycache__", "allure-results", "allure-report",
        ".pytest_cache", ".idea", ".git", "storage", "test_storage",
    }
    out = [n for n in names if n in drop]
    out += [n for n in names if n.endswith((".db", ".sqlite3", ".pyc"))]
    out += [n for n in names if "-shm" in n or "-wal" in n]
    return out


shutil.copytree(
    os.path.join(SRC_PROJECT, "frontend"),
    os.path.join(src_dst, "frontend"),
    ignore=ignore_frontend, copy_function=shutil.copy2,
)
shutil.copytree(
    os.path.join(SRC_PROJECT, "backend"),
    os.path.join(src_dst, "backend"),
    ignore=ignore_backend, copy_function=shutil.copy2,
)

for f in [
    "start.bat", "stop.bat", "start_backend.bat", "start_frontend.bat",
    "verify.bat", "verify.py", "verify_services.py",
    "安装启动教程.md",
]:
    s = os.path.join(SRC_PROJECT, f)
    if os.path.exists(s):
        shutil.copy2(s, os.path.join(src_dst, f))

# 统计
total = 0
for dp, dn, fn in os.walk(STAGE):
    for n in fn:
        try:
            total += os.path.getsize(os.path.join(dp, n))
        except OSError:
            pass
print("assembled 听冷_Exam:")
for d in sorted(os.listdir(STAGE)):
    n = sum(len(fs) for _, _, fs in os.walk(os.path.join(STAGE, d)))
    print("  ", d, "files:", n)
print("source size MB:", round(total / 1024 / 1024, 2))

# zip（"w" 模式直接覆盖，无需 os.remove）
with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
    for dp, dn, fn in os.walk(STAGE):
        for n in fn:
            p = os.path.join(dp, n)
            arc = os.path.join("听冷_Exam", os.path.relpath(p, STAGE))
            z.write(p, arc)

size_mb = os.path.getsize(ZIP) / 1024 / 1024
print("ZIP created:", ZIP)
print("entries:", len(z.namelist()))
print("zip size MB:", round(size_mb, 2), "(limit 50MB ->", "OK" if size_mb <= 50 else "OVER!", ")")
print("top-level:", sorted({n.split("/")[0] for n in z.namelist()}))
