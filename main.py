import os
from bson import ObjectId
from flask import Flask, jsonify, render_template, request
from pymongo import MongoClient

app = Flask(__name__)
cliente = MongoClient(os.getenv("MONGO_URI", "mongodb://mongo:27017"))
db = cliente[os.getenv("MONGO_DB", "sneaker_catalog")]

marcas = db["brands"]
modelos = db["models"]
sapatilhas = db["sneakers"]
stock = db["stock"]
marcas.create_index("name", unique=True)
modelos.create_index([("brand_id", 1), ("name", 1)], unique=True)
sapatilhas.create_index("sku", 
                        
                        
                        
                        
                        
                        
                        
                        unique=True)
stock.create_index([("sneaker_id", 1), ("size", 1)], unique=True)
stock.create_index("quantity")


def preparar(documento):
    documento["id"] = str(documento.pop("_id"))
    for campo in ["brand_id", "model_id", "sneaker_id"]:
        if campo in documento:
            documento[campo] = str(documento[campo])
    return documento


@app.get("/")
def inicio():
    return render_template("index.html")


@app.get("/health")
def health():
    cliente.admin.command("ping")
    return jsonify({"status": "ok", "database": db.name})


@app.get("/api/brands")
def listar_marcas():
    return jsonify([preparar(marca) for marca in marcas.find().sort("name", 1)])


@app.post("/api/brands")
def adicionar_marca():
    dados = request.get_json()
    resultado = marcas.insert_one({"name": dados["name"]})
    return jsonify({"id": str(resultado.inserted_id), "name": dados["name"]}), 201


@app.get("/api/models")
def listar_modelos():
    return jsonify([preparar(modelo) for modelo in modelos.find().sort("name", 1)])


@app.post("/api/models")
def adicionar_modelo():
    dados = request.get_json()
    modelo = {"name": dados["name"], "brand_id": ObjectId(dados["brand_id"])}
    resultado = modelos.insert_one(modelo)
    modelo["id"] = str(resultado.inserted_id)
    modelo["brand_id"] = str(modelo["brand_id"])
    return jsonify(modelo), 201


@app.get("/api/products")
def listar_sapatilhas():
    pesquisa = request.args.get("q", "").lower()
    resultado = []

    for sapatilha in sapatilhas.find().sort("name", 1):
        if pesquisa and pesquisa not in sapatilha["name"].lower() and pesquisa not in sapatilha["sku"].lower():
            continue

        produto = preparar(sapatilha)
        marca = marcas.find_one({"_id": ObjectId(produto["brand_id"])})
        modelo = modelos.find_one({"_id": ObjectId(produto["model_id"])})
        produto["brand"] = marca["name"] if marca else ""
        produto["model"] = modelo["name"] if modelo else ""
        produto["stock"] = [
            preparar(item)
            for item in stock.find({"sneaker_id": ObjectId(produto["id"])}).sort("size", 1)
        ]
        resultado.append(produto)

    return jsonify(resultado)


@app.post("/api/products")
def adicionar_sapatilha():
    dados = request.get_json()
    sapatilha = {
        "name": dados["name"],
        "sku": dados["sku"],
        "brand_id": ObjectId(dados["brand_id"]),
        "model_id": ObjectId(dados["model_id"]),
        "price": float(dados["price"])
    }
    resultado = sapatilhas.insert_one(sapatilha)

    for tamanho in dados.get("sizes", []):
        stock.insert_one({
            "sneaker_id": resultado.inserted_id,
            "size": float(tamanho["size"]),
            "quantity": int(tamanho.get("quantity", 0))
        })

    return jsonify({"id": str(resultado.inserted_id)}), 201


@app.patch("/api/products/<produto_id>")
def atualizar_sapatilha(produto_id):
    dados = request.get_json()
    campos = {}

    for campo in ["name", "sku", "price"]:
        if campo in dados:
            campos[campo] = dados[campo]

    if "brand_id" in dados:
        campos["brand_id"] = ObjectId(dados["brand_id"])
    if "model_id" in dados:
        campos["model_id"] = ObjectId(dados["model_id"])

    resultado = sapatilhas.update_one({"_id": ObjectId(produto_id)}, {"$set": campos})
    return jsonify({"updated": resultado.matched_count == 1})


@app.put("/api/products/<produto_id>/stock/<tamanho>")
def atualizar_stock(produto_id, tamanho):
    dados = request.get_json()
    filtro = {"sneaker_id": ObjectId(produto_id), "size": float(tamanho)}
    valores = {"$set": {"quantity": int(dados["quantity"])}}
    stock.update_one(filtro, valores, upsert=True)
    return jsonify({"updated": True})


@app.get("/api/products/<produto_id>/availability/<tamanho>")
def verificar_stock(produto_id, tamanho):
    item = stock.find_one({
        "sneaker_id": ObjectId(produto_id),
        "size": float(tamanho)
    })
    quantidade = item["quantity"] if item else 0
    return jsonify({"size": float(tamanho), "quantity": quantidade, "available": quantidade > 0})


@app.delete("/api/products/<produto_id>")
def apagar_sapatilha(produto_id):
    sapatilhas.delete_one({"_id": ObjectId(produto_id)})
    stock.delete_many({"sneaker_id": ObjectId(produto_id)})
    return jsonify({"deleted": True})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))


