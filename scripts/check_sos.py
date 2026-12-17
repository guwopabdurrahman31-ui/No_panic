"""Run with python3 scripts/check_sos.py (Playwright and Chrome). Local fixtures only."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from playwright.sync_api import sync_playwright
import os
import shutil

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

def check(browser, url):
    context = browser.new_context(viewport={'width':360,'height':640}, is_mobile=True, has_touch=True, reduced_motion='reduce')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_default_timeout(5000)
    e, click, visible = page.evaluate, page.click, page.is_visible
    page.goto(url)
    assert not errors, errors
    def snap(name):
        if os.getenv('SOS_SCREENSHOTS'):
            page.screenshot(animations='disabled',path=str(Path(os.environ['SOS_SCREENSHOTS']) / (name+'.png')))
    assert not visible('#analyticsConsent') and not e("window.gtag !== undefined")
    for _ in range(120):
        if e("caches.open('panic-app-music-v1').then(async c=>(await c.keys()).length)") == 6:
            break
        page.wait_for_timeout(250)
    else:
        raise AssertionError('Offline music downloads did not complete')
    print('All 6 tracks cached')
    context.set_offline(True)
    page.reload()
    assert visible('.home-action-sos')
    snap('home-fixed')
    for width,height in [(360,640),(320,568),(740,360),(390,844)]:
        page.set_viewport_size(dict(width=width,height=height))
        for lang in ['ko','en']:
            e("setLang('"+lang+"')")
            for idx,target in enumerate(['breath','ground','music']):
                quick=page.locator('.quick-method').nth(idx)
                assert quick.is_visible() and not e("document.querySelector('.method-library').open")
                if height>=568 and lang=='ko':
                    box=quick.bounding_box()
                    assert box['y']+box['height']<=height,box
                quick.click()
                assert visible('#'+target)
                if target=='breath':
                    assert e("bText.parentNode===bOrb.parentNode && parseFloat(getComputedStyle(bText).fontSize)>=26")
                    assert e("bText.getBoundingClientRect().width<=document.getElementById('breath').clientWidth && document.documentElement.scrollWidth<=innerWidth")
                    if height>=568:
                        assert e("bBtn.getBoundingClientRect().bottom<=innerHeight")
                    click('#bBtn')
                    assert e("bRun && getComputedStyle(bText).transform==='none'")
                    if width==360 and lang=='ko': snap('breathing')
                    click('#bBtn')
                    assert e("!bRun && bN===0")
                click('#'+target+' .back')
            click('.home-action-sos')
            assert e("sgSteps[sgPos]==='relax' && sgSafety.hidden && !sgSafety.textContent && !sgBody.querySelector('.sg-hint')")
            assert not visible('#analyticsConsent') and not visible('#offlineBadge')
            if width==360 and lang=='ko': snap('start-fixed')
            click('#sgMidBtn')
            click('#sgFaaBtn')
            assert not visible('#sgNav') and visible('#sgSafety')
            assert e('sgBody.getBoundingClientRect().bottom<=sgSafety.getBoundingClientRect().top && signage.scrollWidth<=signage.clientWidth')
            click('.faa-card .faa-primary')
            assert e("sgPos===1 && sgSteps[sgPos]==='ground' && sgSafety.hidden")
            click('#sgFaaBtn')
            click('#sgCloseBtn')
            assert e("sgPos===1 && !cardView")
            click('#sgPrevBtn')
            assert e("sgPos===0 && sgSteps.length===5")
            click('#sgCloseBtn')
            click('#prepareHelp')
            click('.faa-back .faa-primary')
            assert not visible('#sgNav') and not visible('#sgCloseBtn')
            page.fill('[name=med]', 'Test <b>1</b>')
            page.fill('[name=allergy]', 'test only')
            click('button[type=submit]')
            assert e("getFaaInfo().med==='Test <b>1</b>' && !document.querySelector('.row b')")
            click('#sgCloseBtn')
        print('SOS / card / edit OK',width,height)
    page.reload()
    assert e("getFaaInfo().allergy==='test only'")
    click('#langKo')
    click('#showHelp')
    click('.faa-card .faa-flip')
    click('.faa-back .faa-primary')
    page.fill('[name=med]', 'unsaved')
    e("window.originalSave=Storage.prototype.setItem; Storage.prototype.setItem=()=>{throw new Error('test')};true")
    click('button[type=submit]')
    assert visible('#faaError') and page.input_value('[name=med]')=='unsaved'
    e('Storage.prototype.setItem=window.originalSave;true')
    for expected in ['info','front','']:
        page.keyboard.press('Escape')
        assert e('cardView')==expected
    click('#prepareHelp')
    page.get_by_text('의료정보 삭제',exact=True).click()
    page.get_by_text('취소',exact=True).click()
    assert e("!!localStorage.getItem('faaInfo')")
    page.get_by_text('의료정보 삭제',exact=True).click()
    page.get_by_text('모두 삭제',exact=True).click()
    assert e("!localStorage.getItem('faaInfo')")
    click('#sgCloseBtn')
    for i in range(3):
        click('.home-action-state')
        click('#look .obtn')
        page.locator('.sg-choice button').nth(i).click()
        for _ in range(6 if i==0 else 5): click('#sgSkipBtn')
        assert visible('#link')
        click('#link .back')
    click('.home-action-sos')
    for _ in range(5):
        assert e("sgSafety.hidden && !sgSafety.textContent && sgBody.querySelectorAll('.sg-word').length===1 && !sgBody.innerText.includes('119')")
        click('#sgMidBtn')
    assert visible('#link')
    click('#link .back')
    for i,screen in [(1,'muscle'),(2,'flash')]:
        click('.home-action-state')
        page.locator('#look .obtn').nth(i).click()
        assert visible('#'+screen)
        page.keyboard.press('Escape')
    print('Storage failure, deletion, back, direct SOS and state routes OK')
    e("go('music')")
    for i in range(6):
        e("playAvailable([Object.values(musicSets).flatMap(x=>x.files)["+str(i)+"]])")
        page.wait_for_function('audioPlayer.currentTime>0 && !audioPlayer.paused')
        assert '재생 중' in page.inner_text('#musicNowPlaying')
    e('audioPlayer.pause()')
    page.wait_for_function("musicNowPlaying.innerText.includes('일시정지')")
    # Give the test track a fresh URL so the browser's separate media cache cannot replay it.
    e("musicSets.nature.files[1]='assets/music/nature-2.mp3?uncached';playAvailable([musicSets.nature.files[1]])")
    page.wait_for_selector('#musicRetry')
    click('#musicRetry')
    page.wait_for_function('audioPlayer.currentTime>0 && !audioPlayer.paused')
    e("go('home')")
    assert e('audioPlayer.paused')
    print('Offline music, pause, failure and recovery OK')
    for lang in ['ko','en']:
        e("setLang('"+lang+"');document.querySelector('.method-library').open=true")
        assert e("""new Set([...document.querySelectorAll('.method-library .mcard')].map(x=>{
          x.click();const id=document.querySelector('.screen.on').id;go('home');return id})).size""")==12
        e("go('label');labelOpts.children[0].click()")
        assert visible('#labelDone')
        e("go('evidence')")
        assert page.locator('.evbox').count()==11
        for item in page.locator('.evbox summary').all(): item.press('Enter')
        assert page.locator('.evbox[open] .detail:visible').count()==11
        for item in page.locator('.evbox summary').all(): item.press('Enter')
        assert not page.locator('.evbox[open]').count()
        e("go('flash')")
        page.press('#flash button.card','Enter')
        assert e('fIdx===1')
        e("go('ground')")
        page.press('#gDots button','Enter')
        assert e('gLeft===4')
        e("go('home')")
    print('12 menus, emotion labels and keyboard access OK')
    page.clock.install()
    advance=page.clock.run_for
    e("go('ground');[...gDots.children].forEach(x=>x.click());go('home');go('ground')")
    advance(600)
    assert e('gLeft===5')
    for lang in ['ko','en']:
        e("go('home');setLang('"+lang+"');go('breath')")
        for _ in range(2):
            e('toggleBreath()')
            assert e('bN===0')
            advance(52000)
            assert e('bN===6 && !bRun') and visible('#bDone')
        e("go('muscle');toggleMuscle()")
        advance(37000)
        assert visible('#mDone')
        e('toggleMuscle()')
        assert e("mCount.innerText==='0'")
        e("go('oddgame')")
        for _ in range(5):
            e('oddGrid.children[oddAnswer].click()')
            advance(600)
        assert visible('#oddDone')
        e("go('pairgame');for(let x of pairPictures)pairCards.forEach((a,i)=>{if(a.key===x.key)pairGrid.children[i].click()})")
        assert visible('#pairDone')
        e("go('ground')")
        for _ in range(5):
            e('[...gDots.children].forEach(x=>x.click())')
            advance(500)
        assert visible('#gDone')
        e("go('wave')")
        advance(16000)
        assert visible('#wDone')
        e("go('flash');flashCards.forEach(()=>nextFlash())")
        assert visible('#cfDone')
        for scene in ['rain','path','cup']:
            e("go('imagery');startImagery('"+scene+"');for(let i=0;i<4;i++)nextImagery()")
            assert visible('#iDone')
        print('Repeat timers, games, grounding, wave, flash and imagery OK',lang)
    assert not errors,errors
    context.close()

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        for filename in ['index.html','sw.js','privacy_policy.html','manifest.json','creator.html','COPYRIGHT.txt']:
            shutil.copy(root/filename,tmp)
        shutil.copytree(root/'assets',Path(tmp)/'assets',ignore=shutil.ignore_patterns('._*'))
        with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=tmp)) as server:
            Thread(target=server.serve_forever,daemon=True).start()
            browser=pw.chromium.launch(channel='chrome')
            try:
                check(browser,'http://127.0.0.1:'+str(server.server_port)+'/')
            finally:
                browser.close()
                server.shutdown()
