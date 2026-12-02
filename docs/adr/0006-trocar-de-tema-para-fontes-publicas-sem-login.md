# ADR 0006 — Trocar de tema para um domínio com fonte pública, sem login e com histórico

- **Status:** Aceito
- **Data:** 2026-10-05, registrado em 2026-12-02
- **Decisores:** Squad Grupo 01

ADR livre do portfólio: a decisão que mais custou à Squad.

## Contexto

O projeto começou como **GuiaOrientador-UnB**: ajudar o estudante de graduação a achar orientador de TCC pela pesquisa de cada docente. Entre 16/09 e 30/09 a Squad construiu frontend, busca semântica (RAG) e a carga dos dados da CAPES (890 linhas no commit `ee94a82`). A pergunta de gestão dependia do **Currículo Lattes**, porque é ele que descreve o que cada docente pesquisa. Os dados abertos da UnB trazem nome, departamento e titulação; a CAPES cobre a pós-graduação.

Na semana de 05/10, obter o Lattes se mostrou inviável (diário de 05/10), e o que existia não respondia à pergunta de gestão.

**Restrições:** o prazo da E1 já corria; o projeto inteiro (E1 a E4) cresce sobre a mesma fonte; a fonte precisa de volume real, de histórico e de chegar sem depender de terceiros.

## Alternativas consideradas

| | Alternativa | Prós | Custos |
| --- | --- | --- | --- |
| A | **Opção nula: manter o tema com o que já estava carregado** (dados abertos da UnB e CAPES, sem Lattes) | nada se perde; o código de 28–30/09 segue | a CAPES descreve a pós-graduação e não diz o que pesquisa quem orienta TCC; a pergunta de gestão fica sem resposta |
| B | **Manter o tema e obter o Lattes por outro caminho** | preserva o tema e o trabalho feito | prazo incerto e acesso que a Squad não controla; o projeto todo ficaria preso a essa fonte |
| C | **Trocar para Leitos SUS-DF**: capacidade de leitos (CNES) contra internações (SIH/SUS), no DF e em Goiás | fonte pública, sem login, mensal, com anos completos; download testado antes de decidir | jogar fora o código do tema antigo; domínio novo para a Squad; dado de saúde, que traz a LGPD para o centro |

## Medição

Do tema antigo não houve o que medir. O critério que pesou foi acesso à fonte, não desempenho, e não se fabricou benchmark para isso. O que se mediu foi a fonte nova, antes e logo depois da decisão (diário de 05/10, `docs/e1/05-caracterizacao-da-carga.md`):

| Medida | Valor |
| --- | --- |
| Download direto do FTP do DATASUS | testado antes da decisão |
| Volume real | cerca de 59 mil internações por mês (DF + GO) e 19 mil leitos SUS |
| Carga completa, 01/2021 a 07/2026 | 406 arquivos em 14 min 20 s; 3,67 milhões de internações; 145 rejeitadas (0,004%) |
| Defasagem da fonte | 99,5% das internações chegam em até 3 meses |

O custo da troca, medido no git:

| Medida | Valor |
| --- | --- |
| Código do tema antigo apagado (`ab25d3f`, 07/10) | 35 arquivos, 3.448 linhas |
| Do primeiro commit ao primeiro código do tema novo | 16/09 → 07/10, três semanas |

## Decisão

Trocar o tema para Leitos SUS-DF, com SIH/SUS e CNES do DATASUS, e remover todo o código do tema anterior: API, frontend, pipeline da CAPES, busca semântica, Redis e SeaweedFS da primeira versão. Na mesma semana ficaram decididas a origem insert-only ([ADR 0001](0001-origem-insert-only-versionada-por-competencia.md)), a tabela curada de regiões do DF e a rejeição registrada de CID desconhecido.

## Consequências

**O que ganhamos:** uma fonte que nunca bloqueou o projeto. As quatro entregas usaram o mesmo FTP, e a amostra sobe sem rede. A fonte tem volume e histórico reais (3,67 milhões de internações), o que deu sentido ao insert-only por competência, à janela de dado atrasado (E2) e à estrela semanal (E3). E a pergunta de gestão tem quem aja sobre ela (a Central de Regulação, na E4).

**O que perdemos:** três semanas de calendário e 3.448 linhas, incluindo o trabalho de quem fez o frontend, o RAG e a carga da CAPES; o domínio de educação, que a Squad conhecia; e a simplicidade de dado não sensível. Internação é dado de saúde (LGPD, art. 11), e isso custou a análise, a supressão de células e o recorte da amostra da E4.

**O que se torna irreversível:** o tema. Voltar ao GuiaOrientador exigiria refazer E1 a E4. O código antigo continua no histórico do git, mas o tempo não volta.

## Gatilho de revisão

Revisar a dependência da fonte se ocorrer qualquer uma destas condições:

- o DATASUS **deixar de publicar uma competência por mais de 3 meses** (a verificação Q02 do loader acusa a competência faltando);
- **mais de 1% das linhas rejeitadas** em duas competências seguidas (Q03), sinal de mudança de formato;
- o acesso ao RD **passar a exigir login ou termo de uso**, ou sair do ar por mais de 30 dias. A amostra versionada mantém a plataforma de pé, mas a série deixa de crescer.
