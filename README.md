# Valorant Store Checker

Painel para ver a **loja diária**, os **bundles**, o **Night Market** e o **saldo** (VP, RP, KC) de cada conta da Riot, com skins e preços.

## Como usar

1. Baixe o `ValorantStoreChecker.exe` da [última release](https://github.com/xerpxz/valorant-store-checker/releases/latest).
2. Abra o `.exe`. A janela do app vai abrir.
3. Clique em **+ Conectar conta**.
4. Clique em **ENTRAR COM RIOT** (login dentro do app) ou em **ABRIR LOGIN NO NAVEGADOR** (login no navegador, depois copie a URL final e cole na aba TOKEN).

A senha da Riot **nunca passa pelo app**: o login acontece no site oficial da Riot.

## Sobre as contas e as sessões

- A **lista de contas** e a última loja salva ficam em `%APPDATA%\ValorantStoreChecker\accounts.json`.
- Os **tokens de sessão** ficam só na memória do app. Ao fechar e abrir de novo, a conta aparece como **sessão expirada**: clique em **RECONECTAR**.
- Os tokens da Riot duram cerca de 1 hora.

## Atualização automática

Quando existe uma release mais nova, aparece o botão **ATUALIZAR PARA vX.Y.Z** na barra lateral. Ao clicar, o app baixa o `.exe` da release, troca o arquivo e reabre. As contas salvas são mantidas.

Requisitos da atualização:
- Ter o [GitHub CLI](https://cli.github.com/) instalado e logado (`gh auth login`) na mesma máquina. O repositório é privado, então o download usa o seu login do `gh`.
- Rodar o `.exe` (a atualização não funciona rodando o `launcher.py` direto).

## Para desenvolvedores

Estrutura:
- `launcher.py`: servidor local (127.0.0.1) que faz a ponte com a API da Riot, o login e a atualização. Abre a interface com `pywebview`.
- `index.html`: a interface inteira (sem build, sem framework).

Rodar em modo desenvolvimento:

```bash
pip install pywebview pyinstaller
python launcher.py
```

Gerar o exe:

```bash
python -m PyInstaller --noconfirm --onefile --windowed --name ValorantStoreChecker --add-data "index.html;." launcher.py
```

Publicar uma atualização: veja [CLAUDE.md](CLAUDE.md).

## Aviso

Projeto não oficial, sem vínculo com a Riot Games. Usa endpoints internos da Riot, que podem mudar a qualquer momento. Use por sua conta e risco.
