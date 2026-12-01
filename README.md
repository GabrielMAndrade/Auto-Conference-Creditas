# Auto-Conference Creditas

Consulta local de propostas AUTO_REFI no portal Creditas usando Selenium e Chrome. Não inclui API, webhook ou implantação em VPS nesta etapa.

## Instalação e execução

Requisitos: Python 3.10+ e Google Chrome instalado. O Selenium Manager normalmente resolve o ChromeDriver automaticamente.

```powershell
pip install -r requirements.txt
python main.py
```

O arquivo `.env` está configurado com o CPF do exemplo de URL fornecido. Altere `CPF_CLIENTE` para cada consulta. As credenciais ficam apenas no `.env`, que é ignorado pelo Git. `HEADLESS=false` abre a janela; `HEADLESS=true` executa sem janela.

O ZIP contém credenciais: mantenha-o privado, não faça commit do `.env` e considere trocar a senha compartilhada na conversa.

## Fluxo

1. Login no portal e espera da página inicial.
2. Navegação para `/?productType=AUTO_REFI&query=CPF_FORMATADO`.
3. Espera de 5 segundos após a navegação, seguida de verificação de estabilidade do primeiro card por 1 segundo.
4. Abertura do primeiro card e leitura dos três XPaths fornecidos.
5. Salvamento do resultado em `resultados/resultado_creditas.json`.

O JSON contém `sucesso`, `banco`, `cpf_consultado`, `valor_liberado_ao_cliente`, `quantidade_e_valor_parcelas`, `qtd_parcelas`, `valor_parcela` e `status_proposta`. A quantidade e o valor unitário são derivados do texto de parcelas; retornam `null` se o padrão não for reconhecido. Não há validação do CPF dentro da proposta nem captura do número de proposta (XPath não fornecido). A espera reduz o risco de lista desatualizada, mas não comprova a identidade do cliente. Confira o retorno manualmente.

Caso uma etapa falhe, o JSON anterior é substituído por um resultado de erro. Os XPaths são os informados e não foram validados no portal autenticado. Se houver MFA, alteração de layout ou uma proposta inexistente, poderá ser necessário ajustar a rotina. Não publique resultados com dados de clientes.
