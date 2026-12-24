import ast
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKIP = {"node_modules", ".venv", "venv", "__pycache__", ".git", "dist", ".next", "logs"}
def texts(suffixes):
    out = {}
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in suffixes and not (set(p.parts) & SKIP) and p.stat().st_size < 300000:
            out[str(p.relative_to(ROOT))] = p.read_text(errors="ignore")
    return out
SECRET = re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}")

def test_python_files_parse():
    pys = texts({".py"})
    assert pys, "expected at least one .py file"
    for name, src in pys.items():
        ast.parse(src, filename=name)

def test_referenced_env_vars_documented():
    env_example = ROOT / ".env.example"
    assert env_example.exists(), "missing .env.example"
    documented = set(re.findall(r"^([A-Z_][A-Z0-9_]*)\s*=", env_example.read_text(), re.MULTILINE))
    used = set()
    pat = re.compile(r"(?:getenv|environ\.get|environ\[)\s*\(?\s*[\"']([A-Z_][A-Z0-9_]*)[\"']")
    for src in texts({".py"}).values():
        used |= set(pat.findall(src))
    missing = used - documented
    assert not missing, f"env vars missing from .env.example: {sorted(missing)}"

def test_no_hardcoded_secrets():
    for name, src in texts({".py", ".md", ".txt"}).items():
        assert not SECRET.search(src), f"token-like secret in {name}"
    assert (ROOT / "LICENSE").exists()
    assert (ROOT / "README.md").stat().st_size > 400
