# Sygnote

**Importa playlists do Spotify para o YouTube Music. Localmente.**

Sygnote lê um ficheiro exportado do Spotify, permite rever as faixas encontradas e cria uma playlist privada no YouTube Music, mantendo a ordem original.

> Estado: primeira versão MVP em desenvolvimento.

## Funcionalidades

- Importação de CSV (incluindo Exportify) e JSON.
- Leitura de arquivos ZIP de exportação do Spotify, procurando ficheiros de playlists.
- Correspondência de músicas por título, artista, álbum e duração quando disponível.
- Pré-visualização das correspondências antes de criar a playlist.
- Criação de playlists privadas no YouTube Music.
- Descrição automática: `Imported with Sygnote`.
- Execução local: os ficheiros e a autenticação ficam no teu computador.

## Requisitos

- Python 3.10 ou superior.
- Uma conta Google com acesso ao YouTube Music.
- Ligação à Internet durante a pesquisa e criação da playlist.

## Instalação

1. Descarrega ou clona este repositório.
2. Abre um terminal dentro da pasta.
3. Cria um ambiente virtual e instala as dependências:

```bash
python -m venv .venv
```

Windows:
```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Linux / macOS:
```bash
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

4. Abre [http://127.0.0.1:8765](http://127.0.0.1:8765).

## Ligar o YouTube Music

Sygnote usa a biblioteca não oficial `ytmusicapi`. A autenticação é configurada localmente:

1. Abre o YouTube Music no navegador e inicia sessão.
2. Abre as ferramentas de programador do navegador (F12).
3. No separador **Network/Rede**, actualiza a página.
4. Selecciona um pedido para `music.youtube.com` e copia o valor de **Request Headers**.
5. No terminal, dentro da pasta do Sygnote, executa:

```bash
python -c "from ytmusicapi import YTMusic; YTMusic.setup(filepath='browser.json')"
```

6. Segue as instruções apresentadas e guarda o ficheiro como `browser.json` na pasta do Sygnote.
7. Reinicia a aplicação.

**Segurança:** nunca partilhes o ficheiro `browser.json`, cookies ou cabeçalhos de autenticação. Estes dados dão acesso à tua sessão. O ficheiro está excluído do Git.

> A API usada não é oficial e pode mudar. Se a autenticação deixar de funcionar, consulta a documentação actual do ytmusicapi.

## Formatos suportados

- **CSV:** Exportify e ficheiros com colunas de título/faixa e artista.
- **JSON:** estruturas de playlists exportadas pelo Spotify.
- **ZIP:** arquivo de dados do Spotify que contenha ficheiros JSON de playlists.

## Privacidade

Sygnote corre em `127.0.0.1`. Não envia os teus ficheiros para um servidor Sygnote. A pesquisa de músicas e a criação da playlist comunicam directamente com os serviços do YouTube Music através da biblioteca instalada no teu computador.

## Licença

GPL-3.0. Ver [LICENSE](LICENSE).
