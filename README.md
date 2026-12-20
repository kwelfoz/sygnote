# Sygnote

**Passa playlists do Spotify para o YouTube Music, ou acrescenta músicas a uma playlist que já existe.**

O Sygnote corre no teu computador. Não precisas de instalar Node.js, nem de criar uma conta Sygnote.

## O que faz

- Lê ficheiros CSV, JSON e ZIP exportados do Spotify.
- Procura as músicas no YouTube Music e sugere correspondências.
- Selecciona automaticamente apenas as correspondências fortes.
- Permite escolher outra versão ou pesquisar manualmente músicas, videoclipes e resultados com “lyrics”.
- Cria uma playlist privada nova.
- Actualiza uma playlist existente, acrescentando apenas as faixas que ainda não estão lá.
- Mantém a ordem e as repetições das faixas seleccionadas na importação.

## Instalar no Windows

### 1. Instala o Python

Instala o **Python 3.10 ou superior**. Durante a instalação, activa a opção **Add Python to PATH**.

### 2. Abre a pasta do Sygnote no terminal

Descarrega o [código do Sygnote em ZIP](https://github.com/kwelfoz/sygnote/archive/refs/heads/main.zip) e extrai-o para uma pasta.

Abre essa pasta no Explorador de Ficheiros, clica na barra do endereço, escreve `powershell` e carrega em Enter.

Todos os comandos abaixo são executados nessa janela, dentro da pasta do Sygnote.

### 3. Cria o ambiente Python

Executa este comando:

```powershell
py -3 -m venv .venv
```

Isto cria a pasta `.venv`, onde ficam as dependências do Sygnote.

### 4. Instala as dependências

Executa:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Não precisas de activar o ambiente virtual.** Os comandos deste README usam directamente o Python que está dentro de `.venv`, por isso também evitam o bloqueio do `Activate.ps1` do PowerShell.

## Ligar o YouTube Music

O Sygnote precisa de uma sessão autenticada para criar e actualizar playlists.

### 1. Inicia sessão

Abre [YouTube Music](https://music.youtube.com) no Chrome ou Edge e inicia sessão na tua conta Google.

### 2. Prepara a autenticação

Na janela do terminal, executa:

```powershell
.\.venv\Scripts\python.exe -c "import ytmusicapi; ytmusicapi.setup(filepath='browser.json')"
```

O assistente vai pedir os cabeçalhos de um pedido autenticado do YouTube Music.

Para os encontrar no navegador:

1. No YouTube Music, carrega em `F12`.
2. Abre o separador **Network** (Rede).
3. Filtra por `browse` e clica numa playlist ou na biblioteca para gerar pedidos.
4. Abre um pedido `browse` com método `POST`.
5. Em **Headers**, procura **Request Headers** e segue as instruções apresentadas pelo assistente no terminal.

Quando terminar, o ficheiro `browser.json` ficará na pasta principal do Sygnote.

> **Muito importante:** `browser.json` contém cookies e cabeçalhos que dão acesso à tua sessão. Não o envies a ninguém, não o publiques no GitHub e não o incluas em capturas de ecrã. O Git ignora este ficheiro automaticamente.

## Iniciar o Sygnote

Sempre que quiseres abrir a aplicação, entra na pasta do Sygnote e executa:

```powershell
.\.venv\Scripts\python.exe app.py
```

Depois abre no navegador:

[http://127.0.0.1:8765](http://127.0.0.1:8765)

Deixa a janela do terminal aberta enquanto usas a aplicação. Para parar o Sygnote, volta ao terminal e carrega em **Ctrl + C**.

**Nas próximas utilizações não precisas de repetir a instalação nem a autenticação.** Basta executar o comando para iniciar a aplicação.

## Importar uma playlist

1. Abre o Sygnote no navegador.
2. Escolhe um ficheiro CSV, JSON ou ZIP exportado do Spotify.
3. Se o ficheiro tiver várias playlists, escolhe a que queres importar.
4. O Sygnote procura as correspondências no YouTube Music.
5. Revê os resultados: as correspondências fortes são seleccionadas automaticamente; confirma as duvidosas e pesquisa manualmente as que faltam.
6. Escolhe o destino: criar uma playlist nova ou actualizar uma existente.

### Criar uma playlist nova

Escolhe **Criar nova playlist**, escreve o nome e carrega no botão. A playlist é criada como privada e recebe a descrição `Imported with Sygnote`.

### Actualizar uma playlist existente

Escolhe **Actualizar existente** e cola o link da playlist do YouTube Music ou apenas o ID que aparece depois de `list=`. A playlist tem de ser tua ou estar disponível para edição pela tua conta.

O Sygnote compara as faixas seleccionadas com as que já existem e acrescenta apenas as que faltam.

- Não apaga músicas.
- Não altera a ordem das músicas que já estavam na playlist.
- Não volta a acrescentar o mesmo vídeo quando o respectivo ID já existe na playlist.
- Se a importação tiver repetições intencionais, acrescenta apenas as repetições que ainda faltarem.

**Nota:** esta actualização é aditiva. Não replica remoções nem mudanças de ordem feitas no Spotify. As faixas novas são acrescentadas ao fim da playlist existente.

## Limites

- Ficheiros até 20 MB.
- Até 300 faixas por playlist.
- ZIPs até 40 MB de conteúdo descomprimido.
- É necessária ligação à Internet para pesquisar e alterar playlists.

## Privacidade

- A aplicação só aceita ligações locais em `127.0.0.1`.
- Os ficheiros importados são processados localmente e mantidos apenas em memória durante a execução.
- As pesquisas necessárias para identificar as músicas são enviadas ao YouTube Music.
- A autenticação fica no teu computador, no ficheiro `browser.json`.

## Desenvolvimento

Para executar os testes:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

O frontend é servido pelo FastAPI. Não é necessário Node.js para executar a aplicação.

## Limitações conhecidas

O Sygnote usa [ytmusicapi](https://github.com/sigma67/ytmusicapi), uma biblioteca não oficial. A Google pode alterar o funcionamento do YouTube Music e, nesse caso, a autenticação ou algumas operações podem deixar de funcionar. Se a sessão expirar, volta a executar o passo **Ligar o YouTube Music**.

## Licença

GNU General Public License v3.0 (GPL-3.0-only). Consulta [LICENSE](LICENSE).
