import asyncio
import urllib.request
import urllib.parse
import json
import os
from playwright.async_api import async_playwright

class CFPScraper:
    def __init__(self, chrome_path="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        self.chrome_path = chrome_path
        self.browser = None
        self.playwright = None
        self.page = None

    async def start(self):
        if not self.browser:
            self.playwright = await async_playwright().start()
            if os.path.exists(self.chrome_path):
                self.browser = await self.playwright.chromium.launch(
                    executable_path=self.chrome_path,
                    headless=True
                )
            else:
                self.browser = await self.playwright.chromium.launch(headless=True)
            self.page = await self.browser.new_page()
            await self.page.goto("https://cadastro.cfp.org.br/")
            await self.page.wait_for_selector("#regiao")

    async def stop(self):
        if self.browser:
            await self.browser.close()
            self.browser = None
        if self.playwright:
            await self.playwright.stop()
            self.playwright = None
        self.page = None

    async def get_recaptcha_token(self):
        if not self.page or self.page.is_closed():
            await self.start()
        
        token = await self.page.evaluate('''() => {
            return new Promise((resolve) => {
                grecaptcha.ready(() => {
                    grecaptcha.execute('6LdhVd8UAAAAAL9RbkzRrEAloAp9dWfemA7kJ5oP', {action: 'submit'}).then(resolve);
                });
            });
        }''')
        return token

    async def search_cfp(self, tipo="PF", regiao="", nome="", cpf="", cnpj="", registro=""):
        token = await self.get_recaptcha_token()
        
        reg_clean = str(regiao).zfill(2) if regiao else ""
        rec_clean = str(registro).strip()
        
        if "/" in rec_clean:
            parts = rec_clean.split("/", 1)
            reg_clean = parts[0].zfill(2)
            rec_clean = parts[1].strip()

        params = {
            "tipo": tipo.upper(),
            "regiao": reg_clean,
            "recaptchaToken": token
        }
        
        if nome:
            params["nome"] = nome
        if cpf:
            params["cpf"] = cpf.replace(".", "").replace("-", "")
        if cnpj:
            params["cnpj"] = cnpj.replace(".", "").replace("-", "").replace("/", "")
        if rec_clean:
            params["registro"] = rec_clean

        url = "https://cn-api.cfp.org.br/psi/busca?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        
        loop = asyncio.get_event_loop()
        def fetch():
            with urllib.request.urlopen(req) as resp:
                return json.loads(resp.read().decode("utf-8"))

        try:
            results = await loop.run_in_executor(None, fetch)
            if isinstance(results, list):
                out = []
                for r in results:
                    r["tipo"] = tipo.upper()
                    r["regiao"] = reg_clean or r.get("regiao", "")
                    out.append(r)
                return out
            return []
        except Exception:
            return []

    async def get_details(self, codigo):
        if not codigo:
            return None
            
        url = "https://cn-api.cfp.org.br/psi/buscarComCodigo?" + urllib.parse.urlencode({"profissional": codigo})
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        
        loop = asyncio.get_event_loop()
        def fetch():
            with urllib.request.urlopen(req) as resp:
                return json.loads(resp.read().decode("utf-8"))

        try:
            data = await loop.run_in_executor(None, fetch)
            if isinstance(data, list) and len(data) > 0:
                return data[0]
            return None
        except Exception:
            return None
