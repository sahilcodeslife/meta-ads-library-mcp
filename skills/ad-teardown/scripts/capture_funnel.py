"""capture_funnel.py URL OUT_DIR [--walk] [--start "BUTTON TEXT"] [--steps 60]

Captures where the ads send people, rendered as a phone would see it (headless Chromium, iPhone UA, 430x932).
Needs Playwright: run with /ssd/projects/ecom/meta-ads-library-mcp/venv/bin/python (WebFetch only sees a JS page's title).

  OUT_DIR/landing.txt   final URL after redirects + the page's visible text
  OUT_DIR/landing.png   first screen
With --walk it then clicks through a quiz funnel and logs every step:
  OUT_DIR/quiz.txt      "===== STEP n <url>" + visible text, per screen that changed
  OUT_DIR/quiz-NN.png   a screenshot per step
It stops at an email field (never invent an address for a real signup form; ask the user), a paywall (prices / "trial" / "per month"), or when nothing is clickable for 20 s.
The same ad link can redirect to different funnel versions on different visits (an A/B test): landing.txt
records the URL actually reached, so note which version was walked.

Quiz options are usually styled divs, not <button>s, and multi-select steps keep CONTINUE disabled until one option
is picked, so the walker clicks option text first and CONTINUE after. Rating scales (1-5) get the second-highest
number, Yes/No pop-ups get "Yes", numeric fields get plausible values. If it stalls, look at the last quiz-NN.png and finish by hand.
--start clicks an entry button first (e.g. "WOMEN START HERE"); without it the walker tries common CTA words.
"""
import argparse, asyncio, os, re
from playwright.async_api import async_playwright

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
NEXT = ["Continue", "CONTINUE", "Next", "Got it", "I'M READY", "I'm ready", "Skip"]
ENTRY = ["Take the quiz", "TAKE THE QUIZ", "Start", "START", "Get started", "GET STARTED", "Begin", "Continue"]
PAYWALL = re.compile(r"(\$\s?\d+[.,]?\d*\s*(/|per)\s*(mo|month|week|day))|free trial|start my trial|subscribe now|"
                     r"choose your plan|select your plan", re.I)


async def text_of(p):
    return (await p.evaluate("document.body.innerText")).strip()


async def click_first(p, labels, timeout=3000):
    for lab in labels:
        loc = p.locator(f"button:has-text('{lab}'), [role=button]:has-text('{lab}'), a:has-text('{lab}')")
        try:
            if await loc.count() and await loc.first.is_enabled():
                await loc.first.click(timeout=timeout)
                return lab
        except Exception:
            pass
    return None


async def main(a):
    os.makedirs(a.out, exist_ok=True)
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True)
        p = await b.new_page(viewport={"width": 430, "height": 932}, user_agent=UA)
        # not "networkidle": tracking pixels and long-polls can keep a funnel page from ever going idle
        await p.goto(a.url, wait_until="domcontentloaded", timeout=60000)
        await p.wait_for_timeout(6000)
        await p.screenshot(path=os.path.join(a.out, "landing.png"))
        land = await text_of(p)
        for _ in range(12):  # lazy sections
            await p.mouse.wheel(0, 1500)
            await p.wait_for_timeout(350)
        open(os.path.join(a.out, "landing.txt"), "w").write(p.url + "\n\n" + await text_of(p))
        print("landing:", p.url, f"({len(land)} chars)")
        if not a.walk:
            await b.close()
            return
        await p.evaluate("window.scrollTo(0, 0)")
        if a.start:
            await p.get_by_text(a.start).first.click()
        else:
            print("entry click:", await click_first(p, ENTRY))
        log, last, shot, fails = [], "", 0, 0
        for step in range(a.steps):
            await p.wait_for_timeout(2500)
            txt = await text_of(p)
            if txt != last:
                log.append(f"===== STEP {step} {p.url}\n{txt[:2000]}")
                await p.screenshot(path=os.path.join(a.out, f"quiz-{shot:02d}.png"))
                shot += 1
                last = txt
            if await p.locator("input[type=email], input[name*=mail i], input[placeholder*=mail i]").count():
                log.append("== STOP: email field reached")
                await p.screenshot(path=os.path.join(a.out, f"quiz-{shot:02d}-email.png"), full_page=True)
                break
            if PAYWALL.search(txt):
                log.append("== STOP: paywall / pricing reached")
                break
            nums = p.locator("input[type=number], input[inputmode=numeric], input[inputmode=decimal]")
            for i in range(await nums.count()):
                await nums.nth(i).fill(["52", "5", "5", "180", "150"][min(i, 4)])
            if await click_first(p, NEXT):
                continue
            lines = [l.strip() for l in txt.splitlines() if l.strip() and len(l.strip()) < 60]
            cands = [l for l in lines[1:] if re.search(r"[A-Za-z]", l)
                     and not re.search(r"back|terms|privacy|step \d|^\d+ ?/ ?\d+$|%$|^pick |^select ", l, re.I)]
            caps = [l for l in cands if l.upper() == l and re.search(r"[A-Z]{3}", l) and len(l) < 40]
            opts = [l for l in cands if l not in caps]
            scale = [l for l in lines if re.fullmatch(r"\d{1,2}", l)]  # 1-5 / 1-10 rating buttons have no letters
            yes = [l for l in lines if l.lower() == "yes"] if any(l.lower() == "no" for l in lines) else []
            # a Yes/No pop-up can sit over a loading screen ("Has your body stopped responding…?")
            first = yes[:1] or ([scale[-2]] if len(scale) >= 3 else [opts[min(1, len(opts) - 1)]] if opts else [])
            clicked = False
            for target in first + caps[-1:]:
                try:
                    await p.get_by_text(target, exact=True).last.click(timeout=4000)
                    clicked = True
                    await p.wait_for_timeout(700)
                    if await text_of(p) != txt:
                        break
                except Exception as e:
                    log.append(f"== click failed on {target!r}: {e.__class__.__name__}")
                    fails = fails + 1 if txt == last else 0
            if fails >= 3:  # same screen, same failing click: don't spin until --steps runs out
                log.append("== STOP: stuck (the same click keeps failing)")
                break
            if clicked:
                await click_first(p, NEXT)
                continue
            for _ in range(4):  # "analysing your answers" screens advance on their own
                await p.wait_for_timeout(5000)
                if await text_of(p) != txt:
                    break
            else:
                log.append("== STOP: nothing clickable")
                break
        open(os.path.join(a.out, "quiz.txt"), "w").write("\n\n".join(log))
        print(f"quiz: {shot} screens, last line: {log[-1].splitlines()[0] if log else '-'}")
        await b.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--walk", action="store_true")
    ap.add_argument("--start")
    ap.add_argument("--steps", type=int, default=60)
    asyncio.run(main(ap.parse_args()))
