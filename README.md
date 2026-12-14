# Microserviço de catálogo e stock

## Arranque

Com Docker Desktop ativo, nesta pasta execute:

```bash
docker compose up --build
```

A interface fica disponível em http://localhost:8000 e a verificação de saúde em http://localhost:8000/health. O MongoDB usa o volume persistente `mongo_data`.

## Estrutura MongoDB

A base de dados `sneaker_catalog` contém estas coleções:

- `brands`: marca (`name`, `created_at`)
- `models`: modelo (`name`, `brand_id`, `created_at`)
- `sneakers`: sapatilha (`name`, `sku`, `brand_id`, `model_id`, `price`, `created_at`)
- `stock`: unidades disponíveis por sapatilha e tamanho (`sneaker_id`, `size`, `quantity`, `updated_at`)

Os índices únicos impedem marcas repetidas, modelos duplicados dentro da marca, SKU repetido e registos repetidos de stock por tamanho.

## API HTTP

- `GET/POST /api/brands` — consultar/criar marcas (`{"name":"Nike"}`)
- `GET/POST /api/models` — consultar/criar modelos (`{"name":"Air Max","brand_id":"<id>"}`)
- `GET/POST /api/products` — consultar/criar sapatilhas; pesquisa por `?q=...`
- `PATCH /api/products/<id>` — alterar nome, SKU, marca, modelo ou preço
- `PUT /api/products/<id>/stock/<tamanho>` — definir quantidade (`{"quantity":5}`)
- `GET /api/products/<id>/availability/<tamanho>` — verificar disponibilidade por tamanho
- `DELETE /api/products/<id>` — apagar produto e stock associado

Exemplo de criação de produto:

```json
{
  "name": "Air Max 90 White",
  "sku": "AM90-WHT",
  "brand_id": "<id da marca>",
  "model_id": "<id do modelo>",
  "price": 139.99,
  "sizes": [{"size": 40, "quantity": 2}, {"size": 41, "quantity": 4}]
}
```

## Execução local sem Docker

Python 3.12 e uma instância MongoDB acessível são necessários. Instale `requirements.txt` e defina `MONGO_URI` e `MONGO_DB` antes de executar `python main.py`.
