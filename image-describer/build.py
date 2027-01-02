"""Makes the .nvda-addon file."""
import os, re, zipfile
here = os.path.dirname(os.path.abspath(__file__))
addon = os.path.join(here, "addon")
version = re.search(r"^version = (.+)$", open(os.path.join(addon, "manifest.ini")).read(), re.M)[1]
out = os.path.join(here, f"imageDescriber-{version}.nvda-addon")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
	for folder, dirs, files in os.walk(addon):
		dirs[:] = [d for d in dirs if d != "__pycache__"]
		for name in files:
			full = os.path.join(folder, name)
			z.write(full, os.path.relpath(full, addon).replace("\\", "/"))
print(out)
