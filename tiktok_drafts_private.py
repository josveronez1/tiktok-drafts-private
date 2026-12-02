#!/usr/bin/env python3
"""
Publica os rascunhos do TikTok (iPhone) um por um, SEMPRE como "Somente você" (privado).

Roda no Mac, controlando o iPhone via Appium + XCUITest.
Segurança: o botão Publicar só é tocado depois de confirmar na tela que a
visibilidade está em "Somente eu / Only me". Se não confirmar, o script PARA.

Uso:
  python3 tiktok_drafts_private.py --inspect          # imprime a tela atual (para ajustar locators)
  python3 tiktok_drafts_private.py --max 1            # teste com 1 rascunho
  python3 tiktok_drafts_private.py --max 50           # roda em lote
  python3 tiktok_drafts_private.py --dry-run --max 1  # vai até a tela final, NÃO publica
"""
import argparse
import subprocess
import os
import re
import socket
import ssl
import sys
import time

from appium import webdriver
from appium.options.ios import XCUITestOptions
from appium.webdriver.common.appiumby import AppiumBy

# ---------------------------------------------------------------- CONFIG ---
UDID = os.environ.get("IPHONE_UDID", "COLOQUE_O_UDID_AQUI")
TEAM_ID = os.environ.get("APPLE_TEAM_ID", "COLOQUE_O_TEAM_ID_AQUI")
# Bundle ID único para o WebDriverAgent assinado com o SEU Apple ID (ex.: com.seunome.wda)
WDA_BUNDLE_ID = os.environ.get("WDA_BUNDLE_ID", "com.example.wda")
APPIUM_URL = os.environ.get("APPIUM_URL", "http://127.0.0.1:4723")
TIKTOK_BUNDLE = "com.zhiliaoapp.musically"

# Textos (PT/EN) -> predicados iOS. Ajuste se o seu app estiver em outro idioma.
def lbl(*words):
    return " OR ".join(f"label CONTAINS[c] '{w}'" for w in words)

LOC = {
    "profile_tab": "name == 'a11y_vo_profile'",
    "drafts_tile": "label BEGINSWITH 'Rascunhos:' OR label BEGINSWITH 'Drafts:'",
    # cabeçalho da grade de rascunhos: '1175 rascunhos · 14.4GB'
    "drafts_list": "type == 'XCUIElementTypeStaticText' AND label CONTAINS[c] 'rascunho' AND label CONTAINS '·'",
    "back_btn": "name IN {'Voltar','Back'} AND type == 'XCUIElementTypeButton'",
    "public_tab": "name == 'profile_tab_public_post' AND type == 'XCUIElementTypeButton'",
    "any_back": "label == 'Voltar' AND type == 'XCUIElementTypeButton'",
    # alerta "Selecionar novo som?" (som do rascunho não existe mais) -> "Depois"
    "later_btn": "label == 'Depois' AND type == 'XCUIElementTypeButton'",
    "save_exit": "label == 'Salvar e sair' AND type == 'XCUIElementTypeCell'",
    # Voltar do editor / da tela de publicação (canto superior esquerdo, longe do Publicar)
    "page_back": "name IN {'(editPageBackButton)','(publishPageBackButton)'} AND type == 'XCUIElementTypeButton'",
    "next_btn": "name == '(editPageNextButton)'",
    "post_screen": "name == 'Publicar' AND type == 'XCUIElementTypeButton'",
    "post_btn": "name == 'Publicar' AND type == 'XCUIElementTypeButton'",
    "sheet_title": "label == 'Quem pode ver esta publicação'",
    "only_me": "name == 'Somente você.'",
    "close_sheet": "name == 'Fechar' AND type == 'XCUIElementTypeButton'",
}
VIS_ROW = (200, 507)  # linha de visibilidade (fora da árvore de acessibilidade), em pontos
# ---------------------------------------------------------------------------

def pred(p):
    return (AppiumBy.IOS_PREDICATE, p)


