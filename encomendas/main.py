import os

import requests
from bson import ObjectId
from flask import Flask, jsonify, request
from pymongo import MongoClient

app = Flask(__name__)

uri = os.getenv("MONGO_URI", "mongodb://mongodb:27017/")
CATALOGO_URL = os.getenv("CATALOGO_URL", "http://catalogo-stock:8000")

cliente = MongoClient(uri, serverSelectionTimeoutMS=3000)
colecao = cliente["encomendas"]["encomendas"]


def ver_stock(sapatilha_id, tamanho):
    # pergunta ao catálogo quantas unidades há desse tamanho
    resposta = requests.get(f"{CATALOGO_URL}/api/products/{sapatilha_id}/availability/{tamanho}")
    return resposta.json()["quantity"]


@app.get("/encomendas")
def listar_encomendas():
    filtro = {}
    if request.args.get("utilizador"):
        filtro["utilizador"] = request.args["utilizador"]
    encomendas = []
    for e in colecao.find(filtro):
        e["_id"] = str(e["_id"])
        encomendas.append(e)
    return jsonify(encomendas)


@app.get("/encomendas/<id>")
def ver_encomenda(id):
    e = colecao.find_one({"_id": ObjectId(id)})
    if e is None:
        return jsonify(erro="encomenda não encontrada"), 404
    e["_id"] = str(e["_id"])
    return jsonify(e)


@app.post("/encomendas")
def criar_encomenda():
    dados = request.get_json()
    quantidade = dados.get("quantidade", 1)

    if ver_stock(dados["sapatilha_id"], dados["tamanho"]) < quantidade:
        return jsonify(erro="sem stock para esse tamanho"), 409

    encomenda = {
        "utilizador": dados["utilizador"],
        "sapatilha_id": dados["sapatilha_id"],
        "tamanho": dados["tamanho"],
        "quantidade": quantidade,
        "estado": "pendente",
    }
    resultado = colecao.insert_one(encomenda)
    return jsonify(id=str(resultado.inserted_id), estado="pendente"), 201


@app.put("/encomendas/<id>/estado")
def atualizar_estado(id):
    estado = request.get_json()["estado"]
    if estado not in ("paga", "cancelada"):
        return jsonify(erro="estado inválido (paga ou cancelada)"), 400

    e = colecao.find_one({"_id": ObjectId(id)})
    if e is None:
        return jsonify(erro="encomenda não encontrada"), 404
    if e["estado"] != "pendente":
        return jsonify(erro="só encomendas pendentes mudam de estado"), 409

    if estado == "paga":
        # pagamento confirmado: desce o stock no catálogo
        stock = ver_stock(e["sapatilha_id"], e["tamanho"])
        requests.put(
            f"{CATALOGO_URL}/api/products/{e['sapatilha_id']}/stock/{e['tamanho']}",
            json={"quantity": stock - e["quantidade"]},
        )

    colecao.update_one({"_id": ObjectId(id)}, {"$set": {"estado": estado}})
    return jsonify(estado=estado)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)