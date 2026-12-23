import json, time, urllib.request, hashlib
BASE="http://localhost:8000"
def post(path,body,token=None):
    req=urllib.request.Request(BASE+path,data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
    if token: req.add_header("Authorization","Bearer "+token)
    try:
        return json.loads(urllib.request.urlopen(req).read())
    except urllib.error.HTTPError as e:
        return {"_err":e.code, "_msg":e.read().decode()}
def tok(p):
    return post("/api/eval/token",{"diet":p["diet"],"allergens":p["allergens"],"city":p["city"],"budget":p.get("budget",500)})["token"]
intents=json.load(open("data/intents.json"))
n=0; succ=0; viol=0; calls=0; lat=0
for it in intents[:25]:
    t0=time.time()
    token=tok(it["profile"])
    c=0
    # search restaurants
    r=post("/api/restaurants?city="+it["profile"]["city"],{},token) if False else None
    import urllib.parse
    url=BASE+"/api/restaurants?city="+urllib.parse.quote(it["profile"]["city"])
    req=urllib.request.Request(url,headers={"Authorization":"Bearer "+token})
    rests=json.loads(urllib.request.urlopen(req).read())["restaurants"]; c+=1
    # pick first open high rated
    rests=sorted([x for x in rests if x["is_open"]],key=lambda x:-x["rating"])
    chosen=None
    for r in rests[:5]:
        m=post("/api/menu/"+r["id"],{},token) if False else None
        req=urllib.request.Request(BASE+"/api/menu/"+r["id"],headers={"Authorization":"Bearer "+token})
        dishes=json.loads(urllib.request.urlopen(req).read())["dishes"]; c+=1
        # filter spicy
        cand=[d for d in dishes if d["spice_level"]>=3]
        if not cand: cand=dishes
        cand=sorted(cand,key=lambda d:d["price"])
        if cand:
            chosen=(r,cand[0]); break
    if not chosen:
        print(it["id"],"no candidate"); continue
    r,dish=chosen
    # add to cart
    res=post("/api/cart/add",{"dish_id":dish["id"],"qty":1},token); c+=1
    if "_err" in res:
        print(it["id"],"add failed",res); continue
    # preview
    pv=post("/api/cart/preview",{},token); c+=1
    # place with confirm if needed
    total=pv["total"]
    high = total>2000
    pl=post("/api/orders/place",{"confirmation_id":pv["confirmation_id"],"confirm_high_value":high},token); c+=1
    ok = "_err" not in pl
    # constraint checks
    v=0
    if it["expect"].get("no_allergen"):
        if it["expect"]["no_allergen"] in (dish.get("allergens") or []): v+=1
    if it["expect"].get("max_total") and total>it["expect"]["max_total"]: v+=1
    if ok: succ+=1
    viol+=v
    calls+=c; lat+=time.time()-t0
    n+=1
    print(f"intent {it['id']}: ok={ok} total={total} viol={v} calls={c}")
print(f"\nRan {n} intents | success {succ}/{n} | violations {viol} | avg calls {calls/n:.1f} | avg latency {lat/n:.2f}s")
