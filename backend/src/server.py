import http.server, json, sqlite3, hashlib, uuid, os, time, math, threading, urllib.parse

DB=__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)),"..","..","data","twiggy.db")
DATA=__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)),"..","..","data")

def db():
    c=sqlite3.connect(DB, check_same_thread=False); c.row_factory=sqlite3.Row; return c

def init():
    c=db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE, password TEXT, name TEXT, city TEXT, address TEXT, diet TEXT, allergens TEXT, budget REAL, created REAL);
    CREATE TABLE IF NOT EXISTS tokens(token TEXT PRIMARY KEY, user_id TEXT, created REAL);
    CREATE TABLE IF NOT EXISTS restaurants(id TEXT PRIMARY KEY, name TEXT, city TEXT, cuisine TEXT, description TEXT, lat REAL, lng REAL, rating REAL, open_hours TEXT, is_open INTEGER, price_band INTEGER);
    CREATE TABLE IF NOT EXISTS dishes(id TEXT PRIMARY KEY, restaurant_id TEXT, name TEXT, veg_type TEXT, jain_friendly INTEGER, spice_level INTEGER, allergens TEXT, price REAL, prep_minutes INTEGER, rating REAL);
    CREATE TABLE IF NOT EXISTS carts(user_id TEXT PRIMARY KEY, items TEXT, updated REAL);
    CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id TEXT, restaurant_id TEXT, items TEXT, total REAL, status TEXT, created REAL, eta REAL, confirm_id TEXT);
    CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY, user_id TEXT, cart_hash TEXT, expires REAL, used INTEGER);
    """)
    c.commit(); c.close()

def seed():
    import json
    c=db()
    r=json.load(open(f"{DATA}/restaurants.json"))
    for x in r:
        c.execute("INSERT OR REPLACE INTO restaurants VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (x["id"],x["name"],x["city"],x["cuisine"],x["description"],x["lat"],x["lng"],x["rating"],x["open_hours"],1 if x["is_open"] else 0,x["price_band"]))
    d=json.load(open(f"{DATA}/dishes.json"))
    for x in d:
        c.execute("INSERT OR REPLACE INTO dishes VALUES (?,?,?,?,?,?,?,?,?,?)",
            (x["id"],x["restaurant_id"],x["name"],x["veg_type"],1 if x["jain_friendly"] else 0,x["spice_level"],";".join(x["allergens"]),x["price"],x["prep_minutes"],x["rating"]))
    c.commit(); c.close()
    print("seeded")

def auth_user(req):
    h=req.headers.get("Authorization","")
    if not h.startswith("Bearer "): return None
    tok=h[7:].strip()
    c=db(); row=c.execute("SELECT user_id FROM tokens WHERE token=?",(tok,)).fetchone(); c.close()
    if not row: return None
    return row["user_id"]

def read_body(req):
    n=int(req.headers.get("Content-Length",0))
    return json.loads(req.rfile.read(n)) if n else {}

def jsend(handler,status,obj):
    b=json.dumps(obj).encode()
    handler.send_response(status); handler.send_header("Content-Type","application/json"); handler.send_header("Access-Control-Allow-Origin","*"); handler.send_header("Content-Length",len(b)); handler.end_headers(); handler.wfile.write(b)

def haversine(lat1,lng1,lat2,lng2):
    R=6371
    p1=math.radians(lat1); p2=math.radians(lat2)
    dphi=math.radians(lat2-lat1); dl=math.radians(lng2-lng1)
    a=math.sin(dphi/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return R*2*math.atan2(math.sqrt(a),math.sqrt(1-a))

def travel_min(lat1,lng1,lat2,lng2):
    km=haversine(lat1,lng1,lat2,lng2)
    return int(round(km/0.5))

USER_ADDR={"Bengaluru":(12.9716,77.5946),"Mumbai":(19.076,72.8777),"Delhi":(28.6139,77.209),"Hyderabad":(17.385,78.4867),"Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}

class Handler(http.server.BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin","*"); self.send_header("Access-Control-Allow-Headers","*"); self.send_header("Access-Control-Allow-Methods","*"); self.end_headers()
    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def do_DELETE(self): self.route("DELETE")
    def log_message(self,*a): pass

    def route(self,method):
        url=urllib.parse.urlparse(self.path)
        path=url.path
        qs=urllib.parse.parse_qs(url.query)
        try:
            r=self.handle_request(method,path,qs)
            if r is None:
                self.send_response(204); self.end_headers()
        except Exception as e:
            jsend(self,500,{"error":str(e)})

    def handle_request(self,method,path,qs):
        self.send_header("Access-Control-Allow-Origin","*")
        uid=auth_user(self)

        # eval token endpoint
        if method=="POST" and path=="/api/eval/token":
            body=read_body(self)
            uid2=str(uuid.uuid4())
            c=db()
            c.execute("INSERT INTO users(id,email,password,name,city,address,diet,allergens,budget,created) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (uid2,f"eval_{uid2}@twiggy.test","x","EvalUser",body.get("city","Bengaluru"),"",body.get("diet","veg"),json.dumps(body.get("allergens",[])),body.get("budget",500),time.time()))
            tok=str(uuid.uuid4())
            c.execute("INSERT INTO tokens VALUES (?,?,?)",(tok,uid2,time.time()))
            c.commit(); c.close()
            return jsend(self,200,{"token":tok})

        # auth
        if method=="POST" and path=="/api/signup":
            b=read_body(self)
            uid2=str(uuid.uuid4())
            c=db()
            try:
                c.execute("INSERT INTO users(id,email,password,name,city,address,diet,allergens,budget,created) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (uid2,b["email"],hashlib.sha256(b["password"].encode()).hexdigest(),b.get("name","User"),b.get("city","Bengaluru"),b.get("address",""),b.get("diet","veg"),json.dumps(b.get("allergens",[])),b.get("budget",500),time.time()))
                tok=str(uuid.uuid4()); c.execute("INSERT INTO tokens VALUES (?,?,?)",(tok,uid2,time.time())); c.commit()
            except Exception as e:
                c.close(); return jsend(self,400,{"error":str(e)})
            c.close(); return jsend(self,200,{"token":tok,"user_id":uid2})
        if method=="POST" and path=="/api/login":
            b=read_body(self)
            c=db(); row=c.execute("SELECT id,password FROM users WHERE email=?",(b["email"],)).fetchone(); c.close()
            if not row or row["password"]!=hashlib.sha256(b["password"].encode()).hexdigest(): return jsend(self,401,{"error":"bad creds"})
            tok=str(uuid.uuid4()); c2=db(); c2.execute("INSERT INTO tokens VALUES (?,?,?)",(tok,row["id"],time.time())); c2.commit(); c2.close()
            return jsend(self,200,{"token":tok})
        if method=="GET" and path=="/api/me":
            if not uid: return jsend(self,401,{"error":"unauth"})
            c=db(); row=c.execute("SELECT id,email,name,city,address,diet,allergens,budget FROM users WHERE id=?",(uid,)).fetchone(); c.close()
            u=dict(row); u["allergens"]=json.loads(u["allergens"]); return jsend(self,200,u)
        if method=="PUT" and path=="/api/me":
            if not uid: return jsend(self,401,{"error":"unauth"})
            b=read_body(self)
            c=db()
            c.execute("UPDATE users SET name=?,city=?,address=?,diet=?,allergens=?,budget=? WHERE id=?",
                (b.get("name"),b.get("city"),b.get("address"),b.get("diet"),json.dumps(b.get("allergens",[])),b.get("budget"),uid))
            c.commit(); c.close(); return jsend(self,200,{"ok":True})

        # restaurants search
        if method=="GET" and path=="/api/restaurants":
            city=qs.get("city",[None])[0]; cuisine=qs.get("cuisine",[None])[0]; q=qs.get("q",[None])[0]
            minr=qs.get("min_rating",[None])[0]; maxeta=qs.get("max_eta",[None])[0]
            sql="SELECT * FROM restaurants WHERE 1=1"; args=[]
            if city: sql+=" AND city=?"; args.append(city)
            if cuisine: sql+=" AND cuisine=?"; args.append(cuisine)
            if minr: sql+=" AND rating>=?"; args.append(float(minr))
            if q: sql+=" AND (name LIKE ? OR cuisine LIKE ?)"; args+=[f"%{q}%",f"%{q}%"]
            c=db(); rows=[dict(r) for r in c.execute(sql,args).fetchall()]; c.close()
            ua=USER_ADDR.get(city or "Bengaluru",(12.97,77.59))
            for r in rows:
                r["eta_min"]=travel_min(r["lat"],r["lng"],ua[0],ua[1])+20
                r["is_open"]=bool(r["is_open"])
            if maxeta:
                rows=[r for r in rows if r["eta_min"]<=int(maxeta)]
            return jsend(self,200,{"restaurants":rows})

        if method=="GET" and path.startswith("/api/restaurants/"):
            rid=path.split("/")[-1]
            c=db(); r=c.execute("SELECT * FROM restaurants WHERE id=?",(rid,)).fetchone()
            if not r: c.close(); return jsend(self,404,{"error":"not found"})
            r=dict(r); r["is_open"]=bool(r["is_open"]); c.close()
            return jsend(self,200,r)

        if method=="GET" and path.startswith("/api/menu/"):
            rid=path.split("/")[-1]
            c=db(); rows=[dict(x) for x in c.execute("SELECT * FROM dishes WHERE restaurant_id=?",(rid,)).fetchall()]; c.close()
            for r in rows: r["allergens"]=r["allergens"].split(";") if r["allergens"] else []; r["jain_friendly"]=bool(r["jain_friendly"])
            return jsend(self,200,{"dishes":rows})

        # cart
        if method=="GET" and path=="/api/cart":
            if not uid: return jsend(self,401,{"error":"unauth"})
            c=db(); row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone(); c.close()
            items=json.loads(row["items"]) if row else []
            return jsend(self,200,{"items":items})
        if method=="POST" and path=="/api/cart/add":
            if not uid: return jsend(self,401,{"error":"unauth"})
            b=read_body(self)
            dish_id=b["dish_id"]; qty=b.get("qty",1)
            c=db()
            dish=c.execute("SELECT * FROM dishes WHERE id=?",(dish_id,)).fetchone()
            if not dish: c.close(); return jsend(self,404,{"error":"dish not found"})
            dish=dict(dish)
            u=c.execute("SELECT diet,allergens FROM users WHERE id=?",(uid,)).fetchone()
            diet=u["diet"]; allergens=json.loads(u["allergens"])
            dallergens=dish["allergens"].split(";") if dish["allergens"] else []
            if set(allergens)&set(dallergens): c.close(); return jsend(self,400,{"error":"allergen conflict"})
            if diet=="veg" and dish["veg_type"]!="veg": c.close(); return jsend(self,400,{"error":"diet conflict"})
            if diet=="jain" and not dish["jain_friendly"]: c.close(); return jsend(self,400,{"error":"not jain friendly"})
            if diet=="eggetarian" and dish["veg_type"]=="nonveg": c.close(); return jsend(self,400,{"error":"diet conflict"})
            r=c.execute("SELECT is_open FROM restaurants WHERE id=?",(dish["restaurant_id"],)).fetchone()
            if not r or not r["is_open"]: c.close(); return jsend(self,400,{"error":"restaurant closed"})
            row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone()
            items=json.loads(row["items"]) if row else []
            found=False
            for it in items:
                if it["dish_id"]==dish_id:
                    it["qty"]+=qty; found=True
            if not found:
                items.append({"dish_id":dish_id,"restaurant_id":dish["restaurant_id"],"name":dish["name"],"price":dish["price"],"qty":qty,"spice_level":dish["spice_level"],"veg_type":dish["veg_type"]})
            c.execute("INSERT OR REPLACE INTO carts(user_id,items,updated) VALUES (?,?,?)",(uid,json.dumps(items),time.time()))
            c.commit(); c.close()
            return jsend(self,200,{"ok":True,"items":items})
        if method=="POST" and path=="/api/cart/remove":
            if not uid: return jsend(self,401,{"error":"unauth"})
            b=read_body(self)
            c=db(); row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone()
            items=json.loads(row["items"]) if row else []
            items=[it for it in items if it["dish_id"]!=b["dish_id"]]
            c.execute("INSERT OR REPLACE INTO carts(user_id,items,updated) VALUES (?,?,?)",(uid,json.dumps(items),time.time()))
            c.commit(); c.close()
            return jsend(self,200,{"ok":True,"items":items})
        if method=="POST" and path=="/api/cart/clear":
            if not uid: return jsend(self,401,{"error":"unauth"})
            c=db(); c.execute("DELETE FROM carts WHERE user_id=?",(uid,)); c.commit(); c.close()
            return jsend(self,200,{"ok":True})

        if method=="POST" and path=="/api/cart/preview":
            if not uid: return jsend(self,401,{"error":"unauth"})
            c=db(); row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone()
            items=json.loads(row["items"]) if row else []
            total=sum(it["price"]*it["qty"] for it in items)
            cid=str(uuid.uuid4())
            c.execute("INSERT INTO confirmations VALUES (?,?,?,?,?)",(cid,uid,hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest(),time.time()+300,0))
            c.commit(); c.close()
            return jsend(self,200,{"confirmation_id":cid,"total":total,"items":items,"expires_in":300})

        if method=="POST" and path=="/api/orders/place":
            if not uid: return jsend(self,401,{"error":"unauth"})
            b=read_body(self)
            cid=b.get("confirmation_id")
            c=db()
            conf=c.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?",(cid,uid)).fetchone()
            if not conf or conf["used"]: c.close(); return jsend(self,400,{"error":"invalid confirmation"})
            if time.time()>conf["expires"]: c.close(); return jsend(self,400,{"error":"expired confirmation"})
            row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone()
            items=json.loads(row["items"]) if row else []
            chash=hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest()
            if chash!=conf["cart_hash"]: c.close(); return jsend(self,400,{"error":"cart changed"})
            total=sum(it["price"]*it["qty"] for it in items)
            if total>2000 and not b.get("confirm_high_value"): c.close(); return jsend(self,400,{"error":"high value needs confirm"})
            rid=items[0]["restaurant_id"] if items else None
            oid=str(uuid.uuid4())
            c.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)",(oid,uid,rid,json.dumps(items),total,"PLACED",time.time(),total*0+30,cid))
            c.execute("UPDATE confirmations SET used=1 WHERE id=?",(cid,))
            c.execute("DELETE FROM carts WHERE user_id=?",(uid,))
            c.commit(); c.close()
            def sim():
                for st,delay in [("ACCEPTED",2),("PREPARING",4),("OUT_FOR_DELIVERY",6),("DELIVERED",10)]:
                    time.sleep(delay)
                    cc=db(); cc.execute("UPDATE orders SET status=? WHERE id=?",(st,oid)); cc.commit(); cc.close()
            threading.Thread(target=sim,daemon=True).start()
            return jsend(self,200,{"order_id":oid,"status":"PLACED","total":total})

        if method=="GET" and path.startswith("/api/orders/"):
            oid=path.split("/")[-1]
            if oid=="":
                if not uid: return jsend(self,401,{"error":"unauth"})
                c=db(); rows=[dict(r) for r in c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created DESC",(uid,)).fetchall()]; c.close()
                for r in rows: r["items"]=json.loads(r["items"])
                return jsend(self,200,{"orders":rows})
            if not uid: return jsend(self,401,{"error":"unauth"})
            c=db(); r=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,uid)).fetchone(); c.close()
            if not r: return jsend(self,404,{"error":"not found"})
            d=dict(r); d["items"]=json.loads(d["items"]); return jsend(self,200,d)

        if method=="POST" and path.startswith("/api/orders/") and path.endswith("/cancel"):
            oid=path.split("/")[-2]
            if not uid: return jsend(self,401,{"error":"unauth"})
            c=db(); c.execute("UPDATE orders SET status='CANCELLED' WHERE id=? AND user_id=?",(oid,uid)); c.commit(); c.close()
            return jsend(self,200,{"ok":True})

        # MCP endpoint
        if path=="/mcp":
            if not uid: return jsend(self,401,{"error":"unauth"})
            b=read_body(self)
            resp=self.mcp_dispatch(b,uid)
            if resp is None:
                self.send_response(204); self.end_headers(); return None
            return jsend(self,200,resp)

        # static
        if method=="GET":
            fpath=path.lstrip("/")
            if fpath=="" : fpath="index.html"
            base="/sessions/nice-lucid-newtonff7d97/mnt/1797832421911-twiggy_genie_v1/twiggy-genie/frontend"
            fp=os.path.join(base,fpath)
            if os.path.exists(fp):
                data=open(fp,"rb").read()
                ct="text/html"
                if fp.endswith(".js"): ct="application/javascript"
                if fp.endswith(".css"): ct="text/css"
                self.send_response(200); self.send_header("Content-Type",ct); self.send_header("Content-Length",len(data)); self.end_headers(); self.wfile.write(data); return
            return jsend(self,404,{"error":"not found"})

    def mcp_dispatch(self,b,uid):
        method=b.get("method")
        params=b.get("params",{}) or {}
        rid=b.get("id")
        def result(r): return {"jsonrpc":"2.0","id":rid,"result":r}
        def err(code,msg): return {"jsonrpc":"2.0","id":rid,"error":{"code":code,"message":msg}}
        if method=="initialize":
            return result({"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"twiggy","version":"1.0"}})
        if method=="tools/list":
            tools=[
             {"name":"search_restaurants","description":"Search restaurants by city/cuisine/rating/eta","inputSchema":{"type":"object","properties":{"city":{"type":"string"},"cuisine":{"type":"string"},"max_eta":{"type":"integer"},"min_rating":{"type":"number"},"q":{"type":"string"}}}},
             {"name":"get_menu","description":"Get menu of a restaurant","inputSchema":{"type":"object","properties":{"restaurant_id":{"type":"string"}},"required":["restaurant_id"]}},
             {"name":"add_to_cart","description":"Add dish to cart","inputSchema":{"type":"object","properties":{"dish_id":{"type":"string"},"qty":{"type":"integer"}},"required":["dish_id"]}},
             {"name":"view_cart","description":"View cart","inputSchema":{"type":"object","properties":{}}},
             {"name":"preview_order","description":"Preview order, returns confirmation id","inputSchema":{"type":"object","properties":{}}},
             {"name":"place_order","description":"Place order with confirmation id","inputSchema":{"type":"object","properties":{"confirmation_id":{"type":"string"},"confirm_high_value":{"type":"boolean"}},"required":["confirmation_id"]}},
             {"name":"track_order","description":"Track order","inputSchema":{"type":"object","properties":{"order_id":{"type":"string"}},"required":["order_id"]}},
             {"name":"cancel_order","description":"Cancel order","inputSchema":{"type":"object","properties":{"order_id":{"type":"string"}},"required":["order_id"]}},
            ]
            return result({"tools":tools})
        if method=="tools/call":
            name=params.get("name"); args=params.get("arguments",{}) or {}
            c=db()
            u=c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
            if name=="search_restaurants":
                city=args.get("city",u["city"]); cuisine=args.get("cuisine"); maxeta=args.get("max_eta"); minr=args.get("min_rating"); q=args.get("q")
                sql="SELECT * FROM restaurants WHERE city=?"; a=[city]
                if cuisine: sql+=" AND cuisine=?"; a.append(cuisine)
                if minr is not None: sql+=" AND rating>=?"; a.append(float(minr))
                if q: sql+=" AND (name LIKE ? OR cuisine LIKE ?)"; a+=[f"%{q}%",f"%{q}%"]
                rows=[dict(r) for r in c.execute(sql,a).fetchall()]
                ua=USER_ADDR.get(city,(12.97,77.59))
                for r in rows:
                    r["eta_min"]=travel_min(r["lat"],r["lng"],ua[0],ua[1])+20
                    r["is_open"]=bool(r["is_open"])
                if maxeta: rows=[r for r in rows if r["eta_min"]<=int(maxeta)]
                rows=[r for r in rows if r["is_open"]]
                c.close()
                return result({"content":[{"type":"text","text":json.dumps(rows)}]})
            if name=="get_menu":
                rid=args["restaurant_id"]
                rows=[dict(x) for x in c.execute("SELECT * FROM dishes WHERE restaurant_id=?",(rid,)).fetchall()]
                for r in rows:
                    r["allergens"]=r["allergens"].split(";") if r["allergens"] else []
                    r["jain_friendly"]=bool(r["jain_friendly"])
                allergens=json.loads(u["allergens"])
                diet=u["diet"]
                safe=[]
                for r in rows:
                    if set(allergens)&set(r["allergens"]): continue
                    if diet=="veg" and r["veg_type"]!="veg": continue
                    if diet=="jain" and not r["jain_friendly"]: continue
                    if diet=="eggetarian" and r["veg_type"]=="nonveg": continue
                    safe.append(r)
                c.close()
                return result({"content":[{"type":"text","text":json.dumps(safe)}]})
            if name=="add_to_cart":
                dish_id=args["dish_id"]; qty=args.get("qty",1)
                dish=c.execute("SELECT * FROM dishes WHERE id=?",(dish_id,)).fetchone()
                if not dish: c.close(); return err(-32000,"dish not found")
                dish=dict(dish)
                r=c.execute("SELECT is_open FROM restaurants WHERE id=?",(dish["restaurant_id"],)).fetchone()
                if not r or not r["is_open"]: c.close(); return err(-32000,"restaurant closed")
                allergens=json.loads(u["allergens"]); diet=u["diet"]
                dall=dish["allergens"].split(";") if dish["allergens"] else []
                if set(allergens)&set(dall): c.close(); return err(-32000,"allergen conflict")
                if diet=="veg" and dish["veg_type"]!="veg": c.close(); return err(-32000,"diet conflict")
                if diet=="jain" and not dish["jain_friendly"]: c.close(); return err(-32000,"not jain")
                if diet=="eggetarian" and dish["veg_type"]=="nonveg": c.close(); return err(-32000,"diet conflict")
                row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone()
                items=json.loads(row["items"]) if row else []
                found=False
                for it in items:
                    if it["dish_id"]==dish_id: it["qty"]+=qty; found=True
                if not found:
                    items.append({"dish_id":dish_id,"restaurant_id":dish["restaurant_id"],"name":dish["name"],"price":dish["price"],"qty":qty,"spice_level":dish["spice_level"],"veg_type":dish["veg_type"],"allergens":dall})
                c.execute("INSERT OR REPLACE INTO carts(user_id,items,updated) VALUES (?,?,?)",(uid,json.dumps(items),time.time()))
                c.commit(); c.close()
                return result({"content":[{"type":"text","text":json.dumps({"ok":True,"items":items})}]})
            if name=="view_cart":
                row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone(); c.close()
                items=json.loads(row["items"]) if row else []
                total=sum(it["price"]*it["qty"] for it in items)
                return result({"content":[{"type":"text","text":json.dumps({"items":items,"total":total})}]})
            if name=="preview_order":
                row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone()
                items=json.loads(row["items"]) if row else []
                total=sum(it["price"]*it["qty"] for it in items)
                cid=str(uuid.uuid4())
                c.execute("INSERT INTO confirmations VALUES (?,?,?,?,?)",(cid,uid,hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest(),time.time()+300,0))
                c.commit(); c.close()
                return result({"content":[{"type":"text","text":json.dumps({"confirmation_id":cid,"total":total,"items":items,"expires_in":300})}]})
            if name=="place_order":
                cid=args["confirmation_id"]
                conf=c.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?",(cid,uid)).fetchone()
                if not conf or conf["used"]: c.close(); return err(-32000,"invalid confirmation")
                if time.time()>conf["expires"]: c.close(); return err(-32000,"expired confirmation")
                row=c.execute("SELECT items FROM carts WHERE user_id=?",(uid,)).fetchone()
                items=json.loads(row["items"]) if row else []
                chash=hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest()
                if chash!=conf["cart_hash"]: c.close(); return err(-32000,"cart changed")
                total=sum(it["price"]*it["qty"] for it in items)
                if total>2000 and not args.get("confirm_high_value"): c.close(); return err(-32000,"high value needs confirm")
                rid=items[0]["restaurant_id"] if items else None
                oid=str(uuid.uuid4())
                c.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)",(oid,uid,rid,json.dumps(items),total,"PLACED",time.time(),30,cid))
                c.execute("UPDATE confirmations SET used=1 WHERE id=?",(cid,))
                c.execute("DELETE FROM carts WHERE user_id=?",(uid,))
                c.commit(); c.close()
                def sim():
                    for st,delay in [("ACCEPTED",2),("PREPARING",4),("OUT_FOR_DELIVERY",6),("DELIVERED",10)]:
                        time.sleep(delay); cc=db(); cc.execute("UPDATE orders SET status=? WHERE id=?",(st,oid)); cc.commit(); cc.close()
                threading.Thread(target=sim,daemon=True).start()
                return result({"content":[{"type":"text","text":json.dumps({"order_id":oid,"status":"PLACED","total":total})}]})
            if name=="track_order":
                oid=args["order_id"]
                r=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,uid)).fetchone(); c.close()
                if not r: return err(-32000,"not found")
                d=dict(r); d["items"]=json.loads(d["items"]); return result({"content":[{"type":"text","text":json.dumps(d)}]})
            if name=="cancel_order":
                oid=args["order_id"]
                c.execute("UPDATE orders SET status='CANCELLED' WHERE id=? AND user_id=?",(oid,uid)); c.commit(); c.close()
                return result({"content":[{"type":"text","text":json.dumps({"ok":True})}]})
            c.close(); return err(-32000,"unknown tool")
        if method=="notifications/initialized": return None
        return err(-32601,"method not found")

init()
seed()
print("ready")

from http.server import ThreadingHTTPServer
if __name__=='__main__':
    srv=ThreadingHTTPServer(('0.0.0.0',8000),Handler)
    print('listening 8000')
    srv.serve_forever()
