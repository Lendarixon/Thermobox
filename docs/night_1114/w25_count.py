import re
t = open("docs/store/STEAM_PAGE.md", encoding="utf-8").read()
m = re.search(r"## Short description.*?\n\n> (.*?)\n\n", t, re.S)
s = " ".join(x.lstrip("> ").strip() for x in m.group(1).splitlines())
print(len(s)); print(s)
