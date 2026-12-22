## Versão 0.2.11

- **Convênios e valores**: em Configurações > Consultas e convênios, cada convênio
  tem o valor de cada tipo de consulta. "Particular" é o padrão do sistema: fica
  sempre no topo e não pode ser excluído, ocultado nem renomeado.
- Ao registrar um atendimento, o convênio do paciente vem selecionado e o valor já
  vem preenchido conforme convênio × tipo de consulta. Trocar o convênio ou o tipo
  atualiza o valor.
- Convênios podem ser excluídos (os pacientes com ele passam para Particular;
  atendimentos antigos mantêm o nome).
- O valor sugerido que existia por tipo de consulta virou o valor do Particular.
- Cadastro do paciente: convênio padrão é Particular.

## Versão 0.2.10

- **Configurações organizadas em abas**: Consultório, Consultas e convênios,
  Taxas da maquininha, Nota fiscal e ISS, Segurança, Backup e Sistema.
  Trocar de aba não perde o que já foi digitado.
- O bloqueio automático por falta de uso passou para a aba Segurança.
- A aba Backup mostra um ponto amarelo quando o backup precisa de atenção.

## Versão 0.2.9

- **Contas a receber** ganhou lugar próprio no menu, com contador de vencidos.
  Filtre por situação (vencidos, vencem hoje, próximos 7 dias, depois), convênio,
  nota fiscal e período de vencimento; ordene por vencimento, valor, paciente ou data
  do atendimento. "Dar baixa" direto na lista.
- **Cadastro do paciente**: endereço completo (o CEP preenche rua, bairro e cidade
  quando há internet), convênio escolhido da lista de convênios e número da carteirinha.
  Ao registrar um atendimento, o convênio do paciente já vem selecionado.
- **Configurações** foi para a parte de baixo do menu, acima de "Bloquear".
- Corrigido: escolher tratamento "(nenhum)" e salvar voltava para "Dra.".

- Correção: depois de uma atualização, a tela agora sempre mostra a versão nova (antes podia continuar mostrando a anterior)
