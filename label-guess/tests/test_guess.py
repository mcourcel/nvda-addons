"""Run the label guessing on saved pages, with NVDA's own speech code, without starting NVDA."""
import sys, pathlib
here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import nvda_env
from controlTypes import OutputReason, Role
sys.path.insert(0, str(here.parent / "addon" / "globalPlugins"))
from labelGuess import guess
import labelGuess
from fake_buffer import Doc
import textInfos

import speech.speech as S
import fake_buffer
fake_buffer.Info.getControlFieldSpeech = labelGuess.getControlFieldSpeech

def speak(doc, ID, reason):
    """What NVDA says when browse mode reports this control, as quick navigation does."""
    st, en = doc.spans[ID]
    info = doc.makeTextInfo(textInfos.offsets.Offsets(st, en))
    seq = S.getTextInfoSpeech(info, useCache=False, reason=reason)
    words = [x for x in S._flattenNestedSequences(seq) if isinstance(x, str)] if hasattr(S, "_flattenNestedSequences") else [x for part in seq for x in (part if isinstance(part, list) else [part]) if isinstance(x, str)]
    return " ".join(" ".join(words).split())

def check(name, html, expect):
    doc = Doc(html)
    controls = [ID for ID, f in doc.fields.items() if guess.isTarget(f["role"], f.get("states", ()))]
    bad = 0
    for ID, want in zip(controls, expect):
        got = speak(doc, ID, OutputReason.QUICKNAV)
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + got + ("" if ok else f"   wanted: {want}"))
    if len(controls) != len(expect): print(f"FAIL {len(controls)} controls, expected {len(expect)}"); bad += 1
    print(name, "passed" if not bad else f"{bad} failed"); print()
    return bad

page = (here / "quiz.html").read_text(encoding="utf-8", errors="replace")
doc = Doc(page)
radios = [ID for ID, f in doc.fields.items() if f["role"] == Role.RADIOBUTTON]
print(len(radios), "radio buttons on the quiz page")
quiz = [speak(doc, ID, OutputReason.QUICKNAV) for ID in radios]
for line in quiz: print("  ", line)
import labelGuess as LG
def plain(ID, reason):
    saved = fake_buffer.Info.getControlFieldSpeech
    fake_buffer.Info.getControlFieldSpeech = LG._previous
    try: return speak(doc, ID, reason)
    finally: fake_buffer.Info.getControlFieldSpeech = saved
print("  without the add-on:", plain(radios[4], OutputReason.QUICKNAV))
print("  arrowing onto one (no change):", speak(doc, radios[0], OutputReason.CARET))
print()
bad = 0
for word, line in zip(["Maple", "Oak", "Birch", "Pine", "Three", "Four", "Five", "Six"], quiz, strict=True):
    if line != word + " radio button not checked": print("FAIL", line, "wanted", word); bad += 1
bad += check("small cases", """
<form>
<div>Name: <input type=text></div>
<table><tr><td>Email</td><td><input type=email></td></tr></table>
<p><input type=checkbox> Remember me <input type=checkbox> Stay signed in</p>
<p>Agree? <input type=checkbox></p>
<p><input type=checkbox aria-label="Labelled already"> other words</p>
<div><input type=radio> <a>Link</a> words</div>
<div>Pick <select><option>One</option></select></div>
</form>""", [
    "Name: edit", "table Email edit cell", "Remember me check box not checked", "Stay signed in check box not checked",
    "Agree? check box not checked", "Labelled already check box not checked", "radio button not checked", "Pick combo box One"])
sys.exit(1 if bad else 0)
