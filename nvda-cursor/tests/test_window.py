"""A window with common controls, shown without taking the focus.  Closes by itself after the seconds given."""
import sys, wx
app = wx.App()
f = wx.Frame(None, title="Cursor test window", pos=(60, 60), size=(800, 640))
f.CreateStatusBar(); f.SetStatusText("Status text here")
p = wx.Panel(f); v = wx.BoxSizer(wx.VERTICAL)
h = wx.BoxSizer(wx.HORIZONTAL)
h.Add(wx.StaticText(p, label="Your name:"), 0, wx.ALL, 5); h.Add(wx.TextCtrl(p, value="Test Person"), 0, wx.ALL, 5)
h.Add(wx.StaticText(p, label="Secret:"), 0, wx.ALL, 5); h.Add(wx.TextCtrl(p, value="hidden99", style=wx.TE_PASSWORD), 0, wx.ALL, 5)
c = wx.Choice(p, choices=["Red", "Green"]); c.SetSelection(1); h.Add(c, 0, wx.ALL, 5); v.Add(h)
h = wx.BoxSizer(wx.HORIZONTAL)
k = wx.CheckBox(p, label="Play sounds"); k.SetValue(True); h.Add(k, 0, wx.ALL, 5)
h.Add(wx.CheckBox(p, label="Start with Windows"), 0, wx.ALL, 5)
h.Add(wx.RadioButton(p, label="Small", style=wx.RB_GROUP), 0, wx.ALL, 5); h.Add(wx.RadioButton(p, label="Large"), 0, wx.ALL, 5); v.Add(h)
v.Add(wx.TextCtrl(p, value="First line of notes\nSecond line of notes\n\nFourth line", style=wx.TE_MULTILINE, size=(500, 80)), 0, wx.ALL, 5)
l = wx.ListCtrl(p, style=wx.LC_REPORT, size=(600, 160))
for i, n in enumerate(("File", "Size", "Date")): l.InsertColumn(i, n, width=150)
for i in range(3000):
    l.InsertItem(i, f"file{i}.txt"); l.SetItem(i, 1, f"{i} KB"); l.SetItem(i, 2, "2026-12-20")
l.EnsureVisible(1500); v.Add(l, 0, wx.ALL, 5)
t = wx.TreeCtrl(p, size=(300, 110)); r = t.AddRoot("Computer"); a = t.AppendItem(r, "Drive C"); t.AppendItem(a, "Windows"); t.AppendItem(r, "Drive D"); t.ExpandAll(); v.Add(t, 0, wx.ALL, 5)
h = wx.BoxSizer(wx.HORIZONTAL); h.Add(wx.Button(p, label="&OK")); h.Add(wx.Button(p, label="Cancel")); v.Add(h, 0, wx.ALL, 5)
p.SetSizer(v); f.ShowWithoutActivating(); f.Raise() if False else None
wx.CallLater(int(sys.argv[1]) * 1000, f.Close); app.MainLoop()
