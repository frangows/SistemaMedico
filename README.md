# Consultório

Sistema desktop portátil para consultório pequeno, usado pela própria médica.
**Etapa 1:** assistente de primeiro uso, PIN, pacientes (cadastro, busca, ficha),
configurações e backup na nuvem.
**Etapa 2 (v0.2.0):** atendimentos e pagamentos.

Tecnologia: **Python + pywebview** (a interface é HTML/CSS/JS, desenhada pelo
WebView2 do Windows) **+ SQLite**. Não usa internet nem bibliotecas externas na
interface.

## O que já faz

- **Primeiro uso guiado:** nome, PIN, onde salvar o backup (acha o OneDrive/Google Drive
  sozinho), chave de recuperação (imprimir/copiar), taxas da maquininha e ISS.
  Também dá para **trazer os dados de outro computador** já na primeira tela.
- **PIN** com teclado na tela; bloqueio automático após X minutos sem uso;
  "Esqueci o PIN" usando a chave de recuperação.
- **Início:** saudação, busca grande (nome, telefone ou CPF — setas + Enter),
  aniversariantes da semana com atalho para WhatsApp, pacientes vistos recentemente.
  `Ctrl+K` em qualquer tela vai para a busca.
- **Pacientes:** lista com busca e filtros (ativos, medicação contínua, arquivados).
- **Ficha:** dados, observações, histórico; WhatsApp, editar, arquivar e excluir
  (ambos com **Desfazer**). Aviso de paciente duplicado (mesmo nome ou CPF).
- **Cadastro:** nome, telefone (máscara), nascimento, CPF (validado), e-mail,
  observações, medicação contínua com intervalo de entrega (padrão 90 dias).
- **Configurações:** consultório, tempo de bloqueio, alterar PIN, ver chave de
  recuperação, backup (agora, trocar pasta, restaurar), taxas da maquininha com
  histórico ("As taxas mudaram"), nota fiscal/ISS.

## Atendimentos e pagamentos (etapa 2)

- **Registrar atendimento** pela ficha do paciente, pelo Início ou pela página
  Atendimentos (com busca de paciente e cadastro rápido).
- Tipo de consulta e convênio em botões; valor sugerido (último valor daquele
  paciente ou o valor padrão do tipo de consulta); "Emiti nota fiscal".
- **Pago agora** (forma de pagamento em botões, opção de dividir em duas formas) ou
  **Fica a receber**. A conta aparece na hora: valor − taxa da maquininha − ISS =
  **quanto você recebe**.
- Taxa e ISS ficam **gravados** em cada pagamento/atendimento: mudar as taxas depois
  não altera o passado.
- **Detalhe do atendimento:** valores, pagamentos, registrar pagamento (parcial ou
  total, em outra data), excluir pagamento, editar e excluir (com Desfazer).
- **Página Atendimentos:** por mês (agrupado por dia) com resumo — atendimentos,
  recebido, líquido e a receber — e aba **A receber** com tudo em aberto.
- **Ficha:** lista de atendimentos do paciente e aviso de valores a receber.
- **Início:** atendimentos de hoje, recebido no mês (líquido), total a receber.
- **Configurações › Consultas:** tipos de consulta (com valor sugerido) e convênios —
  adicionar, renomear, ocultar e reordenar.
- Histórico completo de **taxas da maquininha** e de **alíquotas de ISS**, com
  "As taxas mudaram" / "A alíquota mudou".

Situações de um atendimento: **Pago**, **Parcial** (falta parte), **A receber** e
**Sem cobrança** (valor R$ 0,00, ex.: retorno gratuito).

## Backup e chave de recuperação

- Automático **~90 s depois de cada alteração** (alterações seguidas viram um backup só,
  no máximo um a cada 5 min), ao fechar o sistema e pelo menos uma vez por dia.
- **Confirmação de envio:** no OneDrive (Windows 10/11), o sistema lê o mesmo estado
  de sincronização que o Explorer mostra (check verde) e indica "confirmado na
  nuvem", "enviando" ou avisa se o OneDrive não enviar em 30 min. Em pastas comuns
  ou no Google Drive o envio não é verificável (o backup só é gravado na pasta).
