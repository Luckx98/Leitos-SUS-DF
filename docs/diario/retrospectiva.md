# Retrospectiva do ciclo de vida (E1 a E4)

Percorremos o caminho inteiro do dado: arquivo público do DATASUS, banco de origem, lakehouse, warehouse, consumo e, por fim, a fila de um sistema operacional onde alguém age. Esta é a avaliação de como foi.

## O percurso

| Entrega | Decisão estrutural | ADR | Tag |
| --- | --- | --- | --- |
| E1 | origem insert-only, versionada por competência | [0001](../adr/0001-origem-insert-only-versionada-por-competencia.md) | 13/10 |
| E2 | lote incremental e CDC, sobre Iceberg | [0002](../adr/0002-lote-incremental-e-cdc-sobre-iceberg.md) | 19/10 |
| E3 | estrela semanal com dbt, publicada no Postgres; pgvector como experimento | [0003](../adr/0003-estrela-semanal-sobre-dbt.md), [0004](../adr/0004-cosseno-nao-e-o-limiar.md) | 11/11 |
| E4 | métricas publicadas no consumo e ETL reverso que empurra | [0005](../adr/0005-dado-disponibilizado-por-metricas-publicadas-e-push.md) | 02/12 |
| antes de tudo | trocar de tema para uma fonte pública, sem login | [0006](../adr/0006-trocar-de-tema-para-fontes-publicas-sem-login.md) | 13/10 |

## O que funcionou

**A fonte nunca nos travou.** A troca de tema custou três semanas, mas escolhemos uma fonte que conseguimos baixar antes de decidir. Daí em diante, as quatro entregas usaram o mesmo FTP, e a amostra versionada sobe sem rede. A carga completa (406 arquivos, 3,67 milhões de internações, 0,004% rejeitadas) saiu na primeira semana do tema novo.

**Medir antes de afirmar.** Cada entrega deixou o número em `medicoes/`, com o comando que o reproduz. Algumas medições desmentiram o que esperávamos:
- o índice que ajudava na amostra perdeu na série completa (204,5 ms na varredura contra 376,0 ms no índice);
- o cosseno não achou nenhuma das 207 semanas acima de 85%;
- recortar colunas deixou 22% das AIHs identificáveis para o analista.

Sem essas medições, teríamos escrito o contrário nos ADRs.

**Decisões que aguentaram as entregas seguintes.** O insert-only da E1 sustentou a janela de dado atrasado da E2, a variação lenta da E3 e a reconstrução do "o que se sabia em cada mês". A estrela semanal da E3 recebeu a camada semântica da E4 sem mudar nenhum número publicado.

**Testar sem tocar no ambiente de ninguém.** Desde a E2, todo teste roda num projeto Compose separado, subido do zero. Foi assim que encontramos os problemas descritos abaixo antes de quem clona o repositório.

## O que custou

- **A troca de tema** (ADR 0006): três semanas de calendário e 3.448 linhas apagadas, incluindo o frontend, a busca semântica e a carga da CAPES que parte da Squad tinha construído.
- **O CDC na máquina de referência** (E2): o consumidor crescia até qualquer limite de memória que recebesse (998 de 1.024 MiB, depois 1.535 de 1.536), e o SeaweedFS reiniciou sob pressão. Não chegamos à causa. Subimos o limite e tiramos o CDC do perfil `e3`. O gatilho do ADR 0002 continua sem medição desde então.
- **A série completa só apareceu tarde** (E3): o primeiro `dbt build` da série falhou com 122 semanas acima de 500% de ocupação. A amostra tinha entrado antes do histórico, e o loader descartava versões de cadastro anteriores. A correção (`loader/repor_versoes.py`) chegou no mesmo dia da tag.
- **Defeitos que só apareceram quando alguém olhou de fora:**
  - o PR #10 quebrava o backfill da E3;
  - a amostra no GitHub não subia desde o commit da LGPD, por causa do `*.dbf` no `.gitignore`;
  - a fórmula da ocupação estava escrita à mão em 7 lugares.

  Os três passaram pelos nossos testes porque cada um testava a própria parte, não o todo a partir de um clone limpo.

## Gatilhos que dispararam

- **ADR 0003:** reconstruir o consumo pelo backfill, ano a ano, perdia as AIHs com saída num ano sem semana de leito (6.025 na amostra); o backfill de um ano só não perdia nada. Achamos na E4 e corrigimos no fechamento: a lista de anos passou a ir do primeiro dia de internação à última saída.
- **ADR 0001:** a LGPD trouxe a primeira exceção ao insert-only, o descarte por prazo de retenção. Ela foi prevista e registrada, não contornada.
- **ADR 0002:** os gatilhos da memória do CDC e do SeaweedFS não foram medidos de novo depois da E2. Um gatilho que ninguém mede não protege a decisão.

## O que faríamos diferente

1. **Subir de um clone limpo antes de cada tag**, numa máquina que não é a de quem fez o commit. Isso teria pegado o `.dbf` e o PR #10 no mesmo dia.
2. **Rodar a série completa desde a E2**, não só a amostra. Os problemas de escala (cadastro faltando, índice que piora, memória do CDC) só aparecem nela.
3. **Escrever a definição da métrica antes do segundo lugar que a usa**, e não depois do sétimo.
4. **Medir os gatilhos a cada entrega**, nem que seja uma linha por ADR no diário.
5. **Dividir o trabalho por camada, com um dono e um revisor**, e escrever uma linha no diário toda semana. Teria distribuído os commits e dado conteúdo ao diário sem esforço extra.
6. **Fechar cedo.** As tags atrasaram sempre pelo mesmo motivo: o último problema aparecia na véspera. Uma semana de folga no plano teria absorvido isso.

## O que fica para depois da E4

- Medir de novo a memória do CDC com a série completa, ou retirar o CDC (ADR 0002).
- Tirar o superusuário do loader, do lote e do dbt; fechar o `CONNECT` no banco `iceberg`.
- Gerar o dicionário de dados a partir do catálogo do dbt, para não manter as duas coisas à mão.
