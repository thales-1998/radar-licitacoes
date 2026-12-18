# Radar de Licitações · Precisa

Plataforma pessoal de busca de licitações, no lugar do Siga Pregão.

**Como funciona:** algumas vezes por dia o GitHub roda o `coletor.py` de graça. Ele baixa do **PNCP** (Portal Nacional de Contratações Públicas) **todas** as licitações do Brasil com propostas em aberto. Depois ele:

1. atualiza o **painel** (um site só seu, que abre no PC ou no celular). Lá dá para **pesquisar qualquer serviço** em todas as licitações abertas, e os serviços da Precisa já aparecem separados por categoria;
2. manda no **Telegram** só as licitações novas de **limpeza de dutos**.

Além do PNCP, ele também lê os editais dos portais de compras do **Sesc RJ** e da **Firjan (SESI/SENAI RJ)**. O Sistema S segue regulamento próprio e não publica no PNCP. Os dois portais usam a plataforma Paradigma, e a lista de editais deles é pública, então não precisa de login.

Custo: **R$ 0**. Não precisa servidor nem deixar o computador ligado.

---

## Instalação (uns 20 minutos, uma vez só)

### 1. Criar o repositório no GitHub
1. Crie uma conta grátis em github.com (se ainda não tiver).
2. Clique em **New repository**, use o nome `radar-licitacoes` e marque **Public** (veja a observação no fim). Depois clique em **Create repository**.
3. Na página do repositório, clique em **uploading an existing file** e arraste **todo o conteúdo** desta pasta: `config.json`, `coletor.py`, `LEIA-ME.md`, `.gitignore` e as pastas `docs`, `.github` e `testes`. Clique em **Commit changes**.
   - Se a pasta `.github` não subir (no Mac ela fica oculta), faça assim: **Add file → Create new file**, digite no nome `.github/workflows/coletar.yml`, cole o conteúdo do arquivo e salve.

### 2. Criar o robô do Telegram
1. No Telegram, abra o **@BotFather**, mande `/newbot` e escolha um nome (ex.: *Radar Precisa*). Ele responde com um **token**, que é uma linha parecida com `123456:ABC-xyz…`. Guarde esse token.
2. Abra o robô que você acabou de criar e mande um **oi**. Sem esse passo, ele não consegue te escrever.
3. Para descobrir o seu número de chat, abra o **@userinfobot** e mande qualquer mensagem. Ele responde com o seu **Id** (um número).
   - Quer receber os avisos num **grupo** com os sócios? Adicione o robô ao grupo, mande uma mensagem lá e use o id do grupo, que começa com `-`.

### 3. Guardar o token no GitHub (fica criptografado)
No repositório: **Settings → Secrets and variables → Actions → New repository secret**. Crie dois:
- `TELEGRAM_TOKEN` → o token do BotFather
- `TELEGRAM_CHAT_ID` → o seu Id

### 4. Ligar o painel
**Settings → Pages → Build and deployment**: em *Source*, escolha **GitHub Actions**.
O painel vai ficar em `https://SEU-USUARIO.github.io/radar-licitacoes/`.

### 5. Rodar a primeira coleta
Vá em **Actions → Coletar licitações → Run workflow**. A primeira rodada leva de 5 a 15 minutos, porque lê o Brasil inteiro.
Quando terminar, chega no Telegram a mensagem *“Radar de Licitações ativado!”* com o total de licitações de limpeza de dutos abertas. A partir daí ele avisa só as novas.

Depois disso, tudo roda sozinho: nos dias úteis às 6h, 9h, 12h, 15h e 18h, e uma vez por dia no fim de semana.

---

## Ajustar os filtros
Edite o `config.json` direto no GitHub (clique no arquivo e depois no lápis):

- **`categorias` → `termos`**: as palavras que colocam uma licitação numa categoria da Precisa. Todas as licitações continuam pesquisáveis no painel, mesmo sem categoria. Escreva **sem acento e em minúsculas** (`climatizacao`, `manutencao predial`).
- **`excluir`**: palavras que descartam a licitação naquela categoria (ex.: `automotiv` corta “ar-condicionado automotivo”).
- **`alertar`**: `true` manda aviso no Telegram. Hoje só **Limpeza de Dutos** está ligada. Para receber aviso de outra categoria, troque o `false` dela por `true`.
- **`ufs`**: deixe `[]` para o Brasil inteiro ou limite a coleta, por exemplo `["RJ","ES","GO"]`.
- **`modalidades`**: os padrões são Concorrência, Pregão e Dispensa.
- **`valor_minimo`**: corta licitações pequenas demais.
- **`portais_paradigma`**: os portais do Sistema S que entram na busca (hoje Sesc RJ e Firjan). Dá para desligar um (`"ativo": false`) ou incluir outro portal Paradigma copiando um bloco. `dias_publicacao` diz até quantos dias depois de publicado um edital continua aparecendo. Esses portais nem sempre informam o prazo de proposta na lista; quando não vem, o painel mostra "prazo: ver edital".

## Usar o painel
- Ao abrir, o painel mostra os **serviços da Precisa**. Escrevendo qualquer coisa em **Pesquisar qualquer serviço**, a busca passa a olhar **todas** as licitações abertas do Brasil, no objeto, no órgão e na cidade.
- Dá para filtrar por categoria, prazo, estado, modalidade, esfera e valor.
- Os blocos do topo são atalhos: clique em “encerram em até 3 dias” para ver as mais urgentes.
- Em cada licitação, marque **Analisando**, **Vou participar** ou **Descartar** e use **anotar** para escrever observações.
  O funil fica salvo **no navegador** em que você marcou. Para levar para outro aparelho, use **exportar** e **importar** no rodapé.
- **Edital e anexos (PNCP)** abre o edital completo. O outro link leva ao portal onde acontece a disputa (Compras.gov.br, BLL, BNC etc.).

## Observações
- **Por que o repositório é público?** O GitHub Pages (o painel) é grátis só para repositório público. Os dados são licitações públicas e o token do Telegram fica protegido nos *Secrets*, sem aparecer em lugar nenhum. O que fica visível é a lista de palavras-chave. Se quiser deixar tudo privado, o plano GitHub Pro (cerca de US$ 4 por mês) libera o Pages em repositório privado.
- **Cobertura:** a Lei 14.133 obriga todos os órgãos a publicar no PNCP, e os portais de disputa mandam os dados para lá. Mesmo assim, alguns municípios menores atrasam ou deixam de publicar. Para eles, o portal próprio da prefeitura continua sendo a fonte.
- **Objeto genérico:** o filtro lê o *objeto* e as *informações complementares*. Licitações com objeto vago (ex.: “registro de preços para serviços diversos”) podem escapar.
- **Se o PNCP estiver fora do ar**, a coleta tenta de novo várias vezes. Se não conseguir, mantém a base anterior e completa na próxima rodada.

## Testar sem internet
```
python testes/gerar_amostra.py amostra.json
python coletor.py --amostra amostra.json --sem-telegram
```
