import json

with open("house3.json") as f:
    house = json.load(f)

with open("viewer3_template.html") as f:
    tpl = f.read()

data = json.dumps(house)
out = tpl.replace("__HOUSE_JSON__", data)
with open("index3.html", "w") as f:
    f.write(out)
print("index3.html built:", len(out), "bytes")