# ------------------------------------------------------------------ REDE ---
def net_ok(host="www.tiktok.com", port=443, max_latency=3.0):
    """TCP + TLS até o TikTok, com limite de latência. (Mede a rede do Mac.)"""
    t0 = time.time()
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((host, port), timeout=5) as sk:
            with ctx.wrap_socket(sk, server_hostname=host):
                pass
    except Exception:
        return False
    return (time.time() - t0) <= max_latency

def wait_network(max_wait=900, need=3):
    """Só segue depois de `need` checagens boas seguidas. Espera até `max_wait`s."""
    good, start, last_msg = 0, time.time(), 0
    while good < need:
        if net_ok():
            good += 1
        else:
            good = 0
            if time.time() - last_msg > 15:
                print(f"  [rede] instável/sem conexão, aguardando... ({int(time.time() - start)}s)")
                last_msg = time.time()
        if time.time() - start > max_wait:
            return False
        time.sleep(2)
    return True

class Bot:
    def __init__(self):
        # WDA de execução anterior fica órfão e recusa novas sessões (erro 41).
        # Encerrar o xcodebuild dele força um WDA novo, sem desinstalar (a confiança do certificado continua).
        subprocess.run(["pkill", "-f", "xcodebuild.*WebDriverAgent"], check=False)
        time.sleep(3)
        opts = XCUITestOptions()
        opts.platform_name = "iOS"
        opts.udid = UDID
        opts.set_capability("appium:bundleId", TIKTOK_BUNDLE)
        opts.set_capability("appium:noReset", True)
        opts.set_capability("appium:xcodeOrgId", TEAM_ID)
        opts.set_capability("appium:xcodeSigningId", "iPhone Developer")
        opts.set_capability("appium:updatedWDABundleId", WDA_BUNDLE_ID)
        opts.set_capability("appium:showXcodeLog", True)
        opts.set_capability("appium:allowProvisioningDeviceRegistration", True)
        opts.set_capability("appium:wdaLaunchTimeout", 240000)
        opts.set_capability("appium:wdaConnectionTimeout", 240000)
        opts.set_capability("appium:newCommandTimeout", 600)
        try:
            self.d = webdriver.Remote(APPIUM_URL, options=opts)
        except Exception as e:
            print("\n[PAROU] Não consegui iniciar o WebDriverAgent no iPhone.")
            print("Causas comuns:")
            print(" 1) 'Developer App Certificate is not trusted': no iPhone, Ajustes > Geral >")
            print("    VPN e Gerenciamento de Dispositivo > seu Apple ID > Confiar.")
            print(" 2) iPhone bloqueado: desbloqueie e deixe a tela ligada.")
            print(" 3) Appium parado: rode 'appium' em outro terminal.")
            print(f"Detalhe: {str(e).splitlines()[0][:200]}")
            sys.exit(1)
        self.d.implicitly_wait(0)
        try:
            self.d.update_settings({"waitForIdleTimeout": 0, "animationCoolOffTimeout": 0})
        except Exception:
            pass
        # NÃO reinicia o app: o WDA usa o app que estiver em primeiro plano.
        # Deixe o TikTok aberto na tela desejada antes de rodar.

    def find(self, key, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            els = self.d.find_elements(*pred(LOC[key]))
            els = [e for e in els if e.is_displayed()]
            if els:
                return els[0]
            time.sleep(0.5)
        return None

    def tap(self, key, timeout=15):
        el = self.find(key, timeout)
        if not el:
            self.die(f"Não encontrei '{key}' na tela.")
        el.click()
        time.sleep(1.2)

    def die(self, msg):
        path = f"erro_{int(time.time())}.png"
        self.d.save_screenshot(path)
        print(f"\n[PAROU] {msg}\nScreenshot: {path}\nUse --inspect para ver os elementos da tela atual.")
        self.d.quit()
        sys.exit(1)

    # ----------------------------------------------------------- navegação
    def draft_count(self):
        """Lê 'Rascunhos: N' no perfil. Retorna int ou None."""
        el = self.find("drafts_tile", timeout=90)
        if not el:
            return None
        m = re.search(r"(\d+)", el.get_attribute("label") or "")
        return int(m.group(1)) if m else None

    def public_count(self):
        """Nº de publicações PÚBLICAS ('Publicações 12' na aba do perfil). Trava de segurança:
        se subir depois de um publish, um vídeo saiu público -> PARAR."""
        el = self.find("public_tab", timeout=10)
        if not el:
            return None
        m = re.search(r"(\d+)", el.get_attribute("label") or "")
        return int(m.group(1)) if m else None

    def first_public_video(self, timeout=20):
        """1º vídeo PÚBLICO da grade do perfil (logo após o bloco Rascunhos).
        Retorna (rótulo, views) ou None. Um vídeo que saísse público viraria o 1º, com ~0 views."""
        end = time.time() + timeout
        while time.time() < end:
            cells = self.d.find_elements(*pred(
                "type == 'XCUIElementTypeButton' AND label CONTAINS 'Vídeo.' AND label ENDSWITH 'visualizações.'"))
            items = []
            for c in cells:
                try:
                    r = c.rect
                    items.append((r["y"], r["x"], c.get_attribute("label")))
                except Exception:
                    pass
            if items:
                items.sort()
                lab = items[0][2]
                m = re.search(r"(\d+) visualizações\.$", lab)
                if m:
                    return lab, int(m.group(1))
            time.sleep(1)
        return None

    def on_publish_screen(self):
        """True se há um botão vermelho no canto inferior direito (screenshot, não depende da árvore).
        Vale para 'Publicar' E para 'Avançar' do editor (mesma cor/posição) -> usar só como guard."""
        from io import BytesIO
        from PIL import Image
        img = Image.open(BytesIO(self.d.get_screenshot_as_png())).convert("RGB")
        k = img.width / 428.0
        red = 0
        for (x, y) in ((300, 864), (330, 855), (370, 872), (260, 864)):
            r, g, b = img.getpixel((int(x * k), int(y * k)))
            if r > 220 and g < 90 and 40 < b < 130:
                red += 1
        return red >= 2

    def fast_tap(self, x, y):
        """Toca por coordenada SEM montar a árvore de acessibilidade completa.
        No feed (vídeo tocando) a leitura da tela trava; com profundidade 1 o toque passa."""
        try:
            self.d.update_settings({"snapshotMaxDepth": 1})
        except Exception:
            pass
        try:
            self.d.execute_script("mobile: tap", {"x": x, "y": y})
        finally:
            try:
                self.d.update_settings({"snapshotMaxDepth": 50})
            except Exception:
                pass

    def go_profile(self):
        """Aba Perfil = canto inferior direito, nunca muda de lugar (x=385, y=867).
        Só toca se o botão vermelho Publicar NÃO estiver na tela (ali ele ocupa esse lugar)."""
        if self.on_publish_screen():
            self.die("Estou numa tela com o botão Publicar. Não toquei em nada. "
                     "Deixe o TikTok no Perfil e rode de novo.")
        self.fast_tap(385, 867)
        time.sleep(3)

    def ensure_profile(self):
        """Garante que está no Perfil (onde existe o bloco 'Rascunhos: N').
        Na grade de rascunhos NÃO toca em (385,867): ali fica uma miniatura e abriria um rascunho.
        Nesse caso usa o botão Voltar. Em outras telas, toca a aba Perfil (com guard do Publicar)."""
        for attempt in range(6):
            later = self.find("later_btn", timeout=1)
            if later:
                print("  [perfil] alerta aberto -> 'Depois'")
                later.click()
                time.sleep(2)
                continue
            save = self.find("save_exit", timeout=1)
            if save:
                print("  [perfil] menu do editor aberto -> 'Salvar e sair'")
                save.click()
                time.sleep(3)
                continue
            if self.find("drafts_tile", timeout=3):
                return
            pub = self.find("public_tab", timeout=1)
            if pub:   # Perfil, mas outra aba (Privado etc.) selecionada
                print("  [perfil] selecionando a aba Publicações")
                pub.click()
                time.sleep(2)
                if self.find("drafts_tile", timeout=4):
                    return
            if self.find("drafts_list", timeout=2):
                print("  [perfil] estou na grade de rascunhos; voltando ao Perfil...")
                back = self.find("back_btn", timeout=3)
                if not back:
                    self.die("Estou na grade de rascunhos mas não achei o botão Voltar.")
                back.click()
                time.sleep(2.5)
                continue
            pb = self.find("page_back", timeout=2)
            if pb:
                print(f"  [perfil] estou no editor/publicação ({pb.get_attribute('name')}); voltando...")
                r = pb.rect
                if r["y"] > 200:   # Voltar tem que estar no topo; nunca perto do Publicar
                    self.die("Botão Voltar em posição inesperada. Não toquei.")
                pb.click()
                time.sleep(2)
                # Editor pergunta "Salvar e sair / Continuar a gravação": salvar mantém o rascunho.
                save = self.find("save_exit", timeout=4)
                if save:
                    save.click()
                    time.sleep(2.5)
                continue
            gb = self.find("any_back", timeout=1)
            if gb and gb.rect["y"] < 150 and not self.on_publish_screen():
                print("  [perfil] tela desconhecida com Voltar no topo; voltando...")
                gb.click()
                time.sleep(2.5)
                continue
            self.go_profile()                      # recusa se houver botão vermelho na tela
            if self.find("drafts_tile", timeout=8):
                return
            print(f"  [perfil] não vi 'Rascunhos: N' (tentativa {attempt + 1}/5)")
        self.die("Não consegui chegar no Perfil com o bloco 'Rascunhos'. "
                 "Deixe o TikTok na aba Perfil e rode de novo.")

    def open_drafts(self):
        self.ensure_profile()
        n = self.draft_count()
        if n == 0:
            return 0
        if n is None:
            self.die("Não consegui ler o nº de rascunhos no Perfil (o app está travado/lento?).")
        self.tap("drafts_tile", timeout=60)
        hdr = self.find("drafts_list", timeout=20)
        if not hdr:
            self.die("Toquei em Rascunhos mas a grade de rascunhos não abriu.")
        print(f"  [rascunhos] {hdr.get_attribute('label')}")
        time.sleep(1.5)
        return n

    def wait_published(self, before, max_wait=600):
        """Espera o envio terminar e confere o contador. Enquanto o app está pesado usa só
        screenshot + toque raso (nunca a árvore completa)."""
        start = time.time()
        time.sleep(10)
        while time.time() - start < max_wait:
            try:
                if self.on_publish_screen():          # ainda enviando / na tela de publicação
                    time.sleep(5)
                    continue
                self.fast_tap(385, 867)               # aba Perfil (seguro: sem botão Publicar)
                time.sleep(3)
                n = self.draft_count()
                if n is not None and (before is None or n <= before - 1):
                    return True
            except Exception as e:
                print(f"  [aguardando app] {type(e).__name__}")
            time.sleep(5)
        return False

    def open_first_draft(self):
        # Grade de rascunhos: 1º vídeo = canto superior esquerdo (x 0-139, y 198-382 pts).
        self.d.execute_script("mobile: tap", {"x": 70, "y": 280})
        time.sleep(3)

    def go_to_post_screen(self):
        # Rascunho abre no editor (botão Avançar) -> tela de publicação (botão Publicar).
        # Alguns rascunhos já abrem direto na tela de publicação (sem o botão Avançar).
        # ATENÇÃO: o editor tem o botão vermelho 'Avançar' no MESMO lugar do 'Publicar',
        # então on_publish_screen() (pixels) não distingue os dois. Decide pela árvore.
        time.sleep(2)
        end = time.time() + 15
        while time.time() < end:
            later = self.d.find_elements(*pred(LOC["later_btn"]))
            if later:
                print("  [alerta] 'Selecionar novo som?' -> Depois")
                later[0].click()
                time.sleep(1.5)
                end = time.time() + 15
                continue
            if self.d.find_elements(*pred(LOC["next_btn"])):
                self.tap("next_btn", timeout=5)
                break
            if self.d.find_elements(*pred(LOC["post_screen"])):
                break
            time.sleep(0.5)
        else:
            self.die("Não achei 'Avançar' (editor) nem 'Publicar' (tela de publicação).")
        if not self.find("post_screen", timeout=15):
            self.die("Não cheguei na tela de publicação.")
        time.sleep(1.5)

    def is_private(self, row_y=None):
        """A linha de visibilidade não aparece na árvore de acessibilidade.
        Quando é privada, ela é a única linha VERMELHA ('Só você pode ver esta publicação',
        cadeado + texto) entre y=330 e y=834 pts. Detecta pela cor."""
        from io import BytesIO
        from PIL import Image
        img = Image.open(BytesIO(self.d.get_screenshot_as_png())).convert("RGB")
        k = img.width / 428.0
        if row_y is None:
            box = (int(20 * k), int(330 * k), int(320 * k), int(834 * k))
        else:   # exige o vermelho NA linha de visibilidade que foi tocada
            box = (int(20 * k), int((row_y - 22) * k), int(320 * k), int((row_y + 22) * k))
        px = img.crop(box).getdata()
        red = sum(1 for r, g, b in px if r > 220 and g < 90 and 40 < b < 130)
        return red > 150 * k * k / 4

    def visibility_row_y(self):
        """O layout varia (chips de local, som, etc.), então a posição da linha muda.
        As linhas da tela de publicação têm uma seta '>' à direita, na ordem:
        Localização, Adicionar link, VISIBILIDADE, Mais opções, Compartilhar com.
        Acha as setas pelo screenshot e usa a 3ª de trás para frente."""
        from io import BytesIO
        from PIL import Image
        img = Image.open(BytesIO(self.d.get_screenshot_as_png())).convert("L")
        k = img.width / 428.0
        x0, x1 = int(398 * k), int(410 * k)
        y0, y1 = int(320 * k), int(834 * k)
        px = img.load()
        dark_rows = []
        for y in range(y0, y1):
            if sum(1 for x in range(x0, x1) if px[x, y] < 170) >= 2:
                dark_rows.append(y)
        groups, cur = [], []
        for y in dark_rows:
            if cur and y - cur[-1] > 4 * k:
                groups.append(cur); cur = []
            cur.append(y)
        if cur:
            groups.append(cur)
        centers = [sum(g) / len(g) / k for g in groups if len(g) >= 6 * k]
        if len(centers) < 4:
            self.die(f"Não achei as linhas da tela de publicação (setas encontradas: {len(centers)}).")
        y = centers[-3]
        print(f"  [layout] linhas: {[int(c) for c in centers]} -> visibilidade em y={int(y)}")
        return y

    def set_private(self):
        """SEMPRE abre a privacidade e escolhe 'Somente você', independente do estado atual."""
        y = self.visibility_row_y()
        self.vis_y = y
        self.d.execute_script("mobile: tap", {"x": 200, "y": y})
        if not self.find("sheet_title", timeout=6):
            self.die("Não abriu a janela 'Quem pode ver esta publicação'.")
        opt = self.find("only_me", timeout=4)
        if not opt:
            self.die("Não encontrei a opção 'Somente você'.")
        if not (opt.get_attribute("value") or "").startswith("selecionado"):
            opt.click()
            time.sleep(1.2)
        # Se a janela continuar aberta, confere o rádio e fecha.
        opt = self.find("only_me", timeout=2)
        if opt:
            if not (opt.get_attribute("value") or "").startswith("selecionado"):
                self.die("'Somente você' não ficou selecionado. Não publiquei.")
            close = self.find("close_sheet", timeout=3)
            if close:
                close.click()
                time.sleep(1.2)
        if self.find("sheet_title", timeout=1):
            self.die("A janela de privacidade não fechou. Não publiquei.")

    def publish_one(self, dry_run):
        self.open_first_draft()
        self.go_to_post_screen()
        self.set_private()
        self.d.save_screenshot("ultima_tela_publicacao.png")
        # Dupla checagem independente: linha vermelha "Só você pode ver esta publicação".
        # Dupla checagem: vermelho na faixa toda E na linha exata de visibilidade.
        if not self.is_private() or not self.is_private(self.vis_y):
            self.die("Privacidade NÃO confirmada na tela final. Não publiquei.")
        if dry_run:
            print("  [dry-run] 'Somente você' selecionado e confirmado; NÃO publiquei.")
            return False
        if not wait_network():
            self.die("Rede não estabilizou antes de publicar. Não publiquei.")
        self.tap("post_btn", timeout=15)
        return True

def inspect(wait=0):
    import xml.etree.ElementTree as ET
    bot = Bot()
    if wait:
        print(f"Navegue no iPhone agora. Capturando em {wait}s...")
        time.sleep(wait)
    root = ET.fromstring(bot.d.page_source)
    lines = []
    for el in root.iter():
        if el.get("visible") != "true":
            continue
        n, l, v = el.get("name"), el.get("label"), el.get("value")
        if not (n or l or v):
            continue
        t = el.tag.replace("XCUIElementType", "")
        lines.append(f"{t:12} name={n!r} label={l!r} value={v!r} "
                     f"x={el.get('x')} y={el.get('y')} w={el.get('width')} h={el.get('height')}")
    stamp = int(time.time())
    out = f"dump_{stamp}.txt"
    open(out, "w").write("\n".join(lines))
    bot.d.save_screenshot(f"dump_{stamp}.png")
    print("\n".join(lines))
    print(f"\nSalvo em {out} e dump_{stamp}.png")
    bot.d.quit()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inspect", action="store_true")
    ap.add_argument("--max", type=int, default=1)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wait", type=int, default=0, help="segundos para você navegar antes do --inspect")
    ap.add_argument("--manual-start", action="store_true",
                    help="você já deixa o iPhone na grade de Rascunhos; o script não navega até lá")
    a = ap.parse_args()
    if a.inspect:
        return inspect(a.wait)

    bot = Bot()
    if a.manual_start:
        w = a.wait or 30
        print(f"TikTok aberto. Navegue até a grade de Rascunhos no iPhone. Começando em {w}s...")
        time.sleep(w)
    done = 0
    bot.ensure_profile()
    first0 = bot.first_public_video()
    if first0 is None:
        bot.die("Não consegui ler o 1º vídeo público da grade do perfil. Não comecei.")
    print(f"1º vídeo PÚBLICO no início: {first0[0]!r} (tem que continuar o mesmo)")
    while done < a.max:
        if not wait_network():
            print("Rede não voltou em 15 min. Parei com segurança.")
            break
        before = None
        if not (a.manual_start and done == 0):
            before = bot.open_drafts()
            if before == 0:
                print("Sem rascunhos. Fim.")
                break
        print(f"Rascunho {done + 1}/{a.max}... (restantes: {before})")
        posted = bot.publish_one(a.dry_run)
        if not posted:
            break
        if not bot.wait_published(before):
            bot.die("Não consegui confirmar que o vídeo foi publicado (rascunhos não diminuíram). "
                    "Verifique no app antes de rodar de novo.")
        first = bot.first_public_video()
        if first is None:
            bot.die("Não consegui ler a grade pública depois de publicar. Parei por segurança.")
        if first[1] < first0[1]:
            bot.die(f"!!! ALERTA FATAL: o 1º vídeo PÚBLICO mudou: {first0[0]!r} -> {first[0]!r}. "
                    "Um vídeo pode ter saído PÚBLICO. Confira AGORA no app e torne-o privado.")
        done += 1
        print(f"  publicado como privado e confirmado (grade pública intacta: {first[1]} views no 1º).")
        time.sleep(3)
    print(f"Concluído: {done} vídeo(s).")
    bot.d.quit()

if __name__ == "__main__":
    main()
