#!/usr/bin/env python3
"""Verificação pós-lote: abre a aba Privado (cadeado) do perfil e salva print; depois volta à aba Vídeos.
Também salva print da aba pública para conferir que NENHUM vídeo novo apareceu lá."""
import time
# Configuração via variáveis de ambiente (IPHONE_UDID, APPLE_TEAM_ID, WDA_BUNDLE_ID) — use ./run.sh check
import tiktok_drafts_private as t
from appium.webdriver.common.appiumby import AppiumBy
b = t.Bot()
b.ensure_profile()
ts = int(time.time())
b.d.save_screenshot(f"check_publico_{ts}.png")
b.d.find_element(AppiumBy.IOS_PREDICATE, "name == 'profile_tab_private'").click()
time.sleep(3)
b.d.save_screenshot(f"check_privado_{ts}.png")
print(f"check_publico_{ts}.png check_privado_{ts}.png")
b.d.find_element(AppiumBy.IOS_PREDICATE, "name == 'profile_tab_public_post'").click()
time.sleep(2)
print("Publicações públicas:", b.public_count())
b.d.quit()
