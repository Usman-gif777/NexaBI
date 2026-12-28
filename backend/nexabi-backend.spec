# PyInstaller spec for the desktop backend ("sidecar"). Build with scripts/build_sidecar.py (it names the result for Tauri).
from PyInstaller.utils.hooks import collect_submodules

hidden = (
    collect_submodules("app")
    + collect_submodules("uvicorn")
    + collect_submodules("alembic")
    + collect_submodules("sqlalchemy.dialects.sqlite")
    + ["psycopg", "psycopg_binary", "cryptography", "openpyxl", "xlrd", "pptx", "reportlab", "matplotlib.backends.backend_agg"]
)
a = Analysis(
    ["desktop_main.py"],
    pathex=["."],
    datas=[("migrations", "migrations"), ("alembic.ini", ".")],
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "IPython", "matplotlib.tests", "pandas.tests"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="nexabi-backend", console=True, upx=False, runtime_tmpdir=None,
)
