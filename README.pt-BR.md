# InvoiceFlow

**Faturamento para freelancers e pequenas empresas — clientes, faturas, pagamentos parciais, controle de vencidos e relatórios, em uma ferramenta Python sem nenhuma dependência.**

![Demonstração real](assets/demo.svg)

## Para que serve

Quem fatura em planilha perde dinheiro: fatura esquecida, pagamento não baixado, vencido que ninguém viu. O InvoiceFlow guarda o ciclo inteiro de cobrança em um arquivo local com regras rígidas — fatura vazia não pode ser enviada, pagamento não pode passar do saldo, fatura paga não pode ser cancelada — e o dinheiro é guardado em centavos inteiros (parse com `Decimal`), sem erro de arredondamento.

## Recursos

- **Clientes**: criar, buscar, editar e remover (remoção bloqueada se houver faturas — trilha de auditoria)
- **Faturas**: numeração anual sequencial (`INV-2026-0001`), itens, desconto e imposto em %, qualquer moeda de 3 letras
- **Ciclo de vida**: `draft → sent → partially_paid → paid`, mais `overdue` e `cancelled`, com transições ilegais rejeitadas
- **Pagamentos parciais**: vários por fatura, pagamento maior que o saldo é rejeitado, baixa automática ao zerar
- **Vencidos**: `invoice refresh` marca os vencidos; listas e relatórios mostram sempre o status efetivo
- **Relatórios**: resumo (faturado / recebido / em aberto / vencido), aging (atual, 1–30, 31–60, 61–90, 90+), receita por mês, melhores clientes
- **Exportação**: fatura em texto, Markdown ou HTML isolado (tudo escapado), e livro-razão CSV de todas as faturas
- **Armazenamento seguro**: um arquivo JSON, escrita atômica, backup `.bak` automático, versão de schema; arquivo corrompido gera erro em vez de ser sobrescrito em silêncio
- **Zero dependências**: só a biblioteca padrão do Python 3.10+; códigos de saída `0/1/2` para scripts e CI

## Uso rápido

```bash
export PYTHONPATH=src
python3 -m invoiceflow demo
python3 -m invoiceflow client add "Ana Ribeiro" --email ana@brightretail.example --company "Bright Retail"
python3 -m invoiceflow invoice create CLI-0001 --issue-date 2026-12-01
python3 -m invoiceflow invoice add-item INV-2026-0001 "Website redesign" --qty 1 --price 2400.00
python3 -m invoiceflow invoice send INV-2026-0001
python3 -m invoiceflow invoice pay INV-2026-0001 1000.00 --method pix
python3 -m invoiceflow report summary
```

Testes: `PYTHONPATH=src python3 -m unittest discover -s tests` — 94 testes. Matriz completa em [TESTES.md](TESTES.md).

## Licença

MIT — © Marcelo Sampaio. Veja [LICENSE](LICENSE).

*Read in English: [README.md](README.md)*
