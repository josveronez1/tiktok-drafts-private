# tiktok-drafts-private

Publica **todos os rascunhos do TikTok** de um iPhone, um por um, **sempre como privado
("Somente você")**. Roda no Mac e controla o iPhone com Appium + XCUITest (WebDriverAgent).

Feito para quem tem centenas ou milhares de rascunhos presos no celular e quer salvá-los na
conta (por exemplo, antes de trocar de iPhone, já que os rascunhos ficam só no aparelho) **sem
que nenhum vídeo fique público**.

> ⚠️ **Segurança acima de tudo.** Publicar sem querer um vídeo público na conta de alguém é
> irreversível. Por isso a ferramenta tem 4 travas independentes e **para ao menor sinal de
> dúvida** (veja [Como a privacidade é garantida](#como-a-privacidade-é-garantida)).
> Teste sempre com `dry-run` e lotes pequenos antes de rodar tudo.

---

## Sumário

- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Uso](#uso)
- [Fluxo recomendado](#fluxo-recomendado)
- [Como funciona](#como-funciona)
- [Como a privacidade é garantida](#como-a-privacidade-é-garantida)
- [Situações tratadas automaticamente](#situações-tratadas-automaticamente)
- [Solução de problemas](#solução-de-problemas)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Limitações](#limitações)
- [Aviso](#aviso)
- [Licença](#licença)
- [Contribuindo](#contribuindo)

---

## Requisitos

| Item | Observação |
|---|---|
| Mac com **Xcode** | Instale pela App Store e abra uma vez para aceitar a licença. |
| **iPhone no cabo USB** | Pela rede (Wi-Fi) o Appium perde o aparelho no meio do lote. |
| Apple ID (grátis serve) | Em Xcode → Settings → Accounts. Gera o *Team ID* que assina o WebDriverAgent. |
| Node + Appium 3 + driver `xcuitest` | O `./run.sh setup` instala. |
| Python 3.9+ | Com `Appium-Python-Client` e `Pillow` (instalados pelo setup). |
| TikTok **em português (pt-BR)** | Os textos da tela ("Publicar", "Somente você", "Rascunhos: N"…) estão em pt-BR. |

Testado com Appium 3.9.1, appium-xcuitest-driver 12.22.8, Appium-Python-Client 5.3.1,
iOS 26.6.1 (iPhone 14 Plus, 428×926 pt) e Python 3.9.

### Preparar o iPhone

1. Conecte no Mac pelo cabo e toque em **Confiar neste computador**.
2. Ajustes → Privacidade e Segurança → **Modo de Desenvolvedor**: ligado (o iPhone reinicia).
3. Ajustes → Tela e Brilho → **Bloqueio Automático: Nunca** (enquanto a ferramenta roda).
4. Deixe o iPhone **na tomada**: cada vídeo leva ~1 min, e 1000 rascunhos levam ~17 h.

---

## Instalação

```bash
git clone https://github.com/josveronez1/tiktok-drafts-private.git
cd tiktok-drafts-private
./run.sh setup
```

O `setup` instala o Node, o Appium, o driver xcuitest e as dependências Python, e cria o `config.env`.
Edite o `config.env`:

```bash
# UDID do iPhone (código entre parênteses):
xcrun xctrace list devices
```

```ini
IPHONE_UDID=XXXXXXXX-XXXXXXXXXXXXXXXX
APPLE_TEAM_ID=ABCDE12345          # Xcode > Settings > Accounts > Team
WDA_BUNDLE_ID=com.seunome.wda     # qualquer bundle id único seu
APPIUM_PORT=4723
```

Confira se está tudo certo:

```bash
./run.sh doctor
```

### Primeira execução (WebDriverAgent)

Na primeira vez, o Appium compila e instala o **WebDriverAgent** no iPhone (leva alguns minutos).
Se aparecer `Developer App Certificate is not trusted` (xcodebuild code 65):

> iPhone → Ajustes → Geral → **VPN e Gerenciamento de Dispositivo** → seu Apple ID → **Confiar**.

Isso precisa ser repetido sempre que o WDA for reinstalado. Se o Xcode reclamar de assinatura,
abra `~/.appium/node_modules/appium-xcuitest-driver/node_modules/appium-webdriveragent/WebDriverAgent.xcodeproj`
e selecione o seu Team no target **WebDriverAgentRunner**.

---

## Uso

Antes de cada execução: iPhone **desbloqueado, no cabo, com o TikTok aberto na aba Perfil**.
O `run.sh` inicia o Appium sozinho se ele não estiver rodando.

| Comando | O que faz |
|---|---|
| `./run.sh doctor` | Diagnóstico: config, Appium, driver, Python, iPhone no cabo. |
| `./run.sh dry-run` | Abre 1 rascunho, escolhe "Somente você" e confirma, mas **não publica**. |
| `./run.sh run 5` | Publica 5 rascunhos como privado. |
| `./run.sh run` | Publica **todos** os rascunhos e para sozinho em qualquer erro. |
| `./run.sh check` | Salva prints da aba pública e da aba Privado (cadeado) para conferir. |
| `./run.sh log` | Acompanha ao vivo o log da execução atual ou da última. |
| `./run.sh inspect [s]` | Despeja os elementos da tela atual (para depurar). `s` = segundos de espera. |
| `./run.sh appium` | Só sobe o Appium em segundo plano. |

Saídas:
- `logs/run_*.log`: log de cada execução (`logs/latest.log` aponta para a última);
- `logs/appium_*.log`: log do Appium;
- `output/`: prints de erro (`erro_*.png`), a última tela de publicação, dumps e conferências.

### Parar com segurança

Evite `Ctrl+C` no meio de um envio. Espere aparecer `publicado como privado e confirmado` e
interrompa logo em seguida. Se interromper no meio, rode `./run.sh check` e confira o contador de
rascunhos antes de retomar.

---

## Fluxo recomendado

```bash
./run.sh doctor
./run.sh dry-run     # confira output/ultima_tela_publicacao.png: "Só você pode ver esta publicação"
./run.sh run 1       # publique 1 e confira no app (aba do cadeado)
./run.sh check
./run.sh run 5
./run.sh run 25
./run.sh run         # todo o resto
```

Depois de cada lote, confira:
- o contador **Rascunhos: N** no perfil caindo;
- os vídeos novos na aba **Privado** (cadeado);
- a grade **pública** sem nenhum vídeo novo.

---

## Como funciona

Para cada rascunho, o `tiktok_drafts_private.py`:

1. **`ensure_profile()`** vai para a aba Perfil e confirma o bloco `Rascunhos: N`. Se o app estiver em
   outra tela (editor, tela de publicação, grade de rascunhos, outra aba), sai dela com segurança.
2. **`open_drafts()`** abre a grade de rascunhos e confere o cabeçalho `N rascunhos · X GB`.
3. **`open_first_draft()`** abre o 1º rascunho.
4. **`go_to_post_screen()`** toca em **Avançar** no editor, ou detecta que o rascunho já abriu na
   tela de publicação.
5. **`set_private()`** acha a linha de visibilidade, abre a folha *"Quem pode ver esta publicação"*,
   seleciona **"Somente você"**, confere o rádio selecionado e fecha.
6. **`is_private()`** faz uma checagem independente por pixels (veja abaixo).
7. **`wait_network()`** espera a rede ficar estável (3 checagens TLS seguidas até o TikTok).
8. Toca em **Publicar**.
9. **`wait_published()`** espera o envio e confirma que o contador de rascunhos caiu.
10. **`first_public_video()`** confere que a grade pública não mudou.

A linha de visibilidade **não aparece na árvore de acessibilidade** do TikTok, então ela é
encontrada pelo screenshot. As linhas da tela de publicação têm uma seta `>` à direita (x≈398–410 pt),
e a visibilidade é sempre a **3ª seta de baixo para cima** (antes de "Mais opções" e "Compartilhar
com"), mesmo quando o layout muda (chips de localização, link, título etc.).

---

## Como a privacidade é garantida

O botão Publicar só é tocado depois de **todas** estas condições:

1. **Seleção explícita.** A folha "Quem pode ver esta publicação" é sempre aberta, e "Somente você."
   precisa ficar com o valor `selecionado`. O estado anterior do rascunho é ignorado.
2. **Checagem visual independente.** Com o privado ativo, a linha vira vermelha (*"Só você pode ver
   esta publicação"* + cadeado). O script exige o vermelho na faixa da tela **e** exatamente na linha
   que foi tocada (medido: ~8000 pixels vermelhos contra um limite de 337; as outras linhas dão 0).
3. **Guard de toque cego.** Nenhum toque por coordenada (como a aba Perfil, no mesmo canto do botão
   Publicar) acontece se houver um botão vermelho grande no canto inferior direito.
4. **Trava pós-publicação.** O 1º vídeo da grade **pública** do perfil é registrado no início. Um
   vídeo publicado como público apareceria ali com ~0 visualizações. Se o 1º vídeo público mudar, o
   script para com `ALERTA FATAL`.

Qualquer verificação que falhe ou qualquer tela inesperada faz o script **parar** (`[PAROU] …`),
salvar um print em `output/erro_*.png` e não tocar em mais nada.

---

## Situações tratadas automaticamente

| Situação | O que o script faz |
|---|---|
| App parado no editor de um rascunho | Voltar → **Salvar e sair** (o rascunho continua salvo). |
| App parado na tela de publicação | Voltar (canto superior esquerdo, longe do Publicar). |
| App na grade de rascunhos | Voltar (não toca na aba Perfil: ali fica uma miniatura de rascunho). |
| Perfil em outra aba (Privado, Curtidas…) | Seleciona a aba **Publicações**. |
| Alerta *"Selecionar novo som?"* (som indisponível) | **Depois**: publica sem trocar o som. |
| Telas com Voltar no topo (ex.: Arquivo de Stories) | Voltar. |
| Rede instável | Espera até 15 min por uma conexão estável antes de publicar. |
| Feed com vídeo tocando (a árvore de acessibilidade trava) | Usa só screenshot e toque raso. |

---

## Solução de problemas

| Mensagem | Causa / solução |
|---|---|
| `iPhone conectado só pela REDE` | Conecte o **cabo USB**. Para forçar mesmo assim: `FORCE=1 ./run.sh run`. |
| `Unknown device or simulator UDID` | O iPhone saiu do USB ou o UDID no `config.env` está errado. |
| `Developer App Certificate is not trusted` | iPhone → Ajustes → Geral → VPN e Gerenciamento de Dispositivo → Confiar. |
| `Connection refused` na porta 4723 | O Appium caiu. Rode de novo (o `run.sh` sobe o Appium sozinho). |
| `Não encontrei '…'` / tela inesperada | Abra o print em `output/erro_*.png`, rode `./run.sh inspect` nessa tela e ajuste o dicionário `LOC` do script. |
| `ALERTA FATAL: o 1º vídeo PÚBLICO mudou` | Confira **imediatamente** a grade pública no app e torne privado o vídeo novo, se houver. |
| WDA recusa sessão (erro 41) | O script já mata o `xcodebuild` órfão. Se persistir: `pkill -f xcodebuild`. |

---

## Estrutura do projeto

```
run.sh                     # atalho: setup, doctor, dry-run, run, check, inspect, log
tiktok_drafts_private.py   # automação principal
check_private.py           # conferência: prints das abas pública e Privado
config.example.env         # modelo de configuração (copie para config.env)
requirements.txt           # dependências Python
output/  logs/             # gerados na execução (fora do git: contêm prints da conta)
```

---

## Limitações

- Feito e calibrado para o **TikTok em pt-BR** num iPhone de **428×926 pt** (iPhone 14 Plus / Pro Max).
  Outros tamanhos de tela ou idiomas exigem ajustar as coordenadas e os textos em `LOC`.
- Usa coordenadas fixas para a aba Perfil `(385, 867)` e para o 1º rascunho `(70, 280)`.
- Atualizações do TikTok podem mudar a interface. Rode `dry-run` sempre que o app atualizar.
- Velocidade: ~1 vídeo por minuto (limitada pelo envio).

---

## Aviso

Projeto independente, sem relação com o TikTok/ByteDance. Use apenas em contas suas ou com
autorização do dono. A automação de interface pode violar os termos de uso do app. Use por sua
conta e risco. Os autores não se responsabilizam por publicações indevidas: **sempre** teste com
`dry-run` e lotes pequenos.

---

## Licença

[MIT](LICENSE). Use, modifique e distribua à vontade, mantendo o aviso de copyright.
O software é fornecido "como está", sem garantias.

## Contribuindo

Issues e pull requests são bem-vindos, principalmente para:
- suporte a outros idiomas do TikTok (os textos ficam no dicionário `LOC`);
- outros tamanhos de iPhone (coordenadas da aba Perfil e do 1º rascunho);
- novas telas ou alertas que o TikTok passe a mostrar.

Ao abrir uma issue, anexe o `output/erro_*.png` e o resultado de `./run.sh inspect`
(**apague dados pessoais e prints da conta antes de anexar**).
