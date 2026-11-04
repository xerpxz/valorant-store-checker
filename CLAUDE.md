# Instruções para o Claude neste repositório

Este é o **Valorant Store Checker**: `launcher.py` (Python, servidor local + pywebview + ponte com a Riot) e `index.html` (interface única, sem build).

## Regras que não podem quebrar

1. **Nunca pedir, receber, guardar ou logar a senha da Riot.** O login é feito no site oficial. O app só recebe a URL final com o token. Não criar aba de "usuário e senha".
2. **Não colocar tokens, cookies (ssid) ou URLs com `access_token` em arquivo, commit, log ou mensagem.** O `login.log` (se existir) só grava host, caminho e nomes de parâmetros.
3. **Não subir o `.exe` nem as pastas `dist*/`, `build/`** no git (já estão no `.gitignore`). O exe vai como asset de release.
4. **O repositório é privado e não tem colaboradores extras.** Não adicionar colaboradores, não tornar público e não criar token no código.
5. **Dados das contas ficam em `%APPDATA%\ValorantStoreChecker\accounts.json`.** Mudanças no formato dessas contas precisam manter compatibilidade (ler contas antigas).

## Como o app funciona

- `launcher.py` sobe um servidor em `127.0.0.1` (porta aleatória). Rotas: `/api/connect` (recebe a URL final e cria sessão), `/api/store` (loja), `/api/wallet` (saldo).
- As sessões (tokens) ficam **só na memória**. Ao reiniciar, a conta vira "sessão expirada" e o usuário reconecta.
- A loja usa `pd.<shard>.a.pvp.net/store/v3/storefront/<puuid>` com **POST** e corpo vazio. Saldo: `/store/v1/wallet/<puuid>` (GET).
- O shard `br` e `latam` vira `na` (é o que a Riot usa para esses hosts).
- Requisições à Riot precisam de `User-Agent` (sem ele, 403).
- Catálogo de skins, bundles, tiers e armas vem de `valorant-api.com`.

## Atualização automática

- `APP_VERSION` no `launcher.py` precisa ser igual à tag da release. Ex.: `APP_VERSION = "1.0.1"` ↔ tag `v1.0.1`.
- O app compara a última release (`gh release view`) com `APP_VERSION`.
- Para publicar uma versão nova:
  1. Aumente `APP_VERSION` no `launcher.py`.
  2. Gere o exe: `python -m PyInstaller --noconfirm --onefile --windowed --name ValorantStoreChecker --add-data "index.html;." launcher.py`
  3. Commit e push do código.
  4. Crie a release com o asset **com exatamente o nome** `ValorantStoreChecker.exe`:
     `gh release create vX.Y.Z dist/ValorantStoreChecker.exe --repo xerpxz/valorant-store-checker --title "vX.Y.Z" --notes "..."`
- A atualização troca o `.exe` com `os.replace` (guarda o antigo como `.old`, que é apagado na próxima abertura). Ela só funciona quando rodando o `.exe`.

## Ao mexer na interface (`index.html`)

- Tudo é renderizado por `render()`, que substitui o conteúdo de `#app`. Não guardar referências de elementos entre renders.
- Eventos usam delegação com `data-act` / `data-id` em `#app`. Ao adicionar ação nova, adicione um `case` no `switch`.
- **Cuidado com o catálogo:** `cat` é carregado de forma assíncrona. Funções como `item()` e `parseStore()` precisam tolerar `cat == null` (já usam `?.`).
- Imagens de skin usam `width:100%;height:100%;object-fit:contain` dentro de um bloco de altura fixa. Não usar `max-height:100%` (quebra o tamanho).
- Antes de entregar, checar sintaxe: `node -e "const h=require('fs').readFileSync('index.html','utf8');new Function(h.split('<script>')[1].split('</script>')[0])"`.
- Testar no navegador com dados de exemplo no `localStorage` (chave `accounts2`) antes de gerar o exe. Não há como testar o login real da Riot sem a conta do usuário.

## Verificar antes de dizer que funcionou

- Sintaxe do JS e do Python (`py_compile`).
- Se mexeu em layout: abrir no navegador e conferir a tela, não só a sintaxe.
- Login e loja reais só podem ser confirmados pelo usuário. Diga isso explicitamente.

## Pontos em aberto

- Night Market e bundle: os nomes de campos (`BonusStore`, `DiscountCosts`, `TotalBaseCost`, `BasePrice`) não foram confirmados com uma loja real.
- Endpoints da Riot são internos e não documentados. Se algo quebrar (403, 404, 405), o erro mostra a etapa (entitlements, userinfo, região, loja, saldo).
