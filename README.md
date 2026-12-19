# Sygnote

**Importa playlists do Spotify para o YouTube Music. Localmente.**

Sygnote lê um ficheiro exportado do Spotify, procura correspondências no YouTube Music e permite rever as versões encontradas antes de criar uma playlist privada.

> Estado: MVP funcional em desenvolvimento.

## Funcionalidades

- Importação de CSV (incluindo Exportify), JSON e ZIP de exportação do Spotify.
- Escolha individual da playlist quando um arquivo contém várias.
- Correspondência de músicas por título e artista, com duração como sinal adicional.
- Até cinco sugestões por faixa para poderes escolher outra versão.
- Faixas sem resultados ficam identificadas e não são adicionadas automaticamente.
- Criação de playlists privadas, mantendo a ordem e as faixas repetidas.
- Descrição automática: \`Imported with Sygnote\`.
- Execução local: os ficheiros importados e a autenticação ficam no teu computador.

## Requisitos

- Windows 10/11.
- Python 3.10 ou superior.
- Conta Google com acesso ao YouTube Music.
- Ligação à Internet durante a pesquisa e criação da playlist.

## Instalação

1. Instala Python 3.10+ e activa a opção **Add Python to PATH**.
2. Descarrega ou clona este repositório.
3. Abre um terminal dentro da pasta Sygnote.
4. Cria o ambiente virtual e instala as dependências:

\`\`\`powershell
py -3 -m venv .venv
.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
\`\`\`

5. Configura a autenticação (ver abaixo).
6. Inicia a aplicação:

\`\`\`powershell
python app.py
\`\`\`

7. Abre [http://127.0.0.1:8765](http://127.0.0.1:8765).

## Ligar o YouTube Music

Sygnote usa [ytmusicapi](https://github.com/sigma67/ytmusicapi), uma biblioteca não oficial. A versão actual configura a sessão através do módulo \`ytmusicapi\`:

1. Abre o YouTube Music no navegador e inicia sessão.
2. No terminal, dentro da pasta Sygnote, executa:

\`\`\`powershell
python -c "import ytmusicapi; ytmusicapi.setup(filepath='browser.json')"
\`\`\`

3. Segue as instruções apresentadas no terminal para fornecer os cabeçalhos do pedido autenticado.
4. Confirma que o ficheiro \`browser.json\` ficou na pasta principal do Sygnote.
5. Reinicia a aplicação.

**Segurança:** \`browser.json\` contém cabeçalhos e cookies de autenticação. Trata-o como uma palavra-passe: não o partilhes, não o envies em issues e não o publiques. O ficheiro está excluído do Git. Caso a sessão deixe de funcionar, repete o processo de configuração.

Consulta também a [documentação de autenticação do ytmusicapi](https://ytmusicapi.readthedocs.io/en/stable/setup/index.html).

## Utilização

1. Abre o Sygnote em [http://127.0.0.1:8765](http://127.0.0.1:8765).
2. Selecciona um CSV, JSON ou ZIP exportado do Spotify.
3. Se o ficheiro contiver várias playlists, escolhe a que queres importar.
4. Confirma ou altera o nome de destino.
5. Revê os resultados. Quando existirem alternativas, escolhe a versão correcta no selector de cada faixa.
6. Desmarca as faixas que não queres adicionar.
7. Cria a playlist privada no YouTube Music e abre o link apresentado.

As faixas repetidas são preservadas. As faixas não encontradas não são adicionadas silenciosamente.

## Limites da versão actual

- Máximo de 20 MB por ficheiro.
- Máximo de 300 faixas por playlist.
- ZIPs limitados a 40 MB de conteúdo descomprimido.
- A pesquisa é feita faixa a faixa; playlists muito grandes podem demorar.

## Desenvolvimento

\`\`\`powershell
python -m pip install -r requirements.txt
python -m pytest
\`\`\`

A interface é servida pelo próprio FastAPI; não é necessário Node.js nem um processo frontend separado.

## Privacidade e segurança

- A aplicação escuta apenas em \`127.0.0.1\`.
- O ficheiro exportado é processado localmente e não é enviado para um servidor Sygnote.
- Apenas as pesquisas necessárias para identificar músicas são enviadas ao YouTube Music.
- Os ficheiros importados ficam em memória e não são guardados no disco.
- A autenticação fica em \`browser.json\`, no teu computador.

## Limitações

\`ytmusicapi\` não é uma API oficial nem um produto aprovado pela Google. Interage com o YouTube Music através de pedidos que podem mudar, pelo que a autenticação ou a pesquisa podem deixar de funcionar após alterações do serviço. Sygnote não sincroniza alterações automaticamente: esta versão faz uma importação pontual.

## Licença

GNU General Public License v3.0 (GPL-3.0-only). Ver [LICENSE](LICENSE).
