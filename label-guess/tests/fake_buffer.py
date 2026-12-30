"""A pretend browse mode document built from HTML, shaped like NVDA's virtual buffer text."""
from html.parser import HTMLParser
import controlTypes, textInfos
from textInfos.offsets import Offsets
R = controlTypes.Role
INPUTS = {"radio": R.RADIOBUTTON, "checkbox": R.CHECKBOX, "text": R.EDITABLETEXT, "email": R.EDITABLETEXT, "password": R.PASSWORDEDIT, "submit": R.BUTTON, "button": R.BUTTON}
TAGS = {"div": R.SECTION, "p": R.PARAGRAPH, "td": R.TABLECELL, "tr": R.TABLEROW, "table": R.TABLE, "form": R.FORM, "label": R.LABEL, "span": R.SECTION, "a": R.LINK, "select": R.COMBOBOX, "textarea": R.EDITABLETEXT, "button": R.BUTTON, "b": R.SECTION, "li": R.LISTITEM, "ul": R.LIST}
VOID = {"input", "br", "img", "hr", "meta", "link"}

class Node:
    def __init__(s, field, parent): s.field, s.parent, s.kids = field, parent, []

class Builder(HTMLParser):
    def __init__(s):
        super().__init__(); s.root = Node(None, None); s.cur = s.root; s.n = 0; s.skip = 0
    def node(s, role, **extra):
        s.n += 1
        f = textInfos.ControlField(role=role, controlIdentifier_docHandle="1707254", controlIdentifier_ID=str(-70000 - s.n), **extra)
        nd = Node(f, s.cur); s.cur.kids.append(nd); return nd
    def handle_starttag(s, tag, a):
        a = dict(a)
        if tag in ("script", "style"): s.skip += 1; return
        if tag == "input":
            t = a.get("type", "text")
            if t == "hidden": return
            nd = s.node(INPUTS.get(t, R.EDITABLETEXT), name=a.get("aria-label", ""), states=set())
            nd.kids.append(" ")  # a control takes one character in the buffer
            return
        if tag in VOID or tag not in TAGS: return
        nd = s.node(TAGS[tag], name="", states={controlTypes.State.FOCUSABLE} if tag == "select" else set())
        s.cur = nd
    def handle_endtag(s, tag):
        if tag in ("script", "style"): s.skip -= 1; return
        if tag in VOID or tag not in TAGS: return
        n = s.cur
        while n is not s.root and n.field["role"] != TAGS[tag]: n = n.parent
        if n is not s.root: s.cur = n.parent
    def handle_data(s, d):
        if s.skip or not d.strip(): return
        s.cur.kids.append(" ".join(d.split()) + " ")

class Doc:
    def __init__(s, html):
        b = Builder(); b.feed(html)
        s.events, s.spans, s.fields = [], {}, {}
        s.off = 0; s._walk(b.root); s.length = s.off
    def _walk(s, nd):
        if nd.field is not None:
            st = s.off; s.events.append(("start", nd.field, s.off)); s.fields[int(nd.field["controlIdentifier_ID"])] = nd.field
        for k in nd.kids:
            if isinstance(k, str): s.events.append(("text", k, s.off)); s.off += len(k)
            else: s._walk(k)
        if nd.field is not None:
            s.events.append(("end", nd.field, s.off)); s.spans[int(nd.field["controlIdentifier_ID"])] = (st, s.off)
    def makeTextInfo(s, o): return Info(s, o.startOffset, o.endOffset)

def mark(f, start, end):
    f = textInfos.ControlField(f); f["_startOfNode"] = start; f["_endOfNode"] = end; return f

class Info:
    getControlFieldSpeech = None  # set by the test to the add-on's function
    def copy(s): return Info(s.obj, s._startOffset, s._endOffset)
    def getControlFieldBraille(s, *a): return None
    def getFormatFieldSpeech(s, attrs, attrsCache=None, formatConfig=None, reason=None, unit=None, extraDetail=False, initialFormat=False):
        return textInfos.TextInfo.getFormatFieldSpeech(s, attrs, attrsCache, formatConfig, reason, unit, extraDetail, initialFormat)
    @property
    def text(s): return "".join(x for x in s.getTextWithFields() if isinstance(x, str))
    def __init__(s, doc, a, b): s.obj, s._startOffset, s._endOffset = doc, a, b
    def _getStoryLength(s): return s.obj.length
    def _getOffsetsFromFieldIdentifier(s, dh, ID):
        if not isinstance(ID, int) or not isinstance(dh, int): raise TypeError("NVDA needs numbers here, as the real buffer does")
        return s.obj.spans[ID]
    def getTextWithFields(s, formatConfig=None):
        a, b, d = s._startOffset, s._endOffset, s.obj
        out, open_ = [], []
        for ID, (st, en) in d.spans.items():
            if st < a < en: open_.append((st, ID))
        for st, ID in sorted(open_): out.append(textInfos.FieldCommand("controlStart", mark(d.fields[ID], False, d.spans[ID][1] <= b)))
        depth = []
        for kind, v, off in d.events:
            if kind == "text":
                lo, hi = max(a, off), min(b, off + len(v))
                if lo < hi: out.append(v[lo - off:hi - off])
            elif kind == "start" and a <= off < b:
                out.append(textInfos.FieldCommand("controlStart", mark(v, True, d.spans[int(v["controlIdentifier_ID"])][1] <= b))); depth.append(v)
            elif kind == "end" and a < off <= b:
                if depth and depth[-1] is v: depth.pop()
                elif open_: open_.pop()
                else: continue
                out.append(textInfos.FieldCommand("controlEnd", None))
        out += [textInfos.FieldCommand("controlEnd", None)] * (len(depth) + len(open_))
        return out