- Arquivo criptografado (`.cbk`) em `backups_locais/` e em
  `<pasta da nuvem>\<subpasta>\` — a subpasta tem nome configurável (padrão
  "Consultorio Backup"). Mantém **tudo das últimas 24 h** e, antes disso, 7 diários,
  4 semanais e 12 mensais.
- A médica **não precisa de senha extra**: o backup usa uma chave guardada neste
  computador. Para abrir o backup em **outro** computador é pedida a
  **chave de recuperação** (XXXX-XXXX-XXXX-XXXX-XXXX), impressa no primeiro uso e
  visível de novo em Configurações › Segurança (pedindo o PIN).
- A mesma chave serve para criar um PIN novo se ela esquecer o atual.

## Atualização automática (GitHub Releases)

**Configuração (uma vez):**
1. Crie o repositório no GitHub (**público**, ou pelo menos com Releases públicas —
   o programa não deve carregar senha/token do GitHub).
2. Em `app/version.py`, troque `REPO_GITHUB = "SEU_USUARIO/consultorio"` pelo seu
   `usuario/repositorio`.
3. Envie o projeto: `git init`, `git add .`, `git commit -m "Versão 0.2.0"`,
   `git remote add origin ...`, `git push -u origin main`.

**Publicar uma versão nova (fluxo com canal de teste):**
1. Altere `VERSAO` em `app/version.py` (ex.: `"0.3.0"`) e escreva as novidades em
   `NOVIDADES.md` (linguagem simples, uma por linha começando com `- `).
2. Envie para o `main`. O GitHub Actions compila no Windows, roda os testes e
   publica automaticamente como **pré-release** (versão de teste). Envios sem
   mudar a versão não publicam nada.
3. **Computador de teste:** crie o arquivo vazio `dados\modo_dev.txt` na pasta do
   programa. Isso liga o **modo desenvolvedor**: o sistema passa a receber também
   as pré-releases (confere a cada 10 min) e mostra os registros em
   Configurações › Sobre. O computador da médica (sem o arquivo) ignora pré-releases.
4. **Liberar para a médica:** abra a pré-release em
   https://github.com/frangows/SistemaMedico/releases, clique em editar (lápis),
   desmarque **"Set as a pre-release"**, marque **"Set as the latest release"** e salve.

(Ainda dá para publicar direto como definitiva enviando uma tag `v0.3.0`.)

**No computador da médica:** ao abrir, o sistema consulta a última Release (no
máximo a cada 6 h). Havendo versão nova, aparece um aviso no Início e no menu.
Em "Atualizar agora": baixa o .zip → confere o SHA-256 → faz backup → abre o
`Consultorio.exe` **novo** em modo instalador e fecha. O instalador espera o
programa antigo fechar, troca `Consultorio.exe` e `_internal\` e reabre o sistema
já na versão nova, que atualiza o banco sozinha. A versão anterior fica em
`dados\atualizacao\anterior\` e, se a troca falhar, é recolocada
automaticamente. `dados\`, `backups_locais\` e `logs\` nunca são tocados.
Registro passo a passo: `logs\atualizacao.log`.

> Até a 0.2.1 a troca era feita por um script PowerShell que não chegou a rodar no
> Windows; quem estiver na 0.2.0/0.2.1 precisa instalar a 0.2.2 manualmente
> (substituir `Consultorio.exe` e `_internal\` pelos do .zip, mantendo `dados\`).

**Primeiro teste recomendado** (numa pasta de teste, não na da médica):
gere e use a 0.2.0 com o `REPO_GITHUB` certo, publique uma 0.2.1 com uma mudança
pequena e confira se o aviso aparece, a troca acontece e os dados continuam lá.

Um programa mais antigo se recusa a abrir dados criados por uma versão mais nova
(proteção contra perda de dados caso alguém volte a versão manualmente).

## Pasta do programa (portátil)

```
Consultorio/
├── Consultorio.exe
├── _internal/            ← bibliotecas e interface (não mexer)
├── dados/consultorio.db  ← banco de dados (criado no 1º uso)
├── backups_locais/
└── logs/sistema.log
```

Coloque em **Documentos** ou na **Área de Trabalho** (não em "Arquivos de Programas"
e não dentro do OneDrive).

Requisito: **Microsoft Edge WebView2 Runtime**, que já vem no Windows 10/11
atualizados. Se a janela abrir em branco, instale em
https://developer.microsoft.com/microsoft-edge/webview2/ (Evergreen Bootstrapper).

## Gerar o executável

1. Python 3.11 ou 3.12 instalado (marque "Add to PATH").
2. Dois cliques em `build.bat` (cria o ambiente, instala, testa e gera
   `dist\Consultorio\Consultorio.exe` e `dist\Consultorio_vX.Y.Z.zip`).
3. Dica: não clique dentro da janela preta enquanto roda (o Windows pausa o
   processo; se acontecer, aperte Esc).

## Desenvolvimento

```
pip install -r requirements.txt
python main.py                 # abre o app de verdade
python dev_server.py           # abre a interface no navegador:
                               # http://localhost:8765/index.html?dev=1
python tests/test_backend.py   # regras, backup, restauração, chave de recuperação
python tests/test_atualizacao.py  # download/verificação da atualização (GitHub falso local)
python tests/test_instalador.py   # troca de arquivos, espera do processo e volta da versão
python tests/test_e2e.py       # percorre a interface no Chrome (precisa de playwright)
```

Mudanças no banco em versões futuras: incremente `SCHEMA_VERSAO` em `app/db.py` e
acrescente a migração em `_migrar()` — o banco da médica é atualizado ao abrir.

## Organização

```
main.py            janela, instância única, backup periódico/ao fechar
dev_server.py      servidor para testar a interface no navegador
app/api.py         funções chamadas pela interface
app/db.py          banco e regras (pacientes, taxas, ISS)
app/backup.py      backup criptografado, chave de recuperação, restauração
app/atualizacao.py atualização pelo GitHub Releases (verificação, download, SHA-256)
app/instalador.py  troca dos arquivos, executada pelo Consultorio.exe novo
app/nuvem.py       estado de sincronização do OneDrive (Cloud Files API do Windows)
app/security.py    hash do PIN
ui/                index.html, estilo.css, app.js, icones.js
```

## Próximas etapas sugeridas

1. Entregas de medicação contínua (registro e alertas no Início).
2. Despesas.
3. Relatórios (mês/ano, DRE, exportar PDF/Excel).
