import os, re, zipfile
root = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(root, "addon")
version = re.search(r'^version = "(.+)"', open(os.path.join(src, "manifest.ini"), encoding="utf-8").read(), re.M)[1]
out = os.path.join(root, f"brailleEmojiNames-{version}.nvda-addon")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
	for folder, dirs, files in os.walk(src):
		dirs[:] = [d for d in dirs if d != "__pycache__"]
		for f in files:
			p = os.path.join(folder, f)
			z.write(p, os.path.relpath(p, src).replace(os.sep, "/"))
print(out)
