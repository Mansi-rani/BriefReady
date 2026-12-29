"""Prepare a complete, self-contained Vercel deployment directory."""
from pathlib import Path
from shutil import copy2, copytree

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / ".deploy" / "briefready"

# The FastAPI application imports modules across backend/app. Copy the whole
# package so a Vercel cold start cannot fail because a runtime module was omitted.
copytree(ROOT / "backend" / "app", DEST / "backend" / "app", dirs_exist_ok=True)

FRONTEND_FILES = [
    "index.html",
    "styles.css",
    "app.js",
    "field-rules.js",
    "local-extractor.js",
    "cached-example.js",
    "workspace-store.js",
]
for name in FRONTEND_FILES:
    target = DEST / "frontend" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    copy2(ROOT / "frontend" / name, target)

for name in ("main.py", "requirements.txt", ".python-version", "vercel.json"):
    copy2(ROOT / "deploy" / "vercel" / name, DEST / name)

(DEST / "backend" / "__init__.py").write_text("", encoding="utf-8")
print(DEST)
