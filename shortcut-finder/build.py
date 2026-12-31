"""Make the .nvda-addon file from the addon folder."""
import pathlib, re, zipfile
here = pathlib.Path(__file__).parent
version = re.search(r'^version = "(.+?)"', (here / "addon/manifest.ini").read_text(), re.M)[1]
out = here / f"shortcutFinder-{version}.nvda-addon"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted((here / "addon").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            z.write(f, f.relative_to(here / "addon").as_posix())
print(out)
