import asyncio, json, secrets, urllib.request, sys, os, subprocess
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); BASE = os.environ.get("CONTOUR_URL", "http://localhost:8765/index.html"); SHOTS = os.path.join(HERE, "shots") + "/"; import os; os.makedirs(SHOTS, exist_ok=True)
CLOUD = 'window.PIXORA_CLOUD={"apiKey":"fake-api-key","authDomain":"localhost","projectId":"pixora-bca1f","appId":"1:1:web:1","emulator":{"fs":8085,"auth":9099}};'
OFF = open(os.path.join(HERE, "off1.json")).read()
Y4M = "/tmp/contour-barcode.y4m"
if not os.path.exists(Y4M): subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-i", os.path.join(HERE, "barcode-scene.jpg"), "-t", "4", "-r", "15", "-pix_fmt", "yuv420p", "-vf", "scale=1280:720", Y4M], check=True)
def ean():
    d=[secrets.randbelow(10) for _ in range(12)]; s=sum(v*(3 if i%2 else 1) for i,v in enumerate(d)); return "".join(map(str,d))+str((10-s%10)%10)
NEWCODE = ean(); PW = "Tst-" + secrets.token_urlsafe(12); PASS = "".join(secrets.choice("0123456789") for _ in range(4))
log = []; fails = []
def ok(name, cond, extra=""):
    (log if cond else fails).append(name); print(("PASS " if cond else "FAIL ") + name + (" | " + str(extra)[:220] if extra else ""), flush=True)
async def setup(ctx):
    async def cloud(route): await route.fulfill(status=200, content_type="application/javascript", body=CLOUD)
    async def off(route):
        u = route.request.url
        if "3017620422003" in u: await route.fulfill(status=200, content_type="application/json", body=OFF)
        else: await route.fulfill(status=404, content_type="application/json", body='{"status":0}')
    await ctx.route("**/data/cloud.js", cloud); await ctx.route("https://world.openfoodfacts.org/**", off)
async def page_for(b):
    ctx = await b.new_context(viewport={"width":390,"height":844}, permissions=["camera"], service_workers="block", device_scale_factor=2)
    await setup(ctx); p = await ctx.new_page(); errs = []
    p.on("pageerror", lambda e: errs.append(str(e))); p.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" and "favicon" not in m.text else None)
    await p.goto(BASE); await p.wait_for_timeout(1500); return p, errs
async def submit(p, form): await p.eval_on_selector(f'form[data-form="{form}"]', "f => f.requestSubmit()")
async def text(p, sel):
    try: return (await p.inner_text(sel, timeout=3000)).replace("\n", " ")
    except Exception: return ""
async def shot(p, n): await p.wait_for_timeout(400); await p.screenshot(path=SHOTS + n + ".png")
async def signup(p, name, email, trainer=False):
    if await p.locator('[data-act=authtab][data-v=signup]').count(): await p.click('[data-act=authtab][data-v=signup]')
    if trainer: await p.click('[data-act=authrole][data-v=trainer]')
    await p.fill("#a-name", name); await p.fill("#a-email", email); await p.fill("#a-pw", PW); await p.check("#a-age"); await submit(p, "auth")
    await p.wait_for_selector("#v-p1", timeout=20000); await shot(p, ("t" if trainer else "m") + "01_passcode")
    await p.fill("#v-p1", PASS)
    if await p.locator("#v-p2").count(): await p.fill("#v-p2", PASS)
    await submit(p, "vault"); await p.wait_for_selector("#v-p1", state="detached", timeout=30000); await p.wait_for_timeout(1500)
async def onboard(p):
    await p.wait_for_selector(".ob", timeout=15000); await shot(p, "m02_setup_welcome")
    await p.click("[data-act=ob-next]"); await p.click("[data-act=ob-next]")
    await p.click("[data-act=ob-pick][data-k=goal][data-v=lose]"); await p.wait_for_timeout(500)
    await p.click("[data-act=ob-pick][data-k=sex][data-v=m]"); await p.fill("#ob-age", "34"); await p.click("[data-act=ob-next]")
    await p.click("[data-act=ob-units][data-v=metric]"); await p.fill("#ob-h", "172"); await p.fill("#ob-w", "86"); await shot(p, "m03_setup_body"); await p.click("[data-act=ob-next]")
    await p.click('[data-act=ob-pick][data-k=activity][data-v="1.375"]'); await p.wait_for_timeout(500)
    await p.fill("#ob-goal", "76"); await p.click("[data-act=ob-next]")
    await p.click("#view g[data-region=belly]"); await p.click("#view g[data-region=arms] path >> nth=0"); await p.click("[data-act=ob-next]")
    await p.click("[data-act=ob-skip]"); await shot(p, "m04_setup_plan"); await p.click("[data-act=ob-next]"); await p.wait_for_timeout(1500)
