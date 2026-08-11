import json

with open("house.json") as f:
    data = f.read()
with open("viewer_template.html") as f:
    html = f.read()

html = html.replace("__HOUSE_JSON__", data)
with open("index.html", "w") as f:
    f.write(html)
print("index.html built:", len(html), "bytes")
