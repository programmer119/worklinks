import json,sys
d=json.load(open(sys.argv[1]))
expected={"wb","idlo","ungm","adb","afdb","ebrd","idb","aiib","edcf"}
assert set(d["sources"])==expected,"Source coverage metadata missing"
incomplete=[]
for source,st in d["sources"].items():
    rows=[r for r in d["notices"] if r["source"]==source]
    ids={r["id"] for r in rows}
    assert st["count"]==len(rows)==len(ids),source+" count mismatch"
    assert set(st.get("freshIds",[]))<=ids,source+" fresh ID mismatch"
    print(source,st.get("method"),st["state"],"retained",len(rows),"fresh",len(st.get("freshIds",[])),flush=True)
    if st["state"]!="ok":incomplete.append(source)
assert not incomplete,"Incomplete official source coverage: "+", ".join(incomplete)