async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream","--use-file-for-fake-video-capture="+Y4M])
        m, merr = await page_for(b); me = f"member.{secrets.token_hex(3)}@example.test"; te = f"trainer.{secrets.token_hex(3)}@example.test"
        await shot(m, "m00_gate"); await signup(m, "Sam Tester", me); await onboard(m)
        ok("member lands on Home after setup", "Good" in await text(m, "#view h1"), await text(m, "#view h1"))
        await shot(m, "m05_home")
        if await m.locator("[data-act=ck]").count():
            await m.click('[data-act=ck][data-k=sleep][data-v="7"]'); await m.click('[data-act=ck][data-k=energy][data-v="4"]')
        # food: search + add
        await m.click("[data-tab=today]"); await shot(m, "m06_food_empty")
        await m.click("[data-act=addfood][data-meal=Breakfast]"); await m.fill("#food-q", "oatmeal"); await m.wait_for_timeout(400)
        await m.click("#food-list [data-act=pickfood] >> nth=0"); await m.wait_for_timeout(600)
        if await m.locator("#sheet.open").count(): await m.click("[data-act=close]")
        await m.wait_for_timeout(800); ent = await text(m, "#view .meal")
        ok("food logged from search", "kcal" in ent, ent[:120])
        # barcode via fake camera
        await m.click("[data-tab=check]"); await m.click("[data-act=chk-scan]"); await m.wait_for_timeout(500); await shot(m, "m07_scanner")
        try: await m.wait_for_selector("#view .ingr", timeout=20000); got = True
        except Exception: got = False
        ok("live camera barcode scan finds the product", got, await text(m, "#view .card h2"))
        await shot(m, "m08_product")
        hs = await m.evaluate("($('#hs-card') || {}).textContent || ''")
        ok("product shows a health score with its additives", "Health score" in hs and "E322" in hs and "Nutri-Score E" in hs, hs[:200])
        ok("product saved to the shared list with additive names and category", await m.evaluate("(async () => { const d = await fdb.doc(APP + '/products/3017620422003').get(); const x = d.data() || {}; return JSON.stringify([x.adds, x.cat]); })()") == '[["e322"],"spreads|sweet-spreads|hazelnut-spreads"]', await m.evaluate("(async () => { const d = await fdb.doc(APP + '/products/3017620422003').get(); return JSON.stringify(d.data() && [d.data().adds, d.data().cat]); })()"))
        # not found -> add product with photo
        await m.fill("#chk-code", NEWCODE); await submit(m, "chk"); await m.wait_for_timeout(2500)
        ok("unknown barcode offers add link", "Add this product" in await text(m, ".nfadd"), await text(m, "#chk-msg"))
        await m.click(".nfadd [data-act=np-open]"); await m.fill("#np-name", "Maple oat bar"); await m.fill("#np-brand", "Nature Valley"); await m.fill("#np-serv", "1 bar (35 g)"); await m.fill("#np-sg", "35")
        await m.fill("#np-kcal", "150"); await m.fill("#np-p", "3"); await m.fill("#np-c", "22"); await m.fill("#np-f", "6"); await m.fill("#np-na", "95"); await m.fill("#np-ing", "Whole grain oats, sugar, canola oil, almonds, honey")
        await m.set_input_files("#np-photo", os.path.join(HERE, "barcode-scene.jpg")); await m.wait_for_timeout(1200); await shot(m, "m09_add_product")
        await submit(m, "newprod"); await m.wait_for_timeout(3500); await shot(m, "m10_product_saved")
        ok("member product saved and shown", "Maple oat bar" in await text(m, "#view .card h2"), await text(m, "#toast"))
        ok("product photo shown", await m.locator("#view .pphoto img").count() > 0)
        # exercise + fasting + recipe
        await m.click("[data-tab=today]"); await m.click("[data-act=act-open]"); await m.click('[data-act=act-pick][data-i="1"]'); await m.fill("#act-min", "40"); await submit(m, "act"); await m.wait_for_timeout(500)
        ok("exercise logged", "kcal burned" in await text(m, "#view"), "")
        await m.click("[data-act=addfood][data-meal=Dinner]"); await m.click("[data-act=rc-open]"); await m.fill("#rc-name", "Chicken curry"); await m.fill("#rc-serves", "4")
        await m.fill("#rc-q", "chicken breast"); await m.wait_for_timeout(300); await m.click("#rc-hits [data-act=rc-add] >> nth=0")
        await m.fill("#rc-q", "basmati"); await m.wait_for_timeout(300); await m.click("#rc-hits [data-act=rc-add] >> nth=0"); await shot(m, "m11_recipe"); await m.click("[data-act=rc-save]"); await m.wait_for_timeout(800)
        ok("recipe portion logged", "Chicken curry" in await text(m, "#view"), "")
        await shot(m, "m12_food_day")
        # guided workout
        await m.click("[data-tab=focus]"); await shot(m, "m13_plan")
        if await m.locator("[data-act=wk-start]").count():
            await m.click("[data-act=wk-start]"); await m.check("[data-wk] >> nth=0"); await shot(m, "m14_workout"); await m.click("[data-act=wk-finish]"); await m.wait_for_timeout(500)
            await m.click("[data-tab=focus]"); await m.wait_for_timeout(500); rc = await text(m, "#rec-card"); await m.locator("#rec-card").screenshot(path=SHOTS + "m14b_recovery.png")
            ok("recovery map shows what was just worked", "Muscle recovery" in rc and "% recovered" in rc and await m.locator("#rec-card .rg.f-watch, #rec-card .rg.f-high").count() > 0, rc[:200])
            await m.click("[data-tab=focus]")
            ok("workout finished", "Undo" in await text(m, "#view"), "")
        await m.click("[data-act=pe-open]"); await m.fill("#pe-t", "Core day"); await m.fill("#pe-q", "plank"); await m.wait_for_timeout(300)
        await m.click("#pe-hits [data-act=pe-add] >> nth=0"); await shot(m, "m14b_plan_editor"); await m.click("[data-act=pe-save]"); await m.wait_for_timeout(500)
        ok("own week saved and shown", "Core day" in await text(m, "#view") and "Your own plan" in await text(m, "#view"), "")
        # body tab
        await m.click("[data-tab=scan]"); await m.wait_for_timeout(500); await shot(m, "m15_body")
        await m.click("#view g[data-region=belly]"); await m.wait_for_timeout(400); await shot(m, "m16_part"); await m.click("[data-act=close]")
        # cloud data encrypted?
        doc = json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8085/emulator/v1/projects/pixora-bca1f:resetSecurityRules", method="GET")).read() or b"{}") if False else None
        # trainer
        b2ctx = None; t, terr = await page_for(b); await signup(t, "Mike Coach", te, trainer=True); await t.wait_for_timeout(2000); await shot(t, "t02_clients_unverified")
        codes = json.loads(urllib.request.urlopen("http://127.0.0.1:9099/emulator/v1/projects/pixora-bca1f/oobCodes").read())["oobCodes"]
        link = [c for c in codes if c["email"] == te and c["requestType"] == "VERIFY_EMAIL"]
        ok("verification email sent to trainer", bool(link), len(codes))
        if link: urllib.request.urlopen(link[-1]["oobLink"]).read()
        await t.evaluate("vfAuto = 0; document.dispatchEvent(new Event('visibilitychange'))"); await t.wait_for_timeout(3000)
        ok("trainer's confirmed email is picked up without tapping anything", await t.evaluate("cuser.emailVerified") and "Confirm your email first" not in await text(t, "#view") and await t.evaluate("(async () => (await fdb.doc('directory/' + cuser.email.toLowerCase()).get()).data().trainer)()"), await text(t, "#view"))
        await t.click("[data-tab=texs]"); await t.click("[data-act=tex-new]")
        await t.fill("#tx-lib", "goblet squat"); await t.wait_for_timeout(300)
        if await t.locator("#tx-lib-hits [data-act=tx-libpick]").count(): await t.click("#tx-lib-hits [data-act=tx-libpick] >> nth=0")
        ok("exercise form prefilled from the library", len(await t.input_value("#tx-steps")) > 10, await t.input_value("#tx-name"))
        await t.fill("#tx-name", "Banded hip thrust"); await t.check("[data-txr][value=glutes]"); await t.check("[data-txr][value=belly]")
        await t.fill("#tx-steps", "Shoulders on bench\nDrive hips up\nSqueeze 1 s"); await t.fill("#tx-sets", "3"); await t.fill("#tx-reps", "12"); await t.fill("#tx-safe", "Skip with low back pain"); await shot(t, "t03_new_exercise"); await submit(t, "tex"); await t.wait_for_timeout(2500)
        ok("trainer published an exercise", "Banded hip thrust" in await text(t, "#view"), await text(t, "#tex-msg"))
        await shot(t, "t04_exercises")
        # trainer card
        await t.click("[data-act=profile]"); CITY = "Scarborough " + secrets.token_hex(2); await t.fill("#tc-city", CITY); await t.fill("#tc-years", "6"); await t.check("[data-tcs][value='Weight loss']"); await t.check("[data-tcs][value='Strength']")
        await t.click("[data-act=tc-mode][data-v='In person']"); await t.fill("#tc-bio", "I coach busy people to lose fat and get strong with three short sessions a week."); await t.fill("#tc-certs", "CSEP-CPT"); await t.check("#tc-list")
        await shot(t, "t05_card_form"); await t.click("[data-act=tc-save]"); await t.wait_for_timeout(2500)
        ok("trainer card listed", "live" in await text(t, "#toast"), await text(t, "#tc-err") or await text(t, "#toast"))
        # member finds the trainer and shares
        await m.click("[data-act=profile]"); await m.click("[data-act=tf-find]"); await m.wait_for_timeout(2500); await m.fill("#tf-q", CITY); await m.wait_for_timeout(1200); await shot(m, "m17_find_trainer")
        card = await text(m, "#tf-list")
        ok("member finds trainer card without email", "Mike C." in card and te not in card, card[:160])
        await m.click("#tf-list [data-act=tf-open] >> nth=0"); await shot(m, "m17b_trainer_card"); await m.click("[data-act=tf-share]"); await m.wait_for_timeout(4000)
        ok("member shared from the card", await m.evaluate("!!(state.share && state.share.uid)"), await text(m, "#toast"))
        await m.click("[data-tab=focus]"); await m.wait_for_timeout(2500)
        ok("member sees trainer exercise tagged with first name", "by mike" in (await text(m, "#view")).lower(), "")
        await t.click("[data-tab=clients]"); await t.wait_for_timeout(6000); await shot(t, "t06_clients")
        cl = await text(t, "#view")
        ok("trainer sees the member with this week's summary", "Sam" in cl and "days logged" in cl, cl[:220])
        # messages both ways
        await t.click("#view [data-act=co-chat] >> nth=0"); await t.wait_for_timeout(1500); await t.fill("#chat-t", "Hi Sam, welcome! How was your first week?"); await t.click("[data-act=co-send]"); await t.wait_for_timeout(2000); await shot(t, "t07_chat")
        await m.click("[data-tab=home]"); await m.wait_for_timeout(2500)
        ok("member sees new message on Home", "new message" in await text(m, "#view"), "")
        await m.click("#view [data-act=co-chat] >> nth=0"); await m.wait_for_timeout(1500)
        ok("member reads the message", "welcome" in await text(m, "#chat-list"), await text(m, "#chat-list"))
        await m.fill("#chat-t", "Good! Struggling with breakfast."); await m.click("[data-act=co-send]"); await m.wait_for_timeout(2500); await shot(m, "m18_chat"); await m.click("[data-act=close]")
        ok("trainer receives the reply", "breakfast" in await text(t, "#chat-list"), await text(t, "#chat-list"))
        await t.click("[data-act=close]")
        # plan
        await t.click("#view [data-act=co-plan] >> nth=0"); await t.wait_for_timeout(4000); await shot(t, "t08_pick")
        ok("send a plan asks food, workouts or habits first", await t.locator("[data-act=co-pick]").count() == 3, "")
        await t.click("[data-act=co-pick][data-v=food]")
        await t.fill("#cp-title", "Weeks 1-4"); await t.fill("#cp-note", "Protein at every meal. Three strength days."); await t.fill("#cp-kcal", "2000"); await t.fill("#cp-p", "160")
        await t.fill("#cp-q", "egg"); await t.wait_for_timeout(300); await t.click("#cp-hits [data-act=co-madd] >> nth=0"); await t.wait_for_timeout(200)
        await shot(t, "t09_plan"); await t.click("[data-act=co-send-plan]"); await t.wait_for_timeout(3000)
        ok("trainer sent the food plan", "Plan sent" in await text(t, "#toast"), await text(t, "#cp-err"))
        await t.click("#view [data-act=co-plan] >> nth=0"); await t.wait_for_timeout(4000)
        ok("chooser shows food plan as sent", "Sent" in await text(t, "#panel"), "")
        await t.click("[data-act=co-pick][data-v=work]"); await t.click("text=Add your own move"); await t.fill("#pe-cn", "Sled push"); await t.fill("#pe-cd", "4x20 m"); await t.click("[data-act=pe-custom]"); await shot(t, "t08_week"); await t.click("[data-act=pe-save]"); await t.wait_for_timeout(3000)
        ok("trainer sent the plan", "Plan sent" in await text(t, "#toast"), await text(t, "#cp-err"))
        await m.click("[data-tab=home]"); await m.wait_for_timeout(2500)
        ok("member is told about the plan", "sent you a plan" in await text(m, "#view"), "")
        await m.click("[data-tab=focus]"); await m.wait_for_timeout(500); await shot(m, "m19_plan_from_trainer"); await m.click("[data-act=co-apply]"); await m.wait_for_timeout(800)
        ok("plan applied: target and week", await m.evaluate("targets(state.profile, curKg()).kcal") == 2000 and "Sled push" in await m.evaluate("JSON.stringify(state.myPlan)"), await m.evaluate("targets(state.profile, curKg()).kcal"))
        await m.click("[data-tab=today]"); await m.wait_for_timeout(400)
        ok("member can log the trainer's breakfast", "Log Mike's breakfast" in await text(m, "#view"), "")
        await t.click("[data-tab=clients]"); await t.evaluate("clientSum = {}; render()"); await t.wait_for_timeout(6000)
        ok("trainer sees the plan is in use", "Plan in use" in await text(t, "#view"), (await text(t, "#view"))[:200])
        await t.click("#view [data-act=co-notes] >> nth=0"); await t.fill("#cn-t", "Left knee niggle - no deep lunges."); await t.click("[data-act=co-notes-save]"); await t.wait_for_timeout(500)
        ok("private note shows on the client card", "knee" in await text(t, "#view"), "")
        # habits and weekly check-in, set by the trainer
        await t.click("#view [data-act=co-plan] >> nth=0"); await t.wait_for_timeout(4000); await t.click("[data-act=co-pick][data-v=hab]")
        await t.click('[data-act=hab-addp][data-v="10,000 steps"]'); dow = await t.evaluate("new Date().getDay()"); await t.click(f'[data-act=hab-day][data-v="{dow}"]'); await t.fill("#hab-q0", "Any pain this week?")
        await shot(t, "t14_habits"); await t.click("[data-act=hab-send]"); await t.wait_for_timeout(3000)
        ok("trainer sent habits and check-in day", "Plan sent" in await text(t, "#toast"), await text(t, "#cp-err"))
        await m.click("[data-tab=home]"); await m.wait_for_timeout(3000); hv = await text(m, "#view")
        ok("member sees the check-in card and the trainer's habit", "Weekly check-in" in hv and "10,000 steps" in hv, hv[:300])
        await m.click('[data-act=hb-tick]'); await m.wait_for_timeout(300)
        ok("member ticks a habit", await m.evaluate("(state.habitLog[today()] || []).length") >= 1, "")
        await shot(m, "m22_habits"); await m.click("[data-act=ci-open]"); await m.fill("#ci-kg", "85.2"); await m.click('[data-act=ci-rate][data-k=energy][data-v="4"]'); await m.click('[data-act=ci-rate][data-k=sleep][data-v="2"]')
        await m.click('[data-act=ci-adh][data-v="Most days"]'); await m.fill("#ci-win", "Protein every day"); await m.fill("#ci-q0", "Left knee a bit sore"); await shot(m, "m23_checkin")
        await m.click("[data-act=ci-send]"); await m.wait_for_timeout(3000)
        ok("member sends the weekly check-in", "Check-in sent" in await text(m, "#toast") and "Weekly check-in" not in await text(m, "#view .coach"), await text(m, "#ci-err"))
        await t.evaluate("clientSum = {}; render()"); await t.wait_for_timeout(7000); tv = await text(t, "#view"); await shot(t, "t15_checkins")
        ok("trainer sees the check-in in the list", "1 of 1 in" in tv, tv[:300])
        await t.click("[data-act=ci-view] >> nth=0"); await t.wait_for_timeout(500); cv = await text(t, "#panel")
        ok("trainer opens the check-in with answers and numbers", "Protein every day" in cv and "knee" in cv and "Energy 4/5" in cv and "days logged" in cv, cv[:300]); await shot(t, "t16_checkin_view"); await t.click("[data-act=close]")
        # group challenge: trainer starts one and invites clients; member joins from the message
        await t.click("[data-act=ch-new]"); await t.fill("#chn-title", "December push"); await t.click("[data-act=chn-go]"); await t.wait_for_timeout(5000)
        ok("trainer created a challenge and invited the client", "Invite sent to 1 client" in await text(t, "#toast") and "December push" in await text(t, "#panel"), await text(t, "#chn-err") or await text(t, "#toast"))
        await shot(t, "t17_challenge"); await t.click("[data-act=close]")
        await m.click("[data-act=co-chat] >> nth=0"); await m.wait_for_timeout(2000); await m.click("[data-act=ch-msg-join] >> nth=0"); await m.wait_for_timeout(2500)
        await m.click("[data-act=ch-join]"); await m.wait_for_timeout(3500); bd = await text(m, "#ch-box")
        ok("member joins from the message and sees both on the board", "December push" in bd and "(you)" in bd and bd.count("workout") >= 2, bd[:300])
        await m.click("[data-act=ch-kudos] >> nth=0"); await m.wait_for_timeout(2000); await shot(m, "m24_board")
        ok("member gives a high five", "👏 1" in await text(m, "#ch-box"), await text(m, "#ch-box"))
        await m.click("[data-act=close]"); await m.click("[data-tab=home]"); await m.wait_for_timeout(1500)
        ok("challenge shows on member Home with rank", "December push" in await text(m, "#view") and " of 2" in await text(m, "#view"), "")
        # Apple Health through the Shortcut: an unauthenticated PATCH, like the iPhone Shortcut sends
        await m.click("[data-act=profile]"); await m.click("[data-act=hk-on]"); await m.wait_for_timeout(400); await shot(m, "m25_hk_guide")
        key = await m.evaluate("state.hk.key"); url = await m.evaluate("hkShortcutUrl()")
        ok("setup guide gives the Shortcut link with the private key", key in url and "firestore.googleapis.com" in url and len(key) == 32, url[:90])
        today = await m.evaluate("today()"); before = await m.evaluate("dayBudget(today())")
        body = json.dumps({"fields":{"t":{"stringValue":f"d={today};steps=12,345;kcal=812 kcal;ex=47 min;kg=185.4 lb;bf=0.243;rhr=58 count/min"}}}).encode()
        def emu(method, data=None):
            r = urllib.request.Request(f"http://127.0.0.1:8085/v1/projects/pixora-bca1f/databases/(default)/documents/apps/contour/hk/{key}", data=data, method=method, headers={"Content-Type":"application/json"})
            try: return urllib.request.urlopen(r).status
            except urllib.error.HTTPError as e: return e.code
        ok("the Shortcut can post without signing in", emu("PATCH", body) == 200, "")
        ok("nobody can read the inbox without signing in", emu("GET") == 403, "")
        bad = json.dumps({"fields":{"t":{"stringValue":"x"},"evil":{"stringValue":"y"}}}).encode()
        ok("the inbox refuses anything but the one text field", emu("PATCH", bad) == 403, "")
        await m.click("[data-act=hk-check] >> nth=-1"); await m.wait_for_timeout(2500)
        ok("app reads the numbers and empties the inbox", "Got it" in await text(m, "#hk-msg") and emu("GET") in (403, 404), await text(m, "#hk-msg"))
        await m.click("[data-act=close]"); await m.click("[data-tab=home]"); await m.wait_for_timeout(800); hk = await text(m, "#view"); await shot(m, "m26_hk_home")
        ok("Home shows Apple Health steps, energy and heart rate", "12,345" in hk and "812 kcal" in hk and "58 bpm" in hk and "24.3%" in hk, hk[:300])
        ok("Health weight is read in kg but doesn't overwrite a weight typed today", abs(await m.evaluate("state.hkDays[today()].kg") - 84.1) < 0.2 and await m.evaluate("state.weights.find(x => x.d === today()).kg") == 85.2, await m.evaluate("JSON.stringify([state.hkDays[today()], state.weights.slice(-1)])"))
        after = await m.evaluate("dayBudget(today())")
        ok("watch calories above everyday movement count toward the food budget", await m.evaluate("hkExtra(today()) > 0 && actBurn(today()) >= hkExtra(today())"), await m.evaluate("JSON.stringify([hkExtra(today()), actBurn(today())])"))
        if await t.locator("#view .client").count():
            await t.click("#view .client >> nth=0"); await t.wait_for_timeout(4000); await shot(t, "t10_client_view")
            ok("trainer opens member's day read-only with coach actions", "Sam" in await text(t, "#view h1") and await t.locator(".vbar [data-act=co-plan]").count() > 0, await text(t, "#view h1"))
            for tb in ["today","scan","focus"]:
                if await t.locator(f"[data-tab={tb}]").count():
                    await t.click(f"[data-tab={tb}]"); await t.wait_for_timeout(600); await shot(t, f"t11_view_{tb}")
            await t.click("[data-tab=home]"); await t.click("[data-act=nav][data-v=progress]"); await t.wait_for_timeout(600); await shot(t, "t11_view_progress")
            await t.click("[data-tab=home]"); await t.click("[data-act=nav][data-v=reports]"); await t.wait_for_timeout(600); await shot(t, "t11_view_reports")
            await t.click("[data-tab=home]")
            await t.click(".vbar [data-act=client-exit]"); await t.wait_for_timeout(500); await shot(t, "t12_after_exit")
            await t.click("[data-act=profile]"); await t.wait_for_timeout(500); await shot(t, "t13_profile_top")
        # progress page
        await m.click("[data-tab=home]"); await m.click("[data-act=nav][data-v=progress]"); await m.wait_for_timeout(500); await shot(m, "m20_progress")
        # export
        await m.click("[data-act=profile]")
        async with m.expect_download(timeout=8000) as dl:
            await m.click("[data-act=export][data-v=json]")
        d = await dl.value; data = json.loads(open(await d.path()).read()); ok("export JSON has the food log", any(data["data"]["days"].values()), list(data["data"].keys())[:8])
        await m.click("[data-act=close]")
        # delete contour data, login stays
        await m.click("[data-act=profile]"); await m.click("[data-act=del-open]"); await m.fill("#del-pw", PW); await m.check("#del-ok"); await submit(m, "del"); await m.wait_for_timeout(6000); await shot(m, "m21_after_delete")
        after = await text(m, "#view")
        ok("after deleting Contour data the account still signs in and starts fresh", "passcode" in after.lower() or await m.locator(".ob").count() > 0, after[:160])
        # a member who meant to sign up as a trainer switches the account over
        s2, s2err = await page_for(b); await signup(s2, "Sai Coach", f"switch.{secrets.token_hex(3)}@example.test"); await onboard(s2)
        await s2.click("[data-act=profile]"); await s2.click("[data-act=to-trainer]"); await shot(s2, "m27_switch"); await s2.click("[data-act=to-trainer-go]"); await s2.wait_for_timeout(2500)
        sv = await text(s2, "#view")
        ok("a member account can switch to a trainer account", "Your clients" in sv and "Confirm your email first" in sv and await s2.evaluate("isTrainer()"), sv[:200])
        ok("no page errors (member)", not [e for e in merr if "permission" not in e.lower() and "404" not in e], merr[:4]); ok("no page errors (trainer)", not terr, terr[:4])
        print(f"\n{len(log)} passed, {len(fails)} failed: {fails}")
        await b.close()
asyncio.run(main())
